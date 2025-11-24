import json
import os
import time
from typing import Annotated, List, Literal, Union

from annotated_types import MaxLen, MinLen
from erc3 import ERC3, ApiException, TaskInfo, store
from openai import OpenAI
from openai.types.shared_params import Reasoning, ReasoningEffort
from pydantic import BaseModel, Field, ValidationError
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

class ApiAction(BaseModel):
    action_type: Literal["api_call"]
    action: Union[
        store.Req_ListProducts,
        store.Req_ViewBasket,
        store.Req_ApplyCoupon,
        store.Req_RemoveCoupon,
        store.Req_AddProductToBasket,
        store.Req_RemoveItemFromBasket,
        store.Req_CheckoutBasket,
    ]

class ReportAction(BaseModel):
    action_type: Literal["report"]
    action: Union[
        ReportTaskSuccess,
        ReportTaskImpossible,
    ]

class NextStep(BaseModel):
    all_products_viewed: bool
    all_coupons_tried: bool
    current_state: str
    # we'll use only the first step, discarding all the rest.
    plan_remaining_steps_brief: Annotated[List[str], MinLen(1), MaxLen(5)] = Field(
        ...,
        description="explain your thoughts on how to accomplish - what steps to execute. Be exact, no ambiguous, abstract, optional or theoretical statements, only what exactly you will do next",
    )
    ready_to_report: bool = Field(..., description="set to true when you are ready to say if task was done successfully or is impossible")
    # Routing to one of the tools to execute the first remaining step
    action: Union[
        ApiAction,
        ReportAction,
    ] = Field(..., description="execute first remaining step")


system_prompt = """
# Agent
You are an autonomous agent executing tasks in online store.

## Tasks
- You will receive a task asking you to perform some actions with the store API.
- Strictly follow the task, if something is not achievable report it right away.
- When task asks to minimize the price, you need to find the ABSOLUTE best way to order items. Be sure to try all reasonable options: view all available items, try to use all coupons (even if it means adding additional items but results in lower total price).

## Actions
- If ListProducts returns non-zero "NextOffset", it means there are more products available.
- Product listing max limit is usually 5.
- Basket is cleared after checkout, do not re-add items unless you need to do multiple purchases.
- Checkout is not reversible, do it only when you are sure you have a final basket of items.

## Coupons
- You can apply coupon codes to get discounts. Use ViewBasket to see current discount and total.
- Only one coupon can be applied at a time. Apply a new coupon to replace the current one, or remove it explicitly.
- Some coupons might activate the discount only when certain conditions are met. If coupon rules are not available, try playing around to guess how it works, it usually follows some logic based on their name. 
- You will receive the basket state after each action automatically.
"""

CLI_RED = "\x1b[31m"
CLI_GREEN = "\x1b[32m"
CLI_YELLOW = "\x1b[33m"
CLI_CLR = "\x1b[0m"


class RunMeta(BaseModel):
    benchmark: str
    session_id: str

def check_exploration_warning(job: NextStep, action_description: str) -> str | None:
    """Check if trying to perform an action without exploring all options.
    
    Returns a warning message for the first flag that is False, None otherwise.
    """
    if not job.all_products_viewed:
        flag_name = "all_products_viewed"
    elif not job.all_coupons_tried:
        flag_name = "all_coupons_tried"
    else:
        return None
    
    warning_msg = (
        f"You set `{flag_name}` as False and already trying to {action_description}. "
        f"Are you sure you don't want to explore more options? "
        f"Set value to true to dismiss this warning."
    )
    return warning_msg

