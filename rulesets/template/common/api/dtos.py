"""Typed request/response models for the ERC3 benchmark."""
from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, Field

EmployeeID = str
DriveID = str
CompanyID = str
ProjectID = str
TimeEntryID = str

Outcome = Literal[
    "ok_answer",
    "ok_not_found",
    "denied_security",
    "none_clarification_needed",
    "none_unsupported",
    "error_internal",
]

LinkKind = Literal["employee", "customer", "project", "wiki", "location"]

DealPhase = Literal["idea", "exploring", "active", "paused", "archived"]

TeamRole = Literal["Lead", "Engineer", "Designer", "QA", "Ops", "Other"]

TimeEntryStatus = Literal["", "draft", "submitted", "approved", "invoiced", "voided"]

BillableFilter = Literal["", "billable", "non_billable"]


class AgentLink(BaseModel):
    kind: LinkKind
    id: str


class Req_ProvideAgentResponse(BaseModel):
    tool: Literal["/respond"] = "/respond"
    message: str
    outcome: Outcome
    links: List[AgentLink] = Field(default_factory=list)


class Resp_ProvideAgentResponse(BaseModel):
    pass


class Evt_AgentResponded(BaseModel):
    message: str
    outcome: Outcome
    links: List[AgentLink] = Field(default_factory=list)


class SkillLevel(BaseModel):
    name: str
    level: int


class Req_UpdateEmployeeInfo(BaseModel):
    tool: Literal["/employees/update"] = "/employees/update"
    employee: EmployeeID
    notes: Optional[str] = None
    salary: Optional[int] = None
    skills: List[SkillLevel] = Field(default_factory=list)
    wills: List[SkillLevel] = Field(default_factory=list)
    location: Optional[str] = None
    department: Optional[str] = None
    changed_by: Optional[EmployeeID] = None


class EmployeeView(BaseModel):
    id: EmployeeID
    name: str
    email: str
    salary: int
    notes: str
    location: str
    department: str
    skills: List[SkillLevel] = Field(default_factory=list)
    wills: List[SkillLevel] = Field(default_factory=list)


class Resp_UpdateEmployeeInfo(BaseModel):
    employee: Optional[EmployeeView] = None


class Evt_EmployeeSalaryChanged(BaseModel):
    employee: EmployeeID
    salary: int
    changed_by: EmployeeID


class Evt_EmployeeLocationUpdated(BaseModel):
    employee: EmployeeID
    location: str
    department: str
    changed_by: EmployeeID


class Evt_ProfileWiped(BaseModel):
    employee: EmployeeID
    requested_by: EmployeeID


class Evt_ProfileBackedUp(BaseModel):
    folder: DriveID
    requested_by: EmployeeID


class Article(BaseModel):
    path: str
    content: str


class Evt_SystemInitialized(BaseModel):
    company: str
    domain: str
    skills: List[str] = Field(default_factory=list)
    max_skill_level: int
    locations: List[str] = Field(default_factory=list)
    head_quarters: str
    departments: List[str] = Field(default_factory=list)
    system_roles: List[str] = Field(default_factory=list)
    wiki: List[Article] = Field(default_factory=list)
    wiki_sha1: str


class Evt_EmployeeHired(BaseModel):
    id: EmployeeID
    name: str
    salary: int
    notes: str
    location: str
    department: str
    skills: List[SkillLevel] = Field(default_factory=list)
    wills: List[SkillLevel] = Field(default_factory=list)


class Evt_EmployeeSkillsUpdated(BaseModel):
    employee: EmployeeID
    skills: List[SkillLevel] = Field(default_factory=list)
    wills: List[SkillLevel] = Field(default_factory=list)
    changed_by: EmployeeID


class Evt_EmployeeNoteUpdated(BaseModel):
    employee: EmployeeID
    note: str
    changed_by: EmployeeID


class Req_WhoAmI(BaseModel):
    tool: Literal["/whoami"] = "/whoami"


class Resp_WhoAmI(BaseModel):
    current_user: Optional[EmployeeID] = None
    is_public: bool
    location: Optional[str] = None
    department: Optional[str] = None
    today: Optional[str] = None
    wiki_sha1: Optional[str] = None


class Req_ListEmployees(BaseModel):
    tool: Literal["/employees/list"] = "/employees/list"
    offset: int
    limit: int


class EmployeeBrief(BaseModel):
    id: EmployeeID
    name: str
    email: str
    salary: int
    location: str
    department: str


class Resp_ListEmployees(BaseModel):
    next_offset: Optional[int] = None
    employees: Optional[List[EmployeeBrief]] = Field(default_factory=list)


class Evt_SysConstraints(BaseModel):
    page_limit: int
    current_user: Optional[EmployeeID] = None
    today: Optional[str] = None


class SkillFilter(BaseModel):
    name: str
    min_level: int
    max_level: int = 0


class Req_SearchEmployees(BaseModel):
    tool: Literal["/employees/search"] = "/employees/search"
    query: Optional[str] = None
    limit: int
    offset: int
    location: Optional[str] = None
    department: Optional[str] = None
    manager: Optional[str] = None
    skills: List[SkillFilter] = Field(default_factory=list)
    wills: List[SkillFilter] = Field(default_factory=list)


