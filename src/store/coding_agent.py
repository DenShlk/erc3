"""Coding agent that executes Python code snippets to solve store tasks."""
import logging
import time
from typing import Annotated, List, Union, Literal, Optional, Any, Tuple
from annotated_types import MaxLen, MinLen
from pydantic import BaseModel, Field, ValidationError

from erc3 import ERC3, TaskInfo
from erc3.store.client import StoreClient
from openai import OpenAI
from openai.types.shared_params import Reasoning, ReasoningEffort

from src.store.coding.sandbox import CodeSandbox, SandboxResult
from src.store.coding import CODING_AGENT_PROMPT


class RunMeta(BaseModel):
    benchmark: str
    session_id: str

LITELLM_PROXY_URL = "http://localhost:4000"
client = OpenAI(base_url=f"{LITELLM_PROXY_URL}/v1", api_key="my-litellm-master-key")

logger = logging.getLogger(__name__)


class ReportTaskCompletion(BaseModel):
    tool: Literal["report_completion"]
    completed_steps_laconic: List[str]
    code: Literal["completed", "failed"]


class ExecuteCode(BaseModel):
    tool: Literal["execute_code"]
    python_code: Annotated[str, MinLen(10), MaxLen(2000)] = Field(
        ..., description="Python code snippet to execute"
    )


class NextStep(BaseModel):
    current_state: str
    plan_remaining_steps_brief: Annotated[List[str], MinLen(1), MaxLen(5)] = Field(
        ..., description="Brief plan of remaining steps"
    )
    task_completed: bool
    function: Union[ReportTaskCompletion, ExecuteCode] = Field(
        ..., description="Next action: execute code or report completion"
    )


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


def _strip_code_blocks(code: str) -> str:
    """Strip markdown code block markers from code."""
    code = code.strip()
    # Remove opening ```python or ```
    if code.startswith("```python"):
        code = code[9:].lstrip()
    elif code.startswith("```"):
        code = code[3:].lstrip()
    # Remove closing ```
    if code.endswith("```"):
        code = code[:-3].rstrip()
    return code


class CodingAgent:
    """Agent that solves store tasks by executing Python code snippets."""
    
    def __init__(
        self,
        model: str,
        task: TaskInfo,
        reasoning: ReasoningEffort,
        meta: RunMeta,
        api: ERC3,
        llm_client: OpenAI = client,
    ):
        self.model = model
        self.task = task
        self.reasoning = reasoning
        self.meta = meta
        self.api = api
        self.llm_client = llm_client
        self.store_client: StoreClient = api.get_store_client(task)
        self.sandbox = CodeSandbox(self.store_client)
        
        self.prompt_cache_key = f"coding_agent_{task.spec_id}"
        self.tracing_metadata = self._build_tracing_metadata()
        
        self.messages: List[dict] = [
            {"role": "system", "content": CODING_AGENT_PROMPT},
            {"role": "user", "content": task.task_text},
        ]
    
    def _build_tracing_metadata(self) -> dict:
        return {
            "run_name": f"session-{self.meta.session_id}",
            "project_name":  "pr-artistic-sweatsuit-27",
            # "session_id": self.task.task_id, needs to match some stupid regex
            "tags": [
                f"benchmark:{self.meta.benchmark}",
                f"spec_id:{self.task.spec_id}",
                f"task_id:{self.task.task_id}",
                f"session_id:{self.meta.session_id}",
                f"agent:coding_agent",
            ],
        }
    
    def _build_prompt(self) -> List[dict]:
        """Build prompt from messages."""
        return list(self.messages)
    
    def _call_llm(
        self,
        prompt: List[dict],
        text_format: type,
        step: str,
        max_output_tokens: int = 2000,
        messages: Optional[List[dict]] = None,
    ) -> Optional[Any]:
        """Call LLM to get next step decision."""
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
            logger.error("CodingAgent failed to parse output")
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
                logger.error("CodingAgent returned empty output")
                messages.append({
                    "role": "assistant",
                    "type": "message",
                    "content": "<Model produced invalid response, try again>",
                })
                return None
            raise ValidationError("Nothing returned in output")
        
        return response.output_parsed
    
    def _execute_code(self, code: str) -> Tuple[bool, str]:
        """Execute code in sandbox and return result."""
        logger.info(f"Executing code snippet:\n{code}")
        result: SandboxResult = self.sandbox.execute(code)
        
        if result.success:
            output = result.stdout if result.stdout else "Code executed successfully (no output)"
            logger.info(f"OUT: {output}")
            return True, output
        else:
            error_msg = f"Exception: {result.exception}\nOutput before error: {result.stdout}"
            logger.error(f"ERR: {error_msg}")
            return False, error_msg
    
    def run(self) -> bool:
        """Run the agent until task completion or max steps."""
        max_steps = 15
        
        for i in range(max_steps):
            step = f"step_{i + 1}"
            prompt = self._build_prompt()
            decision = self._call_llm(prompt, NextStep, step=step, messages=self.messages)
            
            if decision is None:
                continue
            
            self.messages.append(
                {
                    "role": "assistant",
                    "content": f"{decision.current_state}\nPlan: {decision.plan_remaining_steps_brief}",
                }
            )
            
            # Handle task completion
            if isinstance(decision.function, ReportTaskCompletion):
                logger.info(f"CodingAgent {decision.function.code}. Summary:")
                for s in decision.function.completed_steps_laconic:
                    logger.info(f"- {s}")
                return decision.function.code == "completed"
            
            # Handle code execution
            if isinstance(decision.function, ExecuteCode):
                code = _strip_code_blocks(decision.function.python_code)
                arguments = f'{{"python_code": {repr(code)}}}'
                _record_function_call(
                    self.messages,
                    "execute_code",
                    arguments,
                    step,
                )
                success, result = self._execute_code(code)
                _record_function_result(self.messages, result, step)
                self.messages.append({"role": "user", "content": f"Result:\n{result}"})
                continue
        
        logger.warning("CodingAgent reached max steps without completion")
        return False


def run_agent(model: str, api: ERC3, task: TaskInfo, reasoning: ReasoningEffort, meta: RunMeta):
    """Run the coding agent for a task."""
    agent = CodingAgent(
        model=model,
        task=task,
        reasoning=reasoning,
        meta=meta,
        api=api,
    )
    return agent.run()

