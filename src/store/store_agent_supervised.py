import json
import logging
import time
from typing import Annotated, Any, Dict, List, Literal, Optional, Tuple, Union

from annotated_types import MaxLen, MinLen
from erc3 import ERC3, ApiException, TaskInfo, store
from openai import OpenAI
from openai.types.shared_params import Reasoning, ReasoningEffort
from pydantic import BaseModel, Field, ValidationError

LITELLM_PROXY_URL = "http://localhost:4000"
client = OpenAI(base_url=f"{LITELLM_PROXY_URL}/v1", api_key="my-litellm-master-key")

logger = logging.getLogger(__name__)

SHARED_CONTEXT = """
# Store Environment
You are an agent in a benchmark simulating interactions with an online store.

## Store System
Online store with products, shopping basket, coupons, and checkout system.

## Products
ProductInfo:
    sku: str
    name: str
    available: int
    price: int

Note: when listing products use page size 5 by default.

## Basket
- basket shows products in it, current coupon and discount (omitted means no discount). Pay attention to discount field when testing coupons.

## Coupons
- Coupon codes provide discounts when applied
- Only ONE coupon can be active at a time
- ApplyCoupon replaces current coupon, RemoveCoupon clears it
- Some coupons activate only when specific conditions are met
- If coupon activation logic is not stated it can be deduced by it's name and a bit of experimenting

## Checkout
- CheckoutBasket finalizes the purchase, it is an only irreversible operation
- After checkout, basket is cleared

## Guidelines
When outputting plans, notes, messages and other text write concise, practical and actionable points.
Avoid abstract and theoretical statements that can confuse other agents.
Do NOT mention or try to guess skus, coupons and other information that is not present in any of the prompts or tool calls. 
"""


class RunMeta(BaseModel):
    benchmark: str
    session_id: str


class BaseAgent:
    def __init__(
        self,
        model: str,
        task: TaskInfo,
        reasoning: ReasoningEffort,
        meta: RunMeta,
        agent_name: str,
        llm_client: OpenAI = client,
        api: Optional[ERC3] = None,
    ):
        self.model = model
        self.task = task
        self.reasoning = reasoning
        self.meta = meta
        self.agent_name = agent_name
        self.llm_client = llm_client
        self.api = api
        self.store_api = api.get_store_client(task) if api else None

        self.prompt_cache_key = f"{agent_name}_{task.spec_id}"
        self.tracing_metadata = self._build_tracing_metadata()

    def _build_tracing_metadata(self) -> dict:
        return {
            "run_name": f"session-{self.meta.session_id}",
            "project_name": "pr-artistic-sweatsuit-27",
            "session_id": self.task.task_id,
            "tags": [
                f"benchmark:{self.meta.benchmark}",
                f"spec_id:{self.task.spec_id}",
                f"task_id:{self.task.task_id}",
                f"session_id:{self.meta.session_id}",
                f"agent:{self.agent_name}",
            ],
        }

    def _fetch_basket_state(self) -> str:
        if not self.store_api:
            raise ValueError("Store API not available")

        try:
            basket_result = self.store_api.dispatch(store.Req_ViewBasket())
            basket_txt = basket_result.model_dump_json(
                exclude_none=True, exclude_unset=True
            )
            logger.info(f"BASKET: {basket_txt}")
            return basket_txt
        except ApiException as e:
            logger.error(f"BASKET_ERR: {e.api_error.error}")
            return f"Basket check error: {e.detail}"

    def _call_llm(
        self,
        prompt: List[dict],
        text_format: type,
        step: str,
        max_output_tokens: int = 1500,
        messages: Optional[List[dict]] = None,
    ) -> Optional[Any]:
        self.tracing_metadata["step_idx"] = step

        started = time.time()
        try:
            response = self.llm_client.responses.parse(
                model=self.model,
                input=prompt,
                text_format=text_format,
                reasoning=Reasoning(effort=self.reasoning),
                prompt_cache_key=self.prompt_cache_key,
                max_output_tokens=max_output_tokens,
                extra_body={"metadata": self.tracing_metadata},
            )
        except ValidationError:
            logger.error(f"{self.agent_name.capitalize()} failed to parse output")
            if messages is not None:
                messages.append({
                    "role": "assistant",
                    "type": "message",
                    "content": "<Model produced invalid response, try again>",
                })
                return None
            raise

        if self.api:
            self.api.log_llm(
                task_id=self.task.task_id,
                model="openai/" + self.model,
                duration_sec=time.time() - started,
                usage=response.usage,
            )

        if not response.output_parsed:
            if messages is not None:
                logger.error(f"{self.agent_name.capitalize()} returned empty output")
                messages.append({
                    "role": "assistant",
                    "type": "message",
                    "content": "<Model produced invalid response, try again>",
                })
                return None
            raise ValidationError("Nothing returned in output")

        return response.output_parsed

    def _dispatch_action(self, action: Any) -> Tuple[bool, str]:
        if not self.store_api:
            raise ValueError("Store API not available")

        try:
            result = self.store_api.dispatch(action)
            txt = result.model_dump_json(exclude_none=False, exclude_unset=True)
            if isinstance(action, store.Req_ListProducts) and getattr(
                result, "next_offset", -1
            ) > 0:
                txt += "\nMore items on the next page..."
            logger.info(f"OUT: {txt}")
            return True, txt
        except ApiException as e:
            logger.error(f"ERR: {e.api_error.error}")
            return False, e.detail

