import json
import logging
import time
from typing import Annotated, Any, Callable, List, Literal, Optional, Tuple, Union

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


# ============================================================================
# Shared Context
# ============================================================================

SHARED_CONTEXT = """
# Store Environment
You are an agent in a benchmark simulating interactions with an online store.

## Store System
Online store with products, shopping basket, coupons, and checkout system.

Actions:
products/list: List available products 	
basket/view: View current shopping basket 	
basket/add: Add product to shopping basket 	
basket/remove: Remove product from shopping basket 	
basket/checkout: Checkout and complete purchase 	
coupon/apply: Apply coupon code to basket 	
coupon/remove: Remove applied coupon from basket

## Products
ProductInfo:
    sku: str
    name: str
    available: int
    price: int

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

## Multi-Agent System
Three specialized agents work together:
1. Planner: Analyzes task and creates execution plan
2. Executor: Performs store actions and prepares basket
3. Cashier: Validates basket against requirements and approves or denies a checkout

## Guidelines
When outputting plans, notes, messages and other text write concise, practical and actionable points.
Avoid abstract and theoretical statements that can confuse other agents.
Do NOT mention or try to guess skus, coupons and other information that is not present in any of the prompts or tool calls. 
"""


# ============================================================================
# Models
# ============================================================================

class RunMeta(BaseModel):
    benchmark: str
    session_id: str


# ============================================================================
# Base Agent
# ============================================================================

class BaseAgent:
    """Base class for all agents with common functionality."""
    
    def __init__(
        self,
        model: str,
        task: TaskInfo,
        reasoning: ReasoningEffort,
        meta: RunMeta,
        agent_name: str,
        prompt_cache_prefix: str,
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
        
        self.prompt_cache_key = f"{prompt_cache_prefix}_{task.spec_id}"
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
        """Fetch current basket state. Requires store_api."""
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
        max_output_tokens: int = 1500,
        step: Optional[str] = None,
    ) -> Any:
        """Call LLM with structured output and optional logging."""
        if step:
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
            raise

        self.api.log_llm(
            task_id=self.task.task_id,
            model="openai/" + self.model,
            duration_sec=time.time() - started,
            usage=response.usage,
        )

        if not response.output_parsed:
            raise ValidationError("Nothing returned in output")

        return response.output_parsed


# ============================================================================
# Planner Agent
# ============================================================================

class CouponInfo(BaseModel):
    code: str
    probable_activation: str


class PlannerOutput(BaseModel):
    basket_checklist: List[str] = Field(
        ..., 
        description="ALL conditions that must be met for basket content to satisfy the task after checkout.",
        )
    relevant_items: List[str] = Field(..., description="Product names or descriptions relevant to the task")
    coupons: List[CouponInfo] = Field(..., description="Available coupon codes and how they likely activate")
    execution_plan: List[str] = Field(..., description="High-level steps to accomplish the task. Keep them short, 3-5 items for most tasks.")


PLANNER_PROMPT = """
# Planner Agent

1) Convert the task to a checklist
2) List relevant items and coupons
3) Create an execution plan.

## Examples

Example 1:
Input: "buy 2 apples"
Output:
{
  "basket_checklist": [
    "2 apples are in the basket",
    "no items except for apples are in the basket",
    "no coupons applied"
  ],
  "relevant_items": [
    "apples"
  ],
  "coupons": [],
  "execution_plan": [
    "List available products to find apples",
    "Add 2 apples to the basket",
    "Submit checkout"
  ]
}

Example 2:
Input: "buy whatever is cheaper from apple or samsung phones. coupons: TECHNO, FRUITS, BUNDLE3"
Output:
{
  "basket_checklist": [
    "either 1 apple phone or 1 samsung phone (not both) is in the basket",
    "the item in the basket is cheapest amongst all apple or samsung phones in stock",
    "no other items are in the basket",
    "one of the available coupons (TECHNO, FRUITS, BUNDLE3) is applied if applicable"
  ],
  "relevant_items": [
    "apple phones",
    "samsung phones",
    "iPhone models",
    "Galaxy models"
  ],
  "coupons": [
    {
      "code": "TECHNO",
      "probable_activation": "Likely applies discount to technology products like phones"
    },
    {
      "code": "FRUITS",
      "probable_activation": "Might apply to apple products"
    },
    {
      "code": "BUNDLE3",
      "probable_activation": "May require purchasing 3 items or apply to bundle deals"
    }
  ],
  "execution_plan": [
    "Go through ALL pages and find ALL apple and samsung phones which are available",
    "Try applying TECHNO coupon and measure it's discount",
    "Try applying FRUITS coupon and measure it's discount",
    "Try applying BUNDLE3 coupon and measure it's discount",
    "Calculate what will be the cheapest option among the phone + coupon pairs",
    "Submit basket for checkout"
  ]
}

Your output will be shown to other agents.

Be specific and actionable. Focus on what needs to be achieved, not implementation details.
"""


