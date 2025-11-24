import json
import logging
import time
from typing import Annotated, Any, List, Literal, Optional, Union

from annotated_types import MaxLen, MinLen
from erc3 import ERC3, ApiException, TaskInfo, store
from openai import OpenAI
from openai.types.shared_params import Reasoning, ReasoningEffort
from pydantic import BaseModel, Field, ValidationError

# Use LiteLLM proxy endpoint for caching
LITELLM_PROXY_URL = "http://localhost:4000"
client = OpenAI(
    base_url=f"{LITELLM_PROXY_URL}/v1",
    api_key="my-litellm-master-key",
)

logger = logging.getLogger(__name__)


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

class RunMeta(BaseModel):
    benchmark: str
    session_id: str


class AgentState(BaseModel):
    """State model for the store agent."""
    messages: List[dict] = Field(default_factory=list, description="Conversation history")
    current_basket: Optional[Any] = Field(default=None, description="Current basket state")
    completed_checkouts: List[Any] = Field(default_factory=list, description="List of completed checkout results")

def _check_exploration_warning(job: NextStep, action_description: str) -> Optional[str]:
    """Check if agent is trying to finish/checkout without exploring all options."""
    if not job.all_products_viewed:
        flag_name = "all_products_viewed"
    elif not job.all_coupons_tried:
        flag_name = "all_coupons_tried"
    else:
        return None
    
    return (
        f"You set `{flag_name}` as False and already trying to {action_description}. "
        f"Are you sure you don't want to explore more options? "
        f"Set value to true to dismiss this warning."
    )


