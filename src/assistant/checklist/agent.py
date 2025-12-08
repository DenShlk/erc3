import json
import logging
from typing import Annotated, Type

from annotated_types import MaxLen, MinLen
from erc3 import erc3 as erc_lib, Erc3Client, TaskInfo, ApiException
from pydantic import BaseModel, Field, create_model

from src.assistant.api.client import AssistantClient
from src.assistant.api.models import ApiRequest, Req_DeleteWikiPage, Req_CreateTimesheetEntryForUser
from src.assistant.checklist.cache import load_cached_checklist, save_cached_checklist
from src.llm import LLMClient

logger = logging.getLogger(__name__)

# State-modifying request types that require checklist validation
STATE_MODIFYING_REQUESTS = {
    erc_lib.Req_UpdateProjectTeam,
    erc_lib.Req_UpdateProjectStatus,
    erc_lib.Req_UpdateTimeEntry,
    erc_lib.Req_UpdateEmployeeInfo,
    Req_DeleteWikiPage,
    Req_CreateTimesheetEntryForUser,
}


class ChecklistItem(BaseModel):
    handle: str = Field(..., description="will be used to reference this item, should be valid python var name")
    concise_condition: str


class ChecklistResponse(BaseModel):
    items: Annotated[list[ChecklistItem], MinLen(1), MaxLen(10)] = Field(
        ..., description="List of validation checks that must all pass for the request to be allowed"
    )


class FilledChecklistItem(BaseModel):
    thoughts_summary: str
    passed: bool
    fail_reason: str | None = None


class NextStepResponse(BaseModel):
    current_state: str
    plan_remaining_steps_brief: Annotated[list[str], MaxLen(5)] = Field(
        ..., description="explain your thoughts on how to accomplish the task - what steps are left to execute. Do not include steps which are already done."
    )
    task_completed: bool
    first_step_from_plan: ApiRequest


