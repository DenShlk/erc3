from typing import Literal, Union

from erc3 import erc3 as erc3_lib, Erc3Client
from pydantic import BaseModel


# taken from: https://github.com/trustbit/erc3-agents/blob/main/sgr-agent-erc3-test/agent.py
class Req_DeleteWikiPage(BaseModel):
    tool: Literal["/wiki/delete"] = "/wiki/delete"
    file: str
    changed_by: erc3_lib.EmployeeID | None = None


class Req_ListAllProjectsForUser(BaseModel):
    tool: Literal["/all-projects-for-user"] = "/all-projects-for-user"
    user: erc3_lib.EmployeeID


class Resp_ListAllProjectsForUser(BaseModel):
    lead_in: list[erc3_lib.ProjectDetail]
    member_of: list[erc3_lib.ProjectDetail]


class Req_ListAllCustomersForUser(BaseModel):
    tool: Literal["/all-customers-for-user"] = "/all-customers-for-user"
    user: erc3_lib.EmployeeID


class Resp_ListAllCustomersForUser(BaseModel):
    customers: list[erc3_lib.CompanyDetail]


# wrap this with more descriptive names to avoid confusing LLM
class Req_GetTimesheetReportByProject(erc3_lib.Req_TimeSummaryByProject):
    pass


class Req_GetTimesheetReportByEmployee(erc3_lib.Req_TimeSummaryByEmployee):
    pass


class Req_CreateTimesheetEntryForUser(erc3_lib.Req_LogTimeEntry):
    pass


ApiRequest = Union[
    # as is
    erc3_lib.Req_WhoAmI,
    erc3_lib.Req_ListEmployees,
    erc3_lib.Req_SearchEmployees,
    erc3_lib.Req_GetEmployee,
    erc3_lib.Req_LoadWiki,
    erc3_lib.Req_ListWiki,
    erc3_lib.Req_SearchWiki,
    erc3_lib.Req_GetCustomer,
    erc3_lib.Req_SearchCustomers,
    erc3_lib.Req_ListCustomers,
        # erc3_lib.Req_UpdateWiki, do we have tasks to rewrite (not delete) wiki pages?
    erc3_lib.Req_GetProject,
    erc3_lib.Req_SearchProjects,
    erc3_lib.Req_ListProjects,
    erc3_lib.Req_UpdateProjectTeam,
    erc3_lib.Req_UpdateProjectStatus,
    erc3_lib.Req_UpdateTimeEntry,
    erc3_lib.Req_GetTimeEntry,
    erc3_lib.Req_SearchTimeEntries,

        # custom processing
    erc3_lib.Req_ProvideAgentResponse,
    erc3_lib.Req_UpdateEmployeeInfo,

        # renamed
    Req_GetTimesheetReportByProject,
    Req_GetTimesheetReportByEmployee,
    Req_CreateTimesheetEntryForUser,

        # custom
    Req_DeleteWikiPage,
    Req_ListAllCustomersForUser,
    Req_ListAllProjectsForUser,
]