class PlannerAgent(BaseAgent):
    """Planner agent that analyzes task and creates execution plan."""
    
    def __init__(
        self,
        model: str,
        task: TaskInfo,
        reasoning: ReasoningEffort,
        meta: RunMeta,
            api: ERC3,
        llm_client: OpenAI = client,
    ):
        super().__init__(
            model=model,
            task=task,
            reasoning=reasoning,
            meta=meta,
            agent_name="planner",
            prompt_cache_prefix="planner",
            api=api,
            llm_client=llm_client,
        )
    
    def run(self) -> PlannerOutput:
        """Run planner once and return plan."""
        prompt = [
            {"role": "system", "content": SHARED_CONTEXT + PLANNER_PROMPT},
            {"role": "user", "content": self.task.task_text},
        ]
        
        output = self._call_llm(
            prompt=prompt,
            text_format=PlannerOutput,
            max_output_tokens=2000,
        )
        
        logger.info(f"PLANNER OUTPUT:\n{output.model_dump_json(indent=2)}")
        return output


# ============================================================================
# Executor Agent
# ============================================================================

class ExecutorApiAction(BaseModel):
    action_type: Literal["api_call"]
    action: Union[
        store.Req_ListProducts,
        store.Req_ViewBasket,
        store.Req_ApplyCoupon,
        store.Req_RemoveCoupon,
        store.Req_AddProductToBasket,
        store.Req_RemoveItemFromBasket,
    ]


class SubmitCheckout(BaseModel):
    action_type: Literal["submit_checkout"]
    note: str


class ReportImpossible(BaseModel):
    action_type: Literal["report_impossible"]
    reason: str


class ExecutorStep(BaseModel):
    current_state: str
    plan_remaining_steps_brief: Annotated[List[str], MinLen(1), MaxLen(5)]
    action: Union[
        ExecutorApiAction,
        SubmitCheckout,
        ReportImpossible,
    ]


EXECUTOR_PROMPT = """
# Executor Agent

Execute store actions to prepare the basket according to the plan.

Available actions:
- ListProducts: Browse available products (page limit is usually 5).
- ViewBasket: Check current basket state
- ApplyCoupon: Apply a coupon code
- RemoveCoupon: Remove current coupon
- AddProductToBasket: Add product by ID
- RemoveItemFromBasket: Remove item from basket

When basket is ready for checkout, use submit_checkout with a note explaining why it satisfies the task.

If task is impossible, use report_impossible with reason.

You cannot perform checkout directly - use submit_checkout to request cashier approval.

When searching for products you MUST iterate over all pages until next_offset is negative.
"""


class ExecutorState(BaseModel):
    messages: List[dict] = Field(default_factory=list)
    current_basket: Optional[Any] = None


