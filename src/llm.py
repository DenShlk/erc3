import json
import time

from erc3 import ERC3, TaskInfo
from openai import OpenAI
from openai.types.shared_params import Reasoning
from pydantic import BaseModel


class LLMClient:
    client: OpenAI
    api: ERC3
    task: TaskInfo
    model: str
    max_tokens: int

    def __init__(self, api: ERC3, model:str, reasoning: Reasoning, max_tokens: int) -> None:
        self.api = api
        self.model = model
        self.max_tokens = max_tokens
        self.reasoning = reasoning
        self.llm_client = OpenAI()

    def query[RespT: BaseModel](self, task: TaskInfo, messages: list[dict], response_format: type[RespT]) -> RespT:
        started = time.time()
        cache_key = f"{task.spec_id}_{response_format.__name__}"
        if 'Distill' in response_format.__name__:
            cache_key = response_format.__name__
        resp = self.llm_client.responses.parse(
            input=messages,
            model=self.model,
            reasoning=self.reasoning,
            text_format=response_format,
            max_output_tokens=self.max_tokens,
            prompt_cache_key=cache_key # add name to separate stages
        )

        self.api.log_llm(
            task_id=task.task_id,
            model=self.model,
            duration_sec=time.time() - started,
            prompt=json.dumps(messages),
            completion=resp.output_text,
            prompt_tokens=resp.usage.input_tokens,
            completion_tokens=resp.usage.output_tokens,
            cached_prompt_tokens=resp.usage.input_tokens_details.cached_tokens,
        )

        return resp.output_parsed
    
    def config(self) -> str:
        return f"{self.model}-{self.reasoning['effort']}"