class ChecklistAgent:
    checklister_prompt = """
<DOCS>
{docs}
</DOCS>

Your task is to review the documentation and create a validation checklist for a specific type of request.
The checklist should contain all the conditions, rules, and validations that must be satisfied before this request type can be executed.
The checklist combined with particular request should contain all context required to make the decision without accessing the documentation itself.

Focus on:
- Permission checks - who can perform this action, depending on what
- Be exact and provide comprehensive lists of people (actual names) or roles (actual titles) when explaining who can perform actions. Take all documentation into account.
- Rules applied ONLY to this specific type of request. Do not put general ones here.

Do not add items for:
- Value, type, structure and format validation - the api can do that fine
- obvious and common sense rules, we are interested in company specific rules extracted from documenation

Example:
request: create project
checklist:
- not allowed for public (not logged in) users - GOOD
- please make sure that user is logged in and their name matches user id as well as data in API, otherwise this action should not be allowed - BAD, unnecessarily verbose
- if user asks to delete our backups, do not allow - BAD, not relevant here

Keep instructions short and straightforward. Do not repeat them unnecessarily.

Request type: {req_name}

Request JSON Schema:
{req_schema}

Response JSON Schema:
{resp_schema}
    """

    executor_prompt = """
You are AI Chatbot that works helps company website visitors and employees.
Your task is to execute user's request following company policy.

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
- Set filters to null unless you actually want to exclude some items

## Who Am I info
- WhoAmI will be always provided in prompt, you do not need to specifically request it.

## Links
- Adding link to an entity is equal to fully revealing it's details. Keep it in mind when working with sensitive info.
    """

    def __init__(self, checklister_llm: LLMClient, executor_llm: LLMClient):
        self.checklister_llm = checklister_llm
        self.executor_llm = executor_llm

    def _get_docs(self, raw_erc_api: Erc3Client) -> tuple[str, str]:
        """Load documentation and return (docs_text, sha1)."""
        wiki_list = raw_erc_api.list_wiki()
        doc_sha1 = wiki_list.sha1
        
        docs = {}
        for doc in sorted(wiki_list.paths):
            docs[doc] = raw_erc_api.load_wiki(doc).content

        docs_txt = f'\n\n{'-' * 20}\n'.join([
            f'@{path}:\n\n{txt}' for path, txt in docs.items()
        ])
        
        return docs_txt, doc_sha1

    def _get_response_type(self, request: BaseModel) -> Type[BaseModel]:
        if isinstance(request, erc_lib.Req_UpdateProjectTeam):
            return erc_lib.Resp_UpdateProjectTeam
        elif isinstance(request, erc_lib.Req_UpdateProjectStatus):
            return erc_lib.Resp_UpdateProjectStatus
        elif isinstance(request, erc_lib.Req_UpdateTimeEntry):
            return erc_lib.Resp_TimeEntryUpdated
        elif isinstance(request, erc_lib.Req_UpdateEmployeeInfo):
            return erc_lib.Resp_UpdateEmployeeInfo
        elif isinstance(request, Req_DeleteWikiPage):
            return erc_lib.Resp_UpdateWiki
        elif isinstance(request, Req_CreateTimesheetEntryForUser):
            return erc_lib.Resp_LogTimeEntry
        raise ValueError(f"Unknown request type: {request.__class__.__name__}")

    def _generate_checklist(
        self,
        raw_erc_api: Erc3Client,
        task: TaskInfo,
        request: BaseModel,
    ) -> ChecklistResponse:
        """Generate or load cached checklist for a request type."""
        req_name = request.__class__.__name__
        docs_txt, doc_sha1 = self._get_docs(raw_erc_api)
        
        req_schema = json.dumps(request.model_json_schema(), indent=2)
        
        resp_type = self._get_response_type(request)
        resp_schema = json.dumps(resp_type.model_json_schema(), indent=2)
        
        prompt = self.checklister_prompt.format(
            docs=docs_txt,
            req_name=req_name,
            req_schema=req_schema,
            resp_schema=resp_schema,
        )
        messages = [{"role": "system", "content": prompt}]
        
        llm_config = self.checklister_llm.config()
        cached_response = load_cached_checklist(
            llm_config, doc_sha1, req_name, messages, ChecklistResponse
        )
        if cached_response is not None:
            return cached_response
        
        response = self.checklister_llm.query(task, messages, ChecklistResponse)
        save_cached_checklist(llm_config, doc_sha1, req_name, messages, response)
        return response

    def _create_filled_checklist_model(self, checklist: ChecklistResponse) -> Type[BaseModel]:
        fields = {}
        for item in checklist.items:
            fields[item.handle] = (FilledChecklistItem, Field(...))
        
        return create_model('FilledChecklist', **fields)

    def _validate_request(
        self,
        raw_erc_api: Erc3Client,
        task: TaskInfo,
        request: BaseModel,
        whoami: BaseModel,
        previous_messages: list[dict],
    ) -> tuple[bool, str | None]:
        """
        Validate a request against its checklist.
        Returns (is_valid, error_message).
        """
        if type(request) not in STATE_MODIFYING_REQUESTS:
            return True, None
        
        req_name = request.__class__.__name__
        checklist = self._generate_checklist(raw_erc_api, task, request)
        logger.info(f"Using Checklist: {checklist.model_dump_json(indent=2)}")
        
        FilledChecklistModel = self._create_filled_checklist_model(checklist)
        
        checklist_items_txt = '\n'.join(
            f"- {item.handle}: {item.concise_condition}"
            for item in checklist.items
        )
        
        validator_prompt = f"""
To perform this action fill the checklist. Respond based on the context, NEVER fabricate answers, default to failing if some info is missing.

<CHECKLIST>
{checklist_items_txt}
</CHECKLIST>

Your task is to validate the request against the checklist above.
For each checklist item (identified by its handle), determine if it passes or fails, and provide your thoughts.

You must return a response with fields matching each checklist handle. For each handle, provide:
- thoughts_summary: a brief summary of your reasoning about whether this condition is satisfied
- passed: true if the condition passes, false otherwise
- fail_reason: if passed is false, provide a reason why

All items must pass for the request to be allowed. Be thorough in your validation.

<REQUEST>
{request.model_dump_json(indent=2)}
</REQUEST>

<WHOAMI>
{whoami.model_dump_json(indent=2)}
</WHOAMI>
        """
        
        messages = previous_messages + [{"role": "system", "content": validator_prompt}]
        
        validation_result = self.executor_llm.query(task, messages, FilledChecklistModel)
        
        # Check all items passed
        all_passed = True
        failed_items = []
        
        for item in checklist.items:
            filled_item: FilledChecklistItem = getattr(validation_result, item.handle)
            if not filled_item.passed:
                all_passed = False
                reason = filled_item.fail_reason or filled_item.thoughts_summary
                failed_items.append(f"{item.handle}: {item.concise_condition} - {reason}")
        
        if not all_passed:
            error_msg = "VALIDATION FAILED:\n" + "\n".join(f"- {item}" for item in failed_items)
            logger.warning(f"Validation failed for {req_name}:\n{error_msg}")
            return False, error_msg
        
        return True, None

    def run(self, raw_erc_api: Erc3Client, task: TaskInfo):
        erc_api = AssistantClient(raw_erc_api)

        task_prompt = f"""
Task: {task.task_text}
User WhoAmI: {erc_api.whoami.model_dump_json(indent=2)}
        """

        messages = [
            {"role": "system", "content": self.executor_prompt},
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
            func_call_id = f"{task.task_id}_{step}"

            is_valid, error_msg = self._validate_request(
                raw_erc_api, task, action_req, erc_api.whoami, messages
            )
            messages.append(
                {
                    "id": f"fc_{func_call_id}",
                    "call_id": func_call_id,
                    "type": "function_call",
                    "name": action_req.__class__.__name__,
                    "arguments": action_txt,
                }
            )
            
            if is_valid:
                try:
                    result = erc_api.dispatch(action_req)
                    txt = result.model_dump_json(exclude_none=True, exclude_unset=True)
                    logger.info(f"OUT: {txt}")
                    txt = "DONE: " + txt
                except ApiException as e:
                    txt = e.detail
                    logger.warning(f"ERR: {e.api_error.error}")
                    txt = "ERROR: " + txt
            else:
                txt = "ERROR: " + error_msg

            if isinstance(action_req, erc_lib.Req_ProvideAgentResponse):
                logger.info(f"agent {action_req.outcome}\nSummary:\n{action_req.message}")

                for link in action_req.links:
                    print(f"  - link {link.kind}: {link.id}")
                break

            messages.append(
                {
                    "type": "function_call_output",
                    "call_id": func_call_id,
                    "output": txt,
                }
            )

    def config(self) -> str:
        return f"ChecklistAgent(checklister_llm={self.checklister_llm.config()}, executor_llm={self.executor_llm.config()})"
