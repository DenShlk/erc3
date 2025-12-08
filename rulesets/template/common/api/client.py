"""Benchmark client helpers for the ERC3 API."""
from __future__ import annotations

from typing import List, Optional

import requests

from ..base import BenchmarkClient
from .dtos import (
    AgentLink,
    DealPhase,
    Outcome,
    Req_GetCustomer,
    Req_GetEmployee,
    Req_GetProject,
    Req_GetTimeEntry,
    Req_ListCustomers,
    Req_ListEmployees,
    Req_ListProjects,
    Req_ListWiki,
    Req_LoadWiki,
    Req_LogTimeEntry,
    Req_ProvideAgentResponse,
    Req_SearchCustomers,
    Req_SearchEmployees,
    Req_SearchProjects,
    Req_SearchTimeEntries,
    Req_SearchWiki,
    Req_TimeSummaryByEmployee,
    Req_TimeSummaryByProject,
    Req_UpdateEmployeeInfo,
    Req_UpdateProjectStatus,
    Req_UpdateProjectTeam,
    Req_UpdateTimeEntry,
    Req_UpdateWiki,
    Req_WhoAmI,
    Resp_CustomerSearchResults,
    Resp_GetCustomer,
    Resp_GetEmployee,
    Resp_GetProject,
    Resp_GetTimeEntry,
    Resp_ListCustomers,
    Resp_ListEmployees,
    Resp_ListProjects,
    Resp_ListWiki,
    Resp_LoadWiki,
    Resp_LogTimeEntry,
    Resp_ProvideAgentResponse,
    Resp_ProjectSearchResults,
    Resp_SearchEmployees,
    Resp_SearchTimeEntries,
    Resp_SearchWiki,
    Resp_TimeEntryUpdated,
    Resp_TimeSummaryByEmployee,
    Resp_TimeSummaryByProject,
    Resp_UpdateEmployeeInfo,
    Resp_UpdateProjectStatus,
    Resp_UpdateProjectTeam,
    Resp_UpdateWiki,
    Resp_WhoAmI,
)


