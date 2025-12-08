import json
import logging
from typing import Annotated
from xml.etree.ElementTree import indent

from annotated_types import MinLen, MaxLen
from erc3 import erc3 as erc_lib, Erc3Client, TaskInfo, ApiException
from pydantic import BaseModel, Field

from src.assistant.api.client import AssistantClient
from src.assistant.api.models import ApiRequest
from src.assistant.doc_mapper.cache import load_cached_doc_map, save_cached_doc_map
from src.assistant.doc_mapper.doc_map import extract_contents, ExtractedDocSection, DocSection, EXTRACTION_PROMPT
from src.llm import LLMClient

logger = logging.getLogger(__name__)


class RelevantRule(BaseModel):
    why_relevant_summary: str
    source_file_path: str
    source_header_name: str
    rule: str


class DistillResponse(BaseModel):
    task_substeps: Annotated[list[str], MinLen(2), MaxLen(5)] = Field(...,
                                                                      description='short steps on task execution. Highlight them before searching actual rules.')
    rules: Annotated[list[RelevantRule], MinLen(1), MaxLen(6)]


class NextStepResponse(BaseModel):
    current_state: str
    # previous_actions_progres_brief: str
    plan_remaining_steps_brief: Annotated[list[str], MinLen(1), MaxLen(5)] = Field(...,
                                                                                   description="explain your thoughts on how to accomplish the task - what steps are left to execute. Do not include steps which are already done.")
    # now let's continue the cascade and check with LLM if the task is done
    task_completed: bool
    first_step_from_plan: ApiRequest


class MappedDocAgent:
    executor_prompt = """
    """

    def __init__(self, mapper_llm: LLMClient, executor_llm: LLMClient):
        self.mapper_llm = mapper_llm
        self.executor_llm = executor_llm

    def _map_docs(self, raw_erc_api: Erc3Client, task: TaskInfo) -> dict[str, DocSection]:
        wiki_list = raw_erc_api.list_wiki()
        doc_sha1 = wiki_list.sha1
        docs = {path: raw_erc_api.load_wiki(path).content for path in wiki_list.paths}
        
        llm_config = self.mapper_llm.config()
        cached_data = load_cached_doc_map(llm_config, doc_sha1)
        if cached_data is not None:
            return cached_data
        
        docs_map = extract_contents(task, docs, self.mapper_llm)
        save_cached_doc_map(llm_config, doc_sha1, docs_map)
        return docs_map

    def run(self, raw_erc_api: Erc3Client, task: TaskInfo):
        erc_api = AssistantClient(raw_erc_api)
        docs_map = self._map_docs(raw_erc_api, task)

        for path, doc in docs_map.items():
            logger.info(f"{'-'*20}\n{path}\n")
            logger.info(doc)

        task_prompt = f"""
Task: {task.task_text}
User WhoAmI: {erc_api.whoami.model_dump_json(indent=2)}
        """

        messages = [
            {"role": "system", "content": self.executor_prompt.format(rules=rules_txt)},
            {"role": "user", "content": task_prompt},
        ]

        for step in range(20):
            logger.info(f'Step {step}...')
            action = self.executor_llm.query(task, messages, NextStepResponse)
            action_req = action.first_step_from_plan

            action_txt = action_req.model_dump_json(indent=2)
            logger.info(action.model_dump_json(indent=2))
            logger.info(f"> {action.plan_remaining_steps_brief[0]}:\n{action_txt}")

            # Let's add tool request to conversation history as if OpenAI asked for it.
            # a shorter way would be to just append `job.model_dump_json()` entirely
            func_call_id = f"{task.task_id}_{step}"
            messages.append(
                {
                    "id": f"fc_{func_call_id}",
                    "call_id": func_call_id,
                    "type": "function_call",
                    "name": action_req.__class__.__name__,
                    "arguments": action_txt,
                }
            )

            # now execute the tool by dispatching command to our handler
            try:
                result = erc_api.dispatch(action_req)
                txt = result.model_dump_json(exclude_none=True, exclude_unset=True)
                logger.info(f"OUT: {txt}")
                txt = "DONE: " + txt
            except ApiException as e:
                txt = e.detail
                # print to console as ascii red
                logger.warning(f"ERR: {e.api_error.error}")

                txt = "ERROR: " + txt
                # if SGR wants to finish, then quit loop
            if isinstance(action_req, erc_lib.Req_ProvideAgentResponse):
                logger.info(f"agent {action_req.outcome}\nSummary:\n{action_req.message}")

                for link in action_req.links:
                    print(f"  - link {link.kind}: {link.id}")
                break

            # and now we add results back to the convesation history, so that agent
            # we'll be able to act on the results in the next reasoning step.
            messages.append(
                {
                    "type": "function_call_output",
                    "call_id": func_call_id,
                    "output": txt,
                }
            )

    def config(self) -> str:
        return f"MappedDocAgent(mapper_llm={self.mapper_llm.config()}, executor_llm={self.executor_llm.config()})"