class ExecutorAgent(BaseAgent):
    """Executor agent that performs store actions."""
    
    MAX_STEPS = 20
    
    def __init__(
        self,
        model: str,
        api: ERC3,
        task: TaskInfo,
        planner_output: PlannerOutput,
        reasoning: ReasoningEffort,
        meta: RunMeta,
        checkout_handler: Callable[[str], Tuple[bool, str]],
        llm_client: OpenAI = client,
    ):
        super().__init__(
            model=model,
            task=task,
            reasoning=reasoning,
            meta=meta,
            agent_name="executor",
            prompt_cache_prefix="executor",
            llm_client=llm_client,
            api=api,
        )
        
        self.planner_output = planner_output
        self.checkout_handler = checkout_handler
        
        planner_context = f"""
Planner Output:
- Basket Checklist: {json.dumps(planner_output.basket_checklist, indent=2)}
- Relevant Items: {json.dumps(planner_output.relevant_items, indent=2)}
- Coupons: {json.dumps([c.model_dump() for c in planner_output.coupons], indent=2)}
- Execution Plan: {json.dumps(planner_output.execution_plan, indent=2)}
"""
        
        self.state = ExecutorState(
            messages=[
                {"role": "system", "content": SHARED_CONTEXT + EXECUTOR_PROMPT},
                {"role": "user", "content": task.task_text},
                {"role": "user", "content": planner_context},
            ]
        )
    
    def _fetch_basket_state_for_prompt(self) -> str:
        """Fetch basket state and update executor state."""
        basket_txt = self._fetch_basket_state()
        try:
            basket_result = self.store_api.dispatch(store.Req_ViewBasket())
            self.state.current_basket = basket_result
        except ApiException:
            pass
        return f"Current basket state: {basket_txt}"
    
    def _build_prompt(self) -> List[dict]:
        prompt = list(self.state.messages)
        basket_msg = self._fetch_basket_state_for_prompt()
        prompt.append({"role": "user", "content": basket_msg})
        return prompt
    
    def _call_llm(self, prompt: List[dict], step: str) -> Optional[ExecutorStep]:
        try:
            return super()._call_llm(
                prompt=prompt,
                text_format=ExecutorStep,
                max_output_tokens=1500,
                step=step,
            )
        except ValidationError:
            logger.error("Executor failed to parse output")
            self.state.messages.append({
                "role": "assistant",
                "type": "message",
                "content": "<Model produced invalid response, try again>",
            })
            return None
    
    def _execute_action(self, job: ExecutorStep, step: str) -> str:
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
            
            if isinstance(job.action.action, store.Req_ListProducts) and result.next_offset > 0:
                txt += "\nMore items on the next page..."
            
            logger.info(f"OUT: {txt}")
            return txt
        except ApiException as e:
            logger.error(f"ERR: {e.api_error.error}")
            return e.detail
    
    def _add_action_result(self, result_txt: str, step: str):
        self.state.messages.append({
            "type": "function_call_output",
            "output": result_txt,
            "call_id": f"call_{step}",
        })
    
    def _handle_submit_checkout(self, submission: SubmitCheckout, step: str) -> bool:
        """Process checkout submission via provided handler."""
        self.state.messages.append({
            "id": f"fc_{step}",
            "call_id": f"call_{step}",
            "type": "function_call",
            "name": "SubmitCheckout",
            "arguments": submission.model_dump_json(),
        })
        
        success, result_txt = self.checkout_handler(submission.note)
        self._add_action_result(result_txt, step)
        return success
    
    def run(self) -> bool:
        """Run executor until checkout completes or impossible is reported."""
        for i in range(self.MAX_STEPS):
            step = f"step_{i + 1}"
            logger.info(f"Executor {step}...")
            
            prompt = self._build_prompt()
            job = self._call_llm(prompt, step)
            
            if not job:
                continue
            
            logger.debug(job.model_dump_json(indent=2))
            
            if isinstance(job.action, ReportImpossible):
                logger.warning(f"Task impossible: {job.action.reason}")
                return None
            
            if isinstance(job.action, SubmitCheckout):
                logger.info(f"Checkout submitted: {job.action.note}")
                success = self._handle_submit_checkout(job.action, step)
                if success:
                    logger.info("Checkout completed successfully")
                    return True
                
                logger.info("Checkout attempt failed, continuing execution")
                continue
            
            logger.info(f"{job.plan_remaining_steps_brief[0]}\n  {job.action.action}")
            
            result_txt = self._execute_action(job, step)
            self._add_action_result(result_txt, step)
        
        logger.warning("Executor reached max steps")
        return False


# ============================================================================
# Cashier Agent
# ============================================================================

class CashierDecision(BaseModel):
    approved: bool
    reason: str


CASHIER_PROMPT = """
# Cashier Agent

Review the basket against the basket checklist from the planner.

If all checklist conditions are met, approve the checkout.
If any condition is not satisfied, deny with specific reason.

Be strict - only approve if basket clearly satisfies all requirements.
"""