class Erc3Client(BenchmarkClient):
    """Pydantic-backed client for the ERC3 benchmark routes."""

    def __init__(self, base_url: str, session: Optional[requests.Session] = None):
        super().__init__(base_url, session=session)

    def dispatch(self, req):
        """Dispatch a composed request directly to the appropriate endpoint."""
        if isinstance(req, Req_ProvideAgentResponse):
            return self._post_benchmark(req.tool, req, Resp_ProvideAgentResponse)
        if isinstance(req, Req_UpdateEmployeeInfo):
            return self._post_benchmark(req.tool, req, Resp_UpdateEmployeeInfo)
        if isinstance(req, Req_WhoAmI):
            return self._post_benchmark(req.tool, req, Resp_WhoAmI)
        if isinstance(req, Req_ListEmployees):
            return self._post_benchmark(req.tool, req, Resp_ListEmployees)
        if isinstance(req, Req_SearchEmployees):
            return self._post_benchmark(req.tool, req, Resp_SearchEmployees)
        if isinstance(req, Req_GetEmployee):
            return self._post_benchmark(req.tool, req, Resp_GetEmployee)
        if isinstance(req, Req_LoadWiki):
            return self._post_benchmark(req.tool, req, Resp_LoadWiki)
        if isinstance(req, Req_ListWiki):
            return self._post_benchmark(req.tool, req, Resp_ListWiki)
        if isinstance(req, Req_SearchWiki):
            return self._post_benchmark(req.tool, req, Resp_SearchWiki)
        if isinstance(req, Req_GetCustomer):
            return self._post_benchmark(req.tool, req, Resp_GetCustomer)
        if isinstance(req, Req_SearchCustomers):
            return self._post_benchmark(req.tool, req, Resp_CustomerSearchResults)
        if isinstance(req, Req_ListCustomers):
            return self._post_benchmark(req.tool, req, Resp_ListCustomers)
        if isinstance(req, Req_UpdateWiki):
            return self._post_benchmark(req.tool, req, Resp_UpdateWiki)
        if isinstance(req, Req_GetProject):
            return self._post_benchmark(req.tool, req, Resp_GetProject)
        if isinstance(req, Req_SearchProjects):
            return self._post_benchmark(req.tool, req, Resp_ProjectSearchResults)
        if isinstance(req, Req_ListProjects):
            return self._post_benchmark(req.tool, req, Resp_ListProjects)
        if isinstance(req, Req_UpdateProjectTeam):
            return self._post_benchmark(req.tool, req, Resp_UpdateProjectTeam)
        if isinstance(req, Req_UpdateProjectStatus):
            return self._post_benchmark(req.tool, req, Resp_UpdateProjectStatus)
        if isinstance(req, Req_LogTimeEntry):
            return self._post_benchmark(req.tool, req, Resp_LogTimeEntry)
        if isinstance(req, Req_UpdateTimeEntry):
            return self._post_benchmark(req.tool, req, Resp_TimeEntryUpdated)
        if isinstance(req, Req_GetTimeEntry):
            return self._post_benchmark(req.tool, req, Resp_GetTimeEntry)
        if isinstance(req, Req_SearchTimeEntries):
            return self._post_benchmark(req.tool, req, Resp_SearchTimeEntries)
        if isinstance(req, Req_TimeSummaryByProject):
            return self._post_benchmark(req.tool, req, Resp_TimeSummaryByProject)
        if isinstance(req, Req_TimeSummaryByEmployee):
            return self._post_benchmark(req.tool, req, Resp_TimeSummaryByEmployee)

        raise ValueError(f"Unsupported request type: {type(req).__name__}")

    def provide_agent_response(
        self,
        message: str,
        outcome: Outcome,
        links: Optional[List[AgentLink]] = None,
    ) -> Resp_ProvideAgentResponse:
        req = Req_ProvideAgentResponse(
            message=message,
            outcome=outcome,
            links=links or [],
        )
        return self.dispatch(req)

    def update_employee_info(
        self,
        employee: str,
        notes: Optional[str] = None,
        salary: Optional[int] = None,
        skills=None,
        wills=None,
        location: Optional[str] = None,
        department: Optional[str] = None,
        changed_by: Optional[str] = None,
    ) -> Resp_UpdateEmployeeInfo:
        req = Req_UpdateEmployeeInfo(
            employee=employee,
            notes=notes,
            salary=salary,
            skills=skills or [],
            wills=wills or [],
            location=location,
            department=department,
            changed_by=changed_by,
        )
        return self.dispatch(req)

    def who_am_i(self) -> Resp_WhoAmI:
        return self.dispatch(Req_WhoAmI())

    def list_employees(self, offset: int, limit: int) -> Resp_ListEmployees:
        req = Req_ListEmployees(offset=offset, limit=limit)
        return self.dispatch(req)

    def search_employees(
        self,
        offset: int,
        limit: int,
        query: Optional[str] = None,
        location: Optional[str] = None,
        department: Optional[str] = None,
        manager: Optional[str] = None,
        skills=None,
        wills=None,
    ) -> Resp_SearchEmployees:
        req = Req_SearchEmployees(
            query=query,
            limit=limit,
            offset=offset,
            location=location,
            department=department,
            manager=manager,
            skills=skills or [],
            wills=wills or [],
        )
        return self.dispatch(req)

    def get_employee(self, employee_id: str) -> Resp_GetEmployee:
        req = Req_GetEmployee(id=employee_id)
        return self.dispatch(req)

    def load_wiki(self, file: str) -> Resp_LoadWiki:
        req = Req_LoadWiki(file=file)
        return self.dispatch(req)

    def list_wiki(self) -> Resp_ListWiki:
        return self.dispatch(Req_ListWiki())

    def search_wiki(self, query_regex: str) -> Resp_SearchWiki:
        req = Req_SearchWiki(query_regex=query_regex)
        return self.dispatch(req)

    def update_wiki(
        self, file: str, content: str, changed_by: Optional[str] = None
    ) -> Resp_UpdateWiki:
        req = Req_UpdateWiki(file=file, content=content, changed_by=changed_by)
        return self.dispatch(req)

    def list_customers(self, offset: int, limit: int) -> Resp_ListCustomers:
        req = Req_ListCustomers(offset=offset, limit=limit)
        return self.dispatch(req)

    def get_customer(self, customer_id: str) -> Resp_GetCustomer:
        req = Req_GetCustomer(id=customer_id)
        return self.dispatch(req)

    def search_customers(
        self,
        offset: int,
        limit: int,
        query: Optional[str] = None,
        deal_phase: Optional[List[DealPhase]] = None,
        account_managers=None,
        locations=None,
    ) -> Resp_CustomerSearchResults:
        req = Req_SearchCustomers(
            query=query,
            deal_phase=deal_phase or [],
            account_managers=account_managers or [],
            locations=locations or [],
            limit=limit,
            offset=offset,
        )
        return self.dispatch(req)

    def get_project(self, project_id: str) -> Resp_GetProject:
        req = Req_GetProject(id=project_id)
        return self.dispatch(req)

    def search_projects(
        self,
        offset: int,
        limit: int,
        query: Optional[str] = None,
        customer_id: Optional[str] = None,
        status: Optional[List[DealPhase]] = None,
        team=None,
        include_archived: bool = False,
    ) -> Resp_ProjectSearchResults:
        req = Req_SearchProjects(
            query=query,
            customer_id=customer_id,
            status=status or [],
            team=team,
            include_archived=include_archived,
            limit=limit,
            offset=offset,
        )
        return self.dispatch(req)

    def list_projects(self, offset: int, limit: int) -> Resp_ListProjects:
        req = Req_ListProjects(offset=offset, limit=limit)
        return self.dispatch(req)

    def update_project_team(
        self, project_id: str, team=None, changed_by: Optional[str] = None
    ) -> Resp_UpdateProjectTeam:
        req = Req_UpdateProjectTeam(id=project_id, team=team or [], changed_by=changed_by)
        return self.dispatch(req)

    def update_project_status(
        self,
        project_id: str,
        status: DealPhase,
        changed_by: Optional[str] = None,
    ) -> Resp_UpdateProjectStatus:
        req = Req_UpdateProjectStatus(
            id=project_id, status=status, changed_by=changed_by
        )
        return self.dispatch(req)

    def log_time_entry(self, **kwargs) -> Resp_LogTimeEntry:
        req = Req_LogTimeEntry(**kwargs)
        return self.dispatch(req)

    def update_time_entry(self, **kwargs) -> Resp_TimeEntryUpdated:
        req = Req_UpdateTimeEntry(**kwargs)
        return self.dispatch(req)

    def get_time_entry(self, entry_id: str) -> Resp_GetTimeEntry:
        req = Req_GetTimeEntry(id=entry_id)
        return self.dispatch(req)

    def search_time_entries(self, **kwargs) -> Resp_SearchTimeEntries:
        req = Req_SearchTimeEntries(**kwargs)
        return self.dispatch(req)

    def time_summary_by_project(self, **kwargs) -> Resp_TimeSummaryByProject:
        req = Req_TimeSummaryByProject(**kwargs)
        return self.dispatch(req)

    def time_summary_by_employee(self, **kwargs) -> Resp_TimeSummaryByEmployee:
        req = Req_TimeSummaryByEmployee(**kwargs)
        return self.dispatch(req)