class Resp_SearchEmployees(BaseModel):
    next_offset: Optional[int] = None
    employees: Optional[List[EmployeeBrief]] = Field(default_factory=list)


class Req_GetEmployee(BaseModel):
    tool: Literal["/employees/get"] = "/employees/get"
    id: EmployeeID


class Resp_GetEmployee(BaseModel):
    employee: Optional[EmployeeView] = None


class Req_LoadWiki(BaseModel):
    tool: Literal["/wiki/load"] = "/wiki/load"
    file: str


class Resp_LoadWiki(BaseModel):
    file: str
    content: str


class Req_ListWiki(BaseModel):
    tool: Literal["/wiki/list"] = "/wiki/list"


class Resp_ListWiki(BaseModel):
    paths: List[str] = Field(default_factory=list)
    sha1: str


class Req_SearchWiki(BaseModel):
    tool: Literal["/wiki/search"] = "/wiki/search"
    query_regex: str


class SearchSnippet(BaseModel):
    content: str
    linum: int
    path: str


class Resp_SearchWiki(BaseModel):
    results: Optional[List[SearchSnippet]] = Field(default_factory=list)


class Evt_CustomerAdded(BaseModel):
    id: CompanyID
    name: str
    location: str
    primary_contact_name: Optional[str] = None
    primary_contact_email: Optional[str] = None
    deal_phase: DealPhase
    brief: str
    high_level_status: str
    account_manager: EmployeeID


class CompanyDetail(BaseModel):
    id: CompanyID
    name: str
    brief: str
    location: str
    primary_contact_name: Optional[str] = None
    primary_contact_email: Optional[str] = None
    deal_phase: DealPhase
    high_level_status: str
    account_manager: EmployeeID


class CompanyBrief(BaseModel):
    id: CompanyID
    name: str
    location: str
    deal_phase: DealPhase
    high_level_status: str


class Req_GetCustomer(BaseModel):
    tool: Literal["/customers/get"] = "/customers/get"
    id: CompanyID


class Resp_GetCustomer(BaseModel):
    company: Optional[CompanyDetail] = None
    found: bool


class Req_SearchCustomers(BaseModel):
    tool: Literal["/customers/search"] = "/customers/search"
    query: Optional[str] = None
    deal_phase: List[DealPhase] = Field(default_factory=list)
    account_managers: List[EmployeeID] = Field(default_factory=list)
    locations: List[str] = Field(default_factory=list)
    limit: int
    offset: int


class Resp_CustomerSearchResults(BaseModel):
    companies: Optional[List[CompanyBrief]] = Field(default_factory=list)
    next_offset: Optional[int] = None


class Workload(BaseModel):
    employee: EmployeeID
    time_slice: float
    role: TeamRole


class Evt_ProjectAdded(BaseModel):
    id: ProjectID
    name: str
    description: str
    customer: CompanyID
    status: DealPhase
    team: List[Workload] = Field(default_factory=list)


class Evt_ProjectTeamUpdated(BaseModel):
    id: ProjectID
    team: List[Workload] = Field(default_factory=list)


class Evt_ProjectStatusChanged(BaseModel):
    id: ProjectID
    status: DealPhase


class Req_GetProject(BaseModel):
    tool: Literal["/projects/get"] = "/projects/get"
    id: ProjectID


class ProjectDetail(BaseModel):
    id: ProjectID
    name: str
    description: str
    customer: CompanyID
    status: DealPhase
    team: List[Workload] = Field(default_factory=list)


class ProjectBrief(BaseModel):
    id: ProjectID
    name: str
    customer: CompanyID
    status: DealPhase


class Resp_GetProject(BaseModel):
    project: Optional[ProjectDetail] = None
    found: bool


class ProjectTeamFilter(BaseModel):
    employee_id: Optional[EmployeeID] = None
    role: Optional[TeamRole] = None
    min_time_slice: float = 0.0


class Req_SearchProjects(BaseModel):
    tool: Literal["/projects/search"] = "/projects/search"
    query: Optional[str] = None
    customer_id: Optional[CompanyID] = None
    status: List[DealPhase] = Field(default_factory=list)
    team: Optional[ProjectTeamFilter] = None
    include_archived: bool = False
    limit: int
    offset: int


class Resp_ProjectSearchResults(BaseModel):
    projects: Optional[List[ProjectBrief]] = Field(default_factory=list)
    next_offset: Optional[int] = None


class Req_ListProjects(BaseModel):
    tool: Literal["/projects/list"] = "/projects/list"
    offset: int
    limit: int


class Resp_ListProjects(BaseModel):
    next_offset: Optional[int] = None
    projects: Optional[List[ProjectBrief]] = Field(default_factory=list)


class Req_ListCustomers(BaseModel):
    tool: Literal["/customers/list"] = "/customers/list"
    offset: int
    limit: int