class StoreAgent:
    """Autonomous agent for executing tasks in an online store."""
    
    MAX_STEPS = 20
    
    def __init__(
        self,
        model: str,
        api: ERC3,
        task: TaskInfo,
        reasoning: ReasoningEffort,
        meta: RunMeta,
        llm_client: OpenAI = client,
    ):
        self.model = model
        self.api = api
        self.task = task
        self.reasoning = reasoning
        self.meta = meta
        self.llm_client = llm_client
        self.store_api = api.get_store_client(task)
        
        self.state = AgentState(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": task.task_text},
            ]
        )
        
        self.prompt_cache_key = f"task_{task.spec_id}"
        self.tracing_metadata = self._build_tracing_metadata()
        logger.info(f'Meta:\n{json.dumps(self.tracing_metadata, indent=2)}')
    
    def _build_tracing_metadata(self) -> dict:
        """Build tracing metadata for LLM requests."""
        return {
            "run_name": f"session-{self.meta.session_id}",
            "project_name": "pr-artistic-sweatsuit-27",
            "tags": [
                f"benchmark:{self.meta.benchmark}",
                f"spec_id:{self.task.spec_id}",
                f"task_id:{self.task.task_id}",
                f"session_id:{self.meta.session_id}",
            ],
        }
    
    def _fetch_basket_state(self) -> str:
        """Fetch current basket state and update agent state."""
        try:
            basket_result = self.store_api.dispatch(store.Req_ViewBasket())
            basket_txt = basket_result.model_dump_json(
                exclude_none=True, exclude_unset=True
            )
            self.state.current_basket = basket_result
            logger.info(f"BASKET: {basket_txt}")
            return f"Current basket state: {basket_txt}"
        except ApiException as e:
            logger.error(f"BASKET_ERR: {e.api_error.error}")
            return f"Basket check error: {e.detail}"
    
    def _format_completed_checkouts(self) -> Optional[str]:
        """Format completed checkouts for prompt inclusion."""
        if not self.state.completed_checkouts:
            return None
        
        checkouts_list = [
            checkout.model_dump(exclude_none=True, exclude_unset=True)
            for checkout in self.state.completed_checkouts
        ]
        checkouts_txt = json.dumps(checkouts_list, indent=2)
        logger.info(f"COMPLETED_CHECKOUTS: {checkouts_txt}")
        return f"Completed checkouts: {checkouts_txt}"
    
    def _build_prompt(self) -> List[dict]:
        """Build the prompt for LLM including current state."""
        prompt = list(self.state.messages)
        
        basket_msg = self._fetch_basket_state()
        prompt.append({"role": "user", "content": basket_msg})
        
        checkouts_msg = self._format_completed_checkouts()
        if checkouts_msg:
            prompt.append({"role": "user", "content": checkouts_msg})
        
        return prompt
    
    def _call_llm(self, prompt: List[dict], step: str) -> Optional[NextStep]:
        """Call LLM to get next step."""
        self.tracing_metadata["step_idx"] = step
        started = time.time()
        
        try:
            response = self.llm_client.responses.parse(
                model=self.model,
                input=prompt,
                text_format=NextStep,
                reasoning=Reasoning(effort=self.reasoning),
                prompt_cache_key=self.prompt_cache_key,
                max_output_tokens=1500,
                extra_body={"metadata": self.tracing_metadata},
            )
        except ValidationError:
            logger.error("Failed to parse output 🤦")
            self.state.messages.append({
                "role": "assistant",
                "type": "message",
                "content": "<Model produced invalid response, try again>",
            })
            return None
        
        self.api.log_llm(
            task_id=self.task.task_id,
            model="openai/" + self.model,
            duration_sec=time.time() - started,
            usage=response.usage,
        )
        
        return response.output_parsed
    
    def _handle_report_action(self, job: NextStep) -> bool:
        """Handle report actions (success/impossible). Returns True if should continue."""
        warning_msg = _check_exploration_warning(job, "quit")
        if warning_msg:
            logger.warning(f"WARNING: {warning_msg}")
            self.state.messages.append({
                "role": "user",
                "content": warning_msg,
            })
            return True
        
        if isinstance(job.action.action, ReportTaskSuccess):
            logger.info("Task success! Summary:")
            logger.info(job.action.action.short_summary)
            return False
        
        if isinstance(job.action.action, ReportTaskImpossible):
            logger.warning("Task failed! Reason:")
            logger.warning(job.action.action.reason)
            return False
        
        return True
    
    def _handle_checkout_warning(self, job: NextStep) -> bool:
        """Check for checkout warnings. Returns True if should continue (skip action)."""
        if not (isinstance(job.action, ApiAction) and 
                isinstance(job.action.action, store.Req_CheckoutBasket)):
            return False
        
        warning_msg = _check_exploration_warning(job, "checkout")
        if warning_msg:
            logger.warning(f"WARNING: {warning_msg}")
            self.state.messages.append({
                "role": "user",
                "content": warning_msg,
            })
            return True
        
        return False
    
    def _execute_action(self, job: NextStep, step: str) -> str:
        """Execute the action and return result text."""
        self.state.messages.append({
            "id": f"fc_{step}",
            "call_id": f"call_{step}",
            "type": "function_call",
            "name": job.action.action.__class__.__name__,
            "arguments": job.action.model_dump_json(),
        })
        
        try:
            result = self.store_api.dispatch(job.action.action)
            txt = result.model_dump_json(exclude_none=False, exclude_unset=True)
            logger.info(f"OUT: {txt}")
            
            if (isinstance(job.action, ApiAction) and 
                isinstance(job.action.action, store.Req_CheckoutBasket)):
                self.state.completed_checkouts.append(result)
            
            return txt
        except ApiException as e:
            logger.error(f"ERR: {e.api_error.error}")
            return e.detail
    
    def _add_action_result(self, result_txt: str, step: str):
        """Add action result to conversation history."""
        self.state.messages.append({
            "type": "function_call_output",
            "output": result_txt,
            "call_id": f"call_{step}",
        })
    
    def run(self):
        """Run the agent until task completion or max steps reached."""
        for i in range(self.MAX_STEPS):
            step = f"step_{i + 1}"
            logger.info(f"Next {step}... ")
            
            prompt = self._build_prompt()
            job = self._call_llm(prompt, step)
            
            if not job:
                continue
            
            logger.debug(job.model_dump_json(indent=2))
            
            if isinstance(job.action, ReportAction):
                if not self._handle_report_action(job):
                    break
                continue
            
            logger.debug(f"{job.plan_remaining_steps_brief[0]}\n  {job.action.action}")
            
            if self._handle_checkout_warning(job):
                continue
            
            result_txt = self._execute_action(job, step)
            self._add_action_result(result_txt, step)


def run_agent(model: str, api: ERC3, task: TaskInfo, reasoning: ReasoningEffort, meta: RunMeta):
    """Backward-compatible wrapper function."""
    agent = StoreAgent(model, api, task, reasoning, meta)
    agent.run()
