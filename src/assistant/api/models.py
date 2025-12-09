from typing import Literal, Union, Optional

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


# NOTE: nesting models appends fields from children to the end. It is CRITICAL here to have tool as the first field for all Req_ models
class Req_CreateTimesheetEntryForUser(BaseModel):
    tool: Literal["/time/create"] = "/time/create"
    logged_by: erc3_lib.EmployeeID
    employee: erc3_lib.EmployeeID
    customer: Optional[erc3_lib.CompanyID] = None
    project: Optional[erc3_lib.ProjectID] = None
    date: str
    hours: float
    work_category: str
    notes: str
    billable: bool
    status: erc3_lib.TimeEntryStatus


ApiRequest = Union[
    # as is
    # erc3_lib.Req_WhoAmI, - in prompt anyway
    # erc3_lib.Req_ListEmployees, - disabled, use search
    erc3_lib.Req_GetEmployee,
    # erc3_lib.Req_LoadWiki,
    # erc3_lib.Req_ListWiki,
    # erc3_lib.Req_SearchWiki,
    erc3_lib.Req_GetCustomer,
    # erc3_lib.Req_ListCustomers,
        # erc3_lib.Req_UpdateWiki, do we have tasks to rewrite (not delete) wiki pages?
    erc3_lib.Req_GetProject,
    erc3_lib.Req_UpdateProjectTeam,
    erc3_lib.Req_UpdateProjectStatus,
    erc3_lib.Req_UpdateTimeEntry,
    erc3_lib.Req_GetTimeEntry,

    # fixed paging
    # erc3_lib.Req_ListProjects, # disabled, why do we need to list all projects?
    erc3_lib.Req_SearchProjects, # update status
    erc3_lib.Req_ProvideAgentResponse,
    erc3_lib.Req_UpdateEmployeeInfo,
    erc3_lib.Req_SearchTimeEntries,
    erc3_lib.Req_SearchEmployees,
    erc3_lib.Req_SearchCustomers,

        # renamed
    Req_GetTimesheetReportByProject,
    Req_GetTimesheetReportByEmployee,

        # custom
    Req_DeleteWikiPage,
    Req_ListAllCustomersForUser,
    Req_ListAllProjectsForUser,
    Req_CreateTimesheetEntryForUser,
]