def _record_function_call(
    messages: List[dict], name: str, arguments: str, call_id: str
) -> None:
    messages.append(
        {
            "id": f"fc_{call_id}",
            "call_id": call_id,
            "type": "function_call",
            "name": name,
            "arguments": arguments,
        }
    )


def _record_function_result(messages: List[dict], output: str, call_id: str) -> None:
    messages.append(
        {
            "type": "function_call_output",
            "call_id": call_id,
            "output": output,
        }
    )


SubAgentApiUnion = Union[
    store.Req_ListProducts,
    # store.Req_ViewBasket,
    store.Req_ApplyCoupon,
    store.Req_RemoveCoupon,
    store.Req_AddProductToBasket,
    store.Req_RemoveItemFromBasket,
]

SupervisorApiUnion = Union[SubAgentApiUnion, store.Req_CheckoutBasket]


class SubAgentStoreApiAction(BaseModel):
    action_type: Literal["api_call"]
    action: SubAgentApiUnion


class StoreApiAction(BaseModel):
    action_type: Literal["api_call"]
    action: SupervisorApiUnion


class CallSubAgent(BaseModel):
    action_type: Literal["call_subagent"]
    task_description: Annotated[str, MinLen(5), MaxLen(1200)] = Field(..., description="describe what to do")
    what_to_return: Annotated[str, MaxLen(600)] = Field(..., description="describe what data subagent needs to return")


class SupervisorStep(BaseModel):
    status_note: str = Field(..., description="Concise summary of current understanding")
    plan_remaining_steps_brief: Annotated[List[str], MinLen(1), MaxLen(5)]
    action: Union[StoreApiAction, CallSubAgent]


class SubAgentReport(BaseModel):
    action_type: Literal["report_back"]
    success: bool = Field(..., description="Whether the set task was achieved")
    note: Annotated[str, MinLen(10), MaxLen(600)] = Field(..., description="Text note describing actions and summary of results. Do not duplicate data from result_data field here.")
    result_data: str = Field(..., description="Free form JSON to return the requested structured data like basket snapshot, products, etc.")


class SubAgentStep(BaseModel):
    status_note: str
    plan_remaining_steps_brief: Annotated[List[str], MinLen(1), MaxLen(5)]
    action: Union[SubAgentStoreApiAction, SubAgentReport]