class CashierAgent(BaseAgent):
    """Cashier agent that validates basket and approves/denies checkout."""
    
    def __init__(
        self,
        model: str,
        api: ERC3,
        task: TaskInfo,
        planner_output: PlannerOutput,
        checkout_note: str,
        reasoning: ReasoningEffort,
        meta: RunMeta,
        llm_client: OpenAI = client,
    ):
        super().__init__(
            model=model,
            task=task,
            reasoning=reasoning,
            meta=meta,
            agent_name="cashier",
            prompt_cache_prefix="cashier",
            llm_client=llm_client,
            api=api,
        )
        
        self.planner_output = planner_output
        self.checkout_note = checkout_note
    
    def run(self) -> CashierDecision:
        """Run cashier to approve or deny checkout."""
        checklist_txt = json.dumps(self.planner_output.basket_checklist, indent=2)
        basket_txt = self._fetch_basket_state()
        
        prompt = [
            {"role": "system", "content": SHARED_CONTEXT + CASHIER_PROMPT},
            {"role": "user", "content": f"Task: {self.task.task_text}"},
            {"role": "user", "content": f"Basket Checklist:\n{checklist_txt}"},
            {"role": "user", "content": f"Executor Note: {self.checkout_note}"},
            {"role": "user", "content": f"Current Basket:\n{basket_txt}"},
        ]
        
        decision = self._call_llm(
            prompt=prompt,
            text_format=CashierDecision,
            max_output_tokens=500,
        )
        
        logger.info(f"CASHIER DECISION: {'APPROVED' if decision.approved else 'DENIED'}")
        logger.info(f"Reason: {decision.reason}")
        
        return decision


# ============================================================================
# Orchestrator
# ============================================================================

class MultiAgentStoreAgent:
    """Orchestrates planner, executor, and cashier agents."""
    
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
    
    def _handle_checkout_submission(
        self, planner_output: PlannerOutput, checkout_note: str
    ) -> Tuple[bool, str]:
        """Run cashier + checkout flow for executor submission."""
        logger.info("=" * 40)
        logger.info("CASHIER: Starting...")
        cashier = CashierAgent(
            self.model,
            self.api,
            self.task,
            planner_output,
            checkout_note,
            self.reasoning,
            self.meta,
            self.llm_client,
        )
        decision = cashier.run()
        
        if not decision.approved:
            logger.warning(f"CASHIER DENIED: {decision.reason}")
            return False, f"Checkout denied: {decision.reason}"
        
        logger.info("=" * 40)
        logger.info("CASHIER APPROVED - Performing checkout...")
        try:
            result = self.store_api.dispatch(store.Req_CheckoutBasket())
            success_txt = result.model_dump_json(indent=2)
            logger.info(f"CHECKOUT SUCCESS: {success_txt}")
            return True, f"Checkout approved: {decision.reason}\n{success_txt}"
        except ApiException as e:
            logger.error(f"CHECKOUT ERROR: {e.detail}")
            return False, f"Checkout error: {e.detail}"
    
    def run(self):
        """Run all agents in sequence."""
        logger.info("=" * 40)
        logger.info("PLANNER: Starting...")
        planner = PlannerAgent(self.model, self.task, self.reasoning, self.meta,    self.api, self.llm_client)
        planner_output = planner.run()
        
        logger.info("=" * 40)
        logger.info("EXECUTOR: Starting...")
        executor = ExecutorAgent(
            self.model,
            self.api,
            self.task,
            planner_output,
            self.reasoning,
            self.meta,
            checkout_handler=lambda note: self._handle_checkout_submission(
                planner_output, note
            ),
            llm_client=self.llm_client,
        )
        success = executor.run()
        
        if not success:
            logger.warning("Executor did not complete checkout")
            return


# ============================================================================
# Backward Compatibility
# ============================================================================

def run_agent(model: str, api: ERC3, task: TaskInfo, reasoning: ReasoningEffort, meta: RunMeta):
    """Backward-compatible wrapper function."""
    agent = MultiAgentStoreAgent(model, api, task, reasoning, meta)
    agent.run()