def run_agent(model: str, api: ERC3, task: TaskInfo, reasoning: ReasoningEffort, meta: RunMeta):
    store_api = api.get_store_client(task)

    # log will contain conversation context for the agent within task
    log = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": task.task_text},
    ]

    # Track completed checkouts since they can't be fetched
    completed_checkouts = []

    # Use consistent cache key for all requests within this task to enable prompt caching
    # The static prefix (system prompt + initial task text) will be cached
    prompt_cache_key = f"task_{task.spec_id}"
    
    tracing_metadata = {
        "run_name": f"session-{meta.session_id}",
        "project_name": "pr-artistic-sweatsuit-27",
        "tags": [
            f"benchmark:{meta.benchmark}",
            f"spec_id:{task.spec_id}",
            f"task_id:{task.task_id}",
            f"session_id:{meta.session_id}",
        ],
    }
    print(f'Meta:\n{json.dumps(tracing_metadata, indent=2)}')

    # let's limit number of reasoning steps by 20, just to be safe
    for i in range(20):
        step = f"step_{i + 1}"
        tracing_metadata["step_idx"] = step
        print(f"Next {step}... ")

        temp_log = log
        # Fetch current basket state and add to prompt (but don't persist in log)
        try:
            basket_result = store_api.dispatch(store.Req_ViewBasket())
            basket_txt = basket_result.model_dump_json(
                exclude_none=True, exclude_unset=True
            )
            print(f"{CLI_GREEN}BASKET{CLI_CLR}: {basket_txt}")
            temp_log.append({
                "role": "user",
                "content": f"Current basket state: {basket_txt}",
            })
        except ApiException as e:
            basket_txt = e.detail
            print(f"{CLI_RED}BASKET_ERR: {e.api_error.error}{CLI_CLR}")
            temp_log.append({
                "role": "user",
                "content": f"Basket check error: {basket_txt}",
            })

        # Add completed checkouts to prompt (but don't persist in log)
        if completed_checkouts:
            checkouts_list = [checkout.model_dump(exclude_none=True, exclude_unset=True) for checkout in completed_checkouts]
            checkouts_txt = json.dumps(checkouts_list, indent=2)
            print(f"{CLI_GREEN}COMPLETED_CHECKOUTS{CLI_CLR}: {checkouts_txt}")
            temp_log.append({
                "role": "user",
                "content": f"Completed checkouts: {checkouts_txt}",
            })

        started = time.time()

        try:
            response = client.responses.parse(
                model=model,
                input=temp_log,
                text_format=NextStep,
                reasoning=Reasoning(effort=reasoning),
                prompt_cache_key=prompt_cache_key,
                max_output_tokens=1500,
                extra_body={
                    "metadata": tracing_metadata,
                },
            )
        except ValidationError:
            print("Failed to parse output 🤦")
            log.append({
                "role": "assistant",
                "type": "message",
                "content": "<Model produced invalid response, try again>",
            })

        api.log_llm(
            task_id=task.task_id,
            model="openai/" + model,  # log in OpenRouter format
            duration_sec=time.time() - started,
            usage=response.usage,
        )

        job: NextStep = response.output_parsed
        if not job:
            raise ValueError("No job found")

        print(job.model_dump_json(indent=2))

        if isinstance(job.action, ReportAction):
            warning_msg = check_exploration_warning(job, "quit")
            if warning_msg:
                colored_warning = f"{CLI_YELLOW}WARNING: {warning_msg}{CLI_CLR}"
                print(colored_warning)
                log.append({
                    "role": "user",
                    "content": warning_msg,
                })
                continue
            
            # if SGR wants to finish, then quit loop
            if isinstance(job.action.action, ReportTaskSuccess):
                print("Task success! Summary:")
                print(job.action.action.short_summary)
                break
            if isinstance(job.action.action, ReportTaskImpossible):
                print("Task failed! Reason:")
                print(job.action.action.reason)
                break

        # print next sep for debugging
        print(job.plan_remaining_steps_brief[0], f"\n  {job.action.action}")

        # Check if trying to checkout without viewing all products or trying all coupons
        if isinstance(job.action, ApiAction) and isinstance(job.action.action, store.Req_CheckoutBasket):
            warning_msg = check_exploration_warning(job, "checkout")
            if warning_msg:
                colored_warning = f"{CLI_YELLOW}WARNING: {warning_msg}{CLI_CLR}"
                print(colored_warning)
                log.append({
                    "role": "user",
                    "content": warning_msg,
                })
                continue

        # Let's add tool request to conversation history as if OpenAI asked for it.
        # a shorter way would be to just append `job.model_dump_json()` entirely
        log.append(
            {
                "id": f"fc_{step}",
                "call_id": f"call_{step}",
                "type": "function_call",
                "name": job.action.action.__class__.__name__,
                "arguments": job.action.model_dump_json(),
            }
        )
        # now execute the tool by dispatching command to our handler
        try:
            result = store_api.dispatch(job.action.action)
            txt = result.model_dump_json(exclude_none=False, exclude_unset=True)
            print(f"{CLI_GREEN}OUT{CLI_CLR}: {txt}")
            
            # Store successful checkout results
            if isinstance(job.action, ApiAction) and isinstance(job.action.action, store.Req_CheckoutBasket):
                completed_checkouts.append(result)
        except ApiException as e:
            txt = e.detail
            # print to console as ascii red
            print(f"{CLI_RED}ERR: {e.api_error.error}{CLI_CLR}")

        # and now we add results back to the convesation history, so that agent
        # we'll be able to act on the results in the next reasoning step.
        log.append(
            {"type": "function_call_output", "output": txt, "call_id": f"call_{step}"}
        )