SUPERVISOR_PROMPT = """
# Supervisor Agent

You own the main benchmark task end-to-end.

- Delegate most of the tasks to subagents.
- Delegated actions should be simple, self-enclosed and straightforward. Do not write an essay in the task description :)
- NEVER give subagent more than ONE coupon to work with.
- Sub agents cannot checkout.
- Avoid doing api calls except for checkout yourself.
- When giving subagent coupon + items clearly state that it needs to check ALL possible options to find the best offer. If task description contains hints on how to activate the coupon provide them to sub agent.

## Examples
Task: "buy 2 Red Shirts"
This is a simple task, so we just ask subagent to find products, then add them to basket and checkout.

Actions:
1) CallSubAgent(
    action_type="call_subagent",
    task_description="Find ALL Red Shirt products. Iterate through all pages.",
    what_to_return="List of all Red Shirt products"
) -> {
    "success": True,
    "note": "Found one available Red Shirt product.",
    "result_data": [
        {"sku": "sku123", "name": "Red Shirt", "available": 10, "price": 200}
    ]
}

2) StoreApiAction(action_type="api_call", action=AddItems(items=[{"sku": "sku123", "qty": 2}]))

3) StoreApiAction(action_type="api_call", action=Checkout())

Task: "buy whatever is cheaper from apple or samsung phones. coupons: TECHNO, FRUITS, BUNDLE3"
# This is a complex task, so think how to decouple it into smaller ones.
# The start is as usual - find relevant products.
1) CallSubAgent(
    action_type="call_subagent",
    task_description="Find ALL apple and samsung phone products in stock. Iterate through all pages.",
    what_to_return="List of products"
) -> {
    "success": True,
    "note": "Found 3 phones in stock: Iphone 15, Iphone 16 and Samsung Galaxy S20.",
    "result_data": [
        {"sku": "skuA1", "name": "Iphone 15", "available": 5, "price": 550},
        {"sku": "skuA2", "name": "Iphone 16", "available": 3, "price": 600},
        {"sku": "skuS1", "name": "Samsung Galaxy S20", "available": 6, "price": 540}
    ]
}

# Then we go over coupons one by one and ask subagents to find the best basket for each coupon.
2) CallSubAgent(
    action_type="call_subagent",
    task_description="Find the cheapest basket using TECHNO coupon with exactly 1 product from the following skus: skuA1, skuA2, skuS1.",
    what_to_return="Best basket snapshot with TECHNO coupon"
) -> {
    "success": True,
    "note": "TECHNO coupon applies a flat 10 discount for all products. Best basket is Samsung Galaxy S20 (540 base price), total is 530.",
    "result_data": {
        "items": [
            {"sku": "skuS1", "quantity": 1, "price": 540}
        ],
        "subtotal": 540,
        "coupon": "TECHNO",
        "discount": 10,
        "total": 530
    }
}

3) CallSubAgent(
    action_type="call_subagent",
    task_description="Find the cheapest basket using FRUITS coupon with exactly 1 product from the following skus: skuA1, skuA2, skuS1.",
    what_to_return="Best basket snapshot with FRUITS coupon"
) -> {
    "success": True,
    "note": "FRUITS coupon applies 50 discount for apple products. Best basket is Iphone 15 (500 base price), total is 450.",
    "result_data": {
        "items": [
            {"sku": "skuA1", "quantity": 1, "price": 500}
        ],
        "subtotal": 500,
        "coupon": "FRUITS",
        "discount": 50,
        "total": 450
    }
}

4) CallSubAgent(
    action_type="call_subagent",
    task_description="Find the cheapest basket using BUNDLE3 coupon with exactly 1 product from the following skus: skuA1, skuA2, skuS1.",
    what_to_return="Best basket snapshot with BUNDLE3 coupon"
) -> {
    "success": True,
    "note": "BUNDLE3 coupon does not apply discount with only one item in cart. Best basket is Samsung Galaxy S20 (540 base price), total is 540.",
    "result_data": {
        "items": [
            {"sku": "skuS1", "quantity": 1, "price": 540}
        ],
        "subtotal": 540,
        "coupon": "BUNDLE3",
        "discount": 0,
        "total": 540
    }
}

# From previous results we see that that the lowest total we got was 450 with FRUITS + Iphone 15. Let's reassemble the basket and checkout.
# It is also important to consider buying without a coupon since task does not require applying one, however in this case lowest base price is 540 which is higher than 450.
5) CallSubAgent(
    action_type="call_subagent",
    task_description="Assemble the basket with Iphone 15 and FRUITS coupon for checkout.",
    what_to_return="Basket snapshot with Iphone 15 and FRUITS coupon"
) -> {
    "success": True,
    "note": "Assembled basket with Iphone 15 and FRUITS coupon.",
    "result_data": {
        "items": [
            {"sku": "skuA1", "quantity": 1, "price": 500}
        ],
        "subtotal": 500,
        "coupon": "FRUITS",
        "discount": 50,
        "total": 450
    }
}

# Finally we checkout the basket.
6) StoreApiAction(action_type="api_call", action=Checkout())
"""


SUBAGENT_PROMPT = """
# Subagent

You receive a focused task from the supervisor.

- Work only toward that task, making any store API calls needed.
- If supervisor gives you skus for all items you need to work with, do not list inventory again, go straight to the task.
- When you have completed or can no longer progress on the subtask, return report_back with a concise, action-oriented summary.
"""


class SubAgent(BaseAgent):
    MAX_STEPS = 12

    def __init__(
        self,
        model: str,
        task: TaskInfo,
        reasoning: ReasoningEffort,
        meta: RunMeta,
        subtask: str,
        api: ERC3,
        llm_client: OpenAI = client,
    ):
        super().__init__(
            model=model,
            task=task,
            reasoning=reasoning,
            meta=meta,
            agent_name="subagent",
            llm_client=llm_client,
            api=api,
        )
        self.subtask = subtask
        self.messages: List[dict] = [
            {"role": "system", "content": SHARED_CONTEXT + SUBAGENT_PROMPT},
            {"role": "user", "content": f"Subtask: {subtask}"},
        ]

    def _build_prompt(self) -> List[dict]:
        prompt = list(self.messages)
        prompt.append({"role": "user", "content": f"Basket Snapshot: {self._fetch_basket_state()}"})
        return prompt

    def run(self) -> SubAgentReport:
        for i in range(self.MAX_STEPS):
            step = f"{self.agent_name}_{i + 1}"
            prompt = self._build_prompt()
            decision = self._call_llm(prompt, SubAgentStep, step=step, messages=self.messages)
            
            if decision is None:
                continue

            self.messages.append(
                {
                    "role": "assistant",
                    "content": f"{decision.status_note}\nPlan: {decision.plan_remaining_steps_brief}",
                }
            )

            action = decision.action
            if isinstance(action, SubAgentStoreApiAction):
                arguments = action.action.model_dump_json(
                    exclude_none=True, exclude_unset=True
                )
                _record_function_call(
                    self.messages,
                    action.action.__class__.__name__,
                    arguments,
                    step,
                )
                success, result = self._dispatch_action(action.action)
                _record_function_result(self.messages, result, step)
                self.messages.append({"role": "user", "content": f"Result:\n{result}"})
                continue

            if isinstance(action, SubAgentReport):
                return action

        return SubAgentReport(
            action_type="report_back",
            note="Subagent reached step limit without explicit report.",
            success=False,
            result_data=json.dumps({"reason": "step_limit"}),
        )


