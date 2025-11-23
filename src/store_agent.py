import json
import os
import time
from typing import Annotated, List, Literal, Union

from annotated_types import MaxLen, MinLen
from erc3 import ERC3, ApiException, TaskInfo, store
from openai import OpenAI
from openai.types.shared_params import Reasoning, ReasoningEffort
from pydantic import BaseModel, Field
from pydantic.types import Json

# Use LiteLLM proxy endpoint for caching
LITELLM_PROXY_URL = "http://localhost:4000"
client = OpenAI(
    base_url=f"{LITELLM_PROXY_URL}/v1",
    api_key="my-litellm-master-key",
)


class ReportTaskSuccess(BaseModel):
    tool: Literal["report_success"]
    short_summary: str


class ReportTaskImpossible(BaseModel):
    tool: Literal["report_impossible"]
    reason: str


class NextStep(BaseModel):
    current_state: str
    # we'll use only the first step, discarding all the rest.
    plan_remaining_steps_brief: Annotated[List[str], MinLen(1), MaxLen(2)] = Field(
        ...,
        description="explain your thoughts on how to accomplish - what steps to execute",
    )
    # now let's continue the cascade and check with LLM if the task is done
    task_completed: bool
    # Routing to one of the tools to execute the first remaining step
    # if task is completed, model will pick ReportTaskCompletion
    function: Union[
        ReportTaskSuccess,
        ReportTaskImpossible,
        store.Req_ListProducts,
        store.Req_ViewBasket,
        store.Req_ApplyCoupon,
        store.Req_RemoveCoupon,
        store.Req_AddProductToBasket,
        store.Req_RemoveItemFromBasket,
        store.Req_CheckoutBasket,
    ] = Field(..., description="execute first remaining step")


system_prompt = """
You are a business assistant helping customers of OnlineStore.

- Clearly report when tasks are done.
- You are in completely automated environment, do not leave last steps of the task to the user. Use ReportTaskCompletion only when you reached the final task goal and want to finish. You will not be able to do any further actions after reporting.
- If ListProducts returns non-zero "NextOffset", it means there are more products available.
- You can apply coupon codes to get discounts. Use ViewBasket to see current discount and total.
- Only one coupon can be applied at a time. Apply a new coupon to replace the current one, or remove it explicitly.
- Some coupons might activate only when certain conditions are met. If coupon rules are not available, try playing around to guess how it works, it usually follows some logic.
- When task asks to minimize the price, you need to find the ABSOLUTE best way to order items. Be sure to try all reasonable options: view all available items, try to use all coupons (even if it means adding additional items but results in lower total price).
- Product listing max limit is usually 5.
- You will receive the basket state after each action automatically.
- Basket is cleared after checkout, do not re-add items unless you need to do multiple purchases.
- Strictly follow the task, do not replace items if it is not allowed by the task.
- Some tasks can be impossible to complete, in such cases report completition without checking out. However, make sure you tried all available options first.

"""

CLI_RED = "\x1b[31m"
CLI_GREEN = "\x1b[32m"
CLI_CLR = "\x1b[0m"


def run_agent(model: str, api: ERC3, task: TaskInfo, reasoning: ReasoningEffort):
    store_api = api.get_store_client(task)

    # log will contain conversation context for the agent within task
    log = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": task.task_text},
    ]

    # Use consistent cache key for all requests within this task to enable prompt caching
    # The static prefix (system prompt + initial task text) will be cached
    prompt_cache_key = f"task_{task.spec_id}"

    # let's limit number of reasoning steps by 20, just to be safe
    for i in range(20):
        step = f"step_{i + 1}"
        print(f"Next {step}... ")

        started = time.time()

        response = client.responses.parse(
            model=model,
            input=log,
            text_format=NextStep,
            reasoning=Reasoning(effort=reasoning),
            prompt_cache_key=prompt_cache_key,
        )

        api.log_llm(
            task_id=task.task_id,
            model="openai/" + model,  # log in OpenRouter format
            duration_sec=time.time() - started,
            usage=response.usage,
        )

        job = response.output_parsed
        if not job:
            raise ValueError("No job found")

        print(job.model_dump_json(indent=2))

        # if SGR wants to finish, then quit loop
        if isinstance(job.function, ReportTaskSuccess):
            print("Task success! Summary:")
            print(job.function.short_summary)
            break
        elif isinstance(job.function, ReportTaskImpossible):
            print("Task failed! Reason:")
            print(job.function.reason)
            break

        # print next sep for debugging
        print(job.plan_remaining_steps_brief[0], f"\n  {job.function}")

        # Let's add tool request to conversation history as if OpenAI asked for it.
        # a shorter way would be to just append `job.model_dump_json()` entirely
        log.append(
            {
                "id": f"fc_{step}",
                "call_id": f"call_{step}",
                "type": "function_call",
                "name": job.function.__class__.__name__,
                "arguments": job.function.model_dump_json(),
            }
        )
        # now execute the tool by dispatching command to our handler
        try:
            result = store_api.dispatch(job.function)
            txt = result.model_dump_json(exclude_none=True, exclude_unset=True)
            print(f"{CLI_GREEN}OUT{CLI_CLR}: {txt}")
        except ApiException as e:
            txt = e.detail
            # print to console as ascii red
            print(f"{CLI_RED}ERR: {e.api_error.error}{CLI_CLR}")

        # and now we add results back to the convesation history, so that agent
        # we'll be able to act on the results in the next reasoning step.
        log.append(
            {"type": "function_call_output", "output": txt, "call_id": f"call_{step}"}
        )

        # Automatically check basket after any action to keep agent informed
        basket_step = f"auto_basket_check_{step}"
        log.append(
            {
                "id": f"fc_{basket_step}",
                "call_id": f"call_{basket_step}",
                "type": "function_call",
                "name": "Req_ViewBasket",
                "arguments": store.Req_ViewBasket().model_dump_json(),
            }
        )
        try:
            basket_result = store_api.dispatch(store.Req_ViewBasket())
            basket_txt = basket_result.model_dump_json(
                exclude_none=True, exclude_unset=True
            )
            print(f"{CLI_GREEN}BASKET{CLI_CLR}: {basket_txt}")
        except ApiException as e:
            basket_txt = e.detail
            print(f"{CLI_RED}BASKET_ERR: {e.api_error.error}{CLI_CLR}")

        log.append(
            {
                "type": "function_call_output",
                "output": basket_txt,
                "call_id": f"call_{basket_step}",
            }
        )