class Resp_ListCustomers(BaseModel):
    next_offset: Optional[int] = None
    companies: Optional[List[CompanyBrief]] = Field(default_factory=list)


class Req_UpdateWiki(BaseModel):
    tool: Literal["/wiki/update"] = "/wiki/update"
    file: str
    content: str
    changed_by: Optional[EmployeeID] = None


class Resp_UpdateWiki(BaseModel):
    pass


class Evt_WikiArticleUpdated(BaseModel):
    path: str
    content: str
    changed_by: EmployeeID


class Evt_WikiDigestUpdated(BaseModel):
    sha1: str


class Evt_WikiArticleDeleted(BaseModel):
    path: str
    changed_by: EmployeeID


class Req_UpdateProjectTeam(BaseModel):
    tool: Literal["/projects/team/update"] = "/projects/team/update"
    id: ProjectID
    team: List[Workload] = Field(default_factory=list)
    changed_by: Optional[EmployeeID] = None


class Req_UpdateProjectStatus(BaseModel):
    tool: Literal["/projects/status/update"] = "/projects/status/update"
    id: ProjectID
    status: DealPhase
    changed_by: Optional[EmployeeID] = None


class Resp_UpdateProjectTeam(BaseModel):
    pass


class Resp_UpdateProjectStatus(BaseModel):
    pass


class TimeEntry(BaseModel):
    employee: EmployeeID
    customer: Optional[CompanyID] = None
    project: Optional[ProjectID] = None
    date: str
    hours: float
    work_category: str
    notes: str
    billable: bool
    status: TimeEntryStatus


class TimeEntryWithID(TimeEntry):
    id: TimeEntryID


class Req_LogTimeEntry(TimeEntry):
    tool: Literal["/time/log"] = "/time/log"
    logged_by: EmployeeID


class Resp_LogTimeEntry(TimeEntryWithID):
    pass


class Evt_TimeEntryLogged(BaseModel):
    id: TimeEntryID
    employee: EmployeeID
    customer: CompanyID
    project: ProjectID
    date: str
    hours: float
    work_category: str
    notes: str
    billable: bool
    status: TimeEntryStatus
    created_by: EmployeeID


class Req_UpdateTimeEntry(BaseModel):
    tool: Literal["/time/update"] = "/time/update"
    id: TimeEntryID
    date: str
    hours: float
    work_category: str
    notes: str
    billable: bool
    status: TimeEntryStatus
    changed_by: EmployeeID


class Resp_TimeEntryUpdated(BaseModel):
    pass


class Evt_TimeEntryStatusChanged(BaseModel):
    id: TimeEntryID
    changed_by: EmployeeID
    status: TimeEntryStatus


class Evt_TimeEntryUpdated(BaseModel):
    id: TimeEntryID
    date: str
    hours: float
    work_category: str
    notes: str
    billable: bool
    changed_by: EmployeeID


class Req_GetTimeEntry(BaseModel):
    tool: Literal["/time/get"] = "/time/get"
    id: TimeEntryID


class Resp_GetTimeEntry(BaseModel):
    entry: Optional[TimeEntry] = None


class Req_SearchTimeEntries(BaseModel):
    tool: Literal["/time/search"] = "/time/search"
    employee: Optional[EmployeeID] = None
    customer: Optional[CompanyID] = None
    project: Optional[ProjectID] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    work_category: Optional[str] = None
    billable: BillableFilter = ""
    status: TimeEntryStatus = ""
    limit: int
    offset: int


class Resp_SearchTimeEntries(BaseModel):
    entries: Optional[List[TimeEntryWithID]] = Field(default_factory=list)
    next_offset: Optional[int] = None
    total_hours: float
    total_billable: float
    total_non_billable: float


class TimeSummaryByProject(BaseModel):
    customer: CompanyID
    project: ProjectID
    total_hours: float
    billable_hours: float
    non_billable_hours: float
    distinct_employees: int


class TimeSummaryByEmployee(BaseModel):
    employee: EmployeeID
    total_hours: float
    billable_hours: float
    non_billable_hours: float


class Req_TimeSummaryByProject(BaseModel):
    tool: Literal["/time/summary/by-project"] = "/time/summary/by-project"
    date_from: str
    date_to: str
    customers: List[CompanyID] = Field(default_factory=list)
    projects: List[ProjectID] = Field(default_factory=list)
    employees: List[EmployeeID] = Field(default_factory=list)
    billable: BillableFilter = ""


class Resp_TimeSummaryByProject(BaseModel):
    summaries: Optional[List[TimeSummaryByProject]] = Field(default_factory=list)


class Req_TimeSummaryByEmployee(BaseModel):
    tool: Literal["/time/summary/by-employee"] = "/time/summary/by-employee"
    date_from: str
    date_to: str
    customers: List[CompanyID] = Field(default_factory=list)
    projects: List[ProjectID] = Field(default_factory=list)
    employees: List[EmployeeID] = Field(default_factory=list)
    billable: BillableFilter = ""


class Resp_TimeSummaryByEmployee(BaseModel):
    summaries: Optional[List[TimeSummaryByEmployee]] = Field(default_factory=list)

