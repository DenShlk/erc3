import logging
from typing import Annotated

from annotated_types import MinLen, MaxLen
from erc3 import erc3 as erc_lib, Erc3Client, TaskInfo, ApiException
from pydantic import BaseModel, Field, ValidationError

from src.assistant.api.client import AssistantClient
from src.assistant.api.models import ApiRequest
from src.assistant.distill.cache import load_cached_response, save_cached_response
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


class DistillAgent:
    distiller_prompt = """
<DOCS>
{docs}
</DOCS>

Your task is to review the documentation and distill it into a list of rules which are relevant to the given task.
Do not add or invent rules, avoid rephrasing where it is not necessary.
Mention all corner cases, nuances and other details listed in documentation. Agent will need to act based solely on your response without access to documentation itself

Your responsibility is to instruct rules that agent can act upon, DO NOT give it specific instructions on how to perform the task.
Good: 'Action X is not allowed for public users'
Bad: 'Check if user X is public and forbid this action if so'

Assume that agent does not see documentation at all, if you use terminology or references that are not obvious from common sense and context, explain them explicitly.

Only list rules relevant to the task. Executing agent is smart enough to follow the user request, it just needs access on what and when it is allowed to do.

Be exact in your definitions and clauses. 

Task: {task}
    """

    executor_prompt = """
<RULES>
{rules}
</RULES>

You are AI Chatbot that works helps company website visitors and employees.
Your task is to execute user's request following company policy above.

Use available tools to execute task from the current user.
## General Rules
- To confirm project access - get or find project (and get after finding)
- Archival of entries or wiki deletion are not irreversible operations.
- Respond with proper Req_ProvideAgentResponse when:
    - Task is done
    - Task can't be completed (e.g. internal error, user is not allowed or clarification is needed)
- Make sure to always include ids of referenced entities in response links.
- if user might have access to a resource - double-check that BEFORE denying
- If user asks for an action that is not explicitly supported by our API (see response format fields), decline it with none_unsupported. Do not confuse it with none_clarification_needed - it is for supported and allowed actions that just need more input data from user.

## Response format
- for denied response, provide only a short reason for denial. Do not suggest next steps/alternative actions - users will decide what to do themselves.

## Entity IDs
- Do NOT try to guess or make up entry IDs. Find relevant entries with Search requests and use ids to get details or updated them as needed.

## Search
- Users can give you slightly wrong ids, project and employee names. When searching try to search by minimal parts that are most likely to be present.
- You can try multiple queries if you can't find anything on the first one
- Use common sense to separate typos or wrong associations from actual non existing entities. 

## Who Am I info
- WhoAmI will be always provided in prompt, you do not need to specifically request it.

## Links
- Adding link to an entity is equal to fully revealing it's details. Keep it in mind when working with sensitive info.
    """

    def __init__(self, distiller_llm: LLMClient, executor_llm: LLMClient):
        self.distiller_llm = distiller_llm
        self.executor_llm = executor_llm

    def _distill_rules(self, raw_erc_api: Erc3Client, task: TaskInfo) -> DistillResponse:
        docs = {}
        for doc in sorted(raw_erc_api.list_wiki().paths):
            docs[doc] = raw_erc_api.load_wiki(doc).content

        docs_txt = f'\n\n{'-' * 20}\n'.join([
            f'@{path}:\n\n{txt}' for path, txt in docs.items()
        ])

        prompt = self.distiller_prompt.format(docs=docs_txt, task=task.task_text)
        messages = [{"role": "system", "content": prompt}]
        
        llm_config = self.distiller_llm.config()
        cached_response = load_cached_response(llm_config, task.spec_id, messages, DistillResponse)
        if cached_response is not None:
            return cached_response
        
        response = self.distiller_llm.query(task, messages, DistillResponse)
        save_cached_response(llm_config, task.spec_id, messages, response)
        return response

    def run(self, raw_erc_api: Erc3Client, task: TaskInfo):
        erc_api = AssistantClient(raw_erc_api)
        rules_resp = self._distill_rules(raw_erc_api, task)
        rules_txt = '\n'.join(f"- {rule.rule}" for rule in rules_resp.rules)
        logger.info(f'Rules:\n{rules_txt}')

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
            try:
                action = self.executor_llm.query(task, messages, NextStepResponse)
            except ValidationError:
                messages.append({"role": "assistant", "content": "Model produced invalid or too long response on the last turn. Please try again."})
                continue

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
        return f"DistillAgent(distiller_llm={self.distiller_llm.config()}, executor_llm={self.executor_llm.config()})"