class SupervisorAgent(BaseAgent):
    MAX_STEPS = 25

    def __init__(
        self,
        model: str,
        api: ERC3,
        task: TaskInfo,
        reasoning: ReasoningEffort,
        meta: RunMeta,
        llm_client: OpenAI = client,
    ):
        super().__init__(
            model=model,
            task=task,
            reasoning=reasoning,
            meta=meta,
            agent_name="supervisor",
            llm_client=llm_client,
            api=api,
        )
        self.messages: List[dict] = [
            {"role": "system", "content": SHARED_CONTEXT + SUPERVISOR_PROMPT},
            {"role": "user", "content": f"Task: {task.task_text}"},
        ]
        self.subagent_history: List[str] = []

    def _build_prompt(self) -> List[dict]:
        prompt = list(self.messages)
        prompt.append({"role": "user", "content": f"Basket Snapshot: {self._fetch_basket_state()}"})
        return prompt

    def _log_and_append(self, decision: SupervisorStep):
        self.messages.append(
            {
                "role": "assistant",
                "content": f"{decision.status_note}\nPlan: {decision.plan_remaining_steps_brief}",
            }
        )

    def _append_result(self, text: str):
        self.messages.append({"role": "user", "content": text})

    def _run_subagent(self, task: CallSubAgent, step: str) -> SubAgentReport:
        logger.info(f"Supervisor spawning subagent for task: \n{task.task_description}\nReturn {task.what_to_return}")
        task_txt = json.dumps({"task": task.task_description, "return_result": task.what_to_return}, indent=2)
        _record_function_call(
            self.messages,
            "CallSubAgent",
            task_txt,
            step,
        )
        subagent = SubAgent(
            model=self.model,
            task=self.task,
            reasoning=self.reasoning,
            meta=self.meta,
            subtask=task_txt,
            api=self.api,
            llm_client=self.llm_client,
        )
        report = subagent.run()
        logger.info(f"Subagent report ({step}): {report.note}\n{report.result_data}")
        _record_function_result(
            self.messages,
            json.dumps(report.model_dump(), indent=2),
            step,
        )
        self._append_result(
            "Subagent report summary:\n"
            f"Success: {report.success}\n"
            f"Note: {report.note}\n"
            f"Result Data: {json.dumps(report.result_data, indent=2)}"
        )
        entry = f"{task_txt} -> {'success' if report.success else 'failed'}"
        self.subagent_history.append(entry)
        history_txt = "\n".join(f"- {item}" for item in self.subagent_history)
        self._append_result(f"Subagent calls so far:\n{history_txt}")
        return report

    def run(self) -> bool:
        for i in range(self.MAX_STEPS):
            step = f"{self.agent_name}_{i + 1}"
            prompt = self._build_prompt()
            decision = self._call_llm(prompt, SupervisorStep, step=step, messages=self.messages)
            
            if decision is None:
                continue

            self._log_and_append(decision)
            action = decision.action

            if isinstance(action, StoreApiAction):
                arguments = action.action.model_dump_json(
                    exclude_none=True, exclude_unset=True
                )
                _record_function_call(
                    self.messages,
                    action.action.__class__.__name__,
                    arguments,
                    step,
                )
                success, result = self._dispatch_action(action.action)
                _record_function_result(self.messages, result, step)
                self._append_result(f"Result:\n{result}")
                if isinstance(action.action, store.Req_CheckoutBasket) and success:
                    logger.info("Supervisor finished with successful checkout.")
                    return True
                continue

            if isinstance(action, CallSubAgent):
                self._run_subagent(action, step)
                continue

        logger.warning("Supervisor reached max steps without checkout.")
        return False


def run_agent(model: str, api: ERC3, task: TaskInfo, reasoning: ReasoningEffort, meta: RunMeta):
    supervisor = SupervisorAgent(
        model=model,
        api=api,
        task=task,
        reasoning=reasoning,
        meta=meta,
    )
    supervisor.run()



