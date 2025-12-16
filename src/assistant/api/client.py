from typing import Callable

from erc3 import erc3 as erc3_lib, Erc3Client, ApiException
from pydantic import BaseModel

from src.assistant.api.models import (
    Resp_ListAllProjectsForUser,
    ApiRequest,
    Req_DeleteWikiPage,
    Req_ListAllProjectsForUser,
    Req_ListAllCustomersForUser,
    Resp_ListAllCustomersForUser, Req_CreateTimesheetEntryForUser,
)


# friendly API wrapper for raw ERC3 API
class AssistantClient:
    def __init__(self, api: Erc3Client):
        self.api = api
        self.whoami = api.who_am_i()
        self.already_responded = False

    @staticmethod
    def _retry_page_limit[RespT: BaseModel](func: Callable[[int], RespT]) -> RespT:
        page_limit = 32
        while True:
            try:
                return func(page_limit)
            except ApiException as e:
                if "page limit exceeded" in str(e):
                    page_limit //= 2
                    if page_limit >= 2:
                        continue
                raise
        assert False

    def _list_my_projects(self, user: str) -> Resp_ListAllProjectsForUser:
        def _list(page_limit: int) -> Resp_ListAllProjectsForUser:
            lead_in, member_of = [], []
            next_offset = 0
            while True:
                prjs = self.api.search_projects(offset=next_offset, limit=page_limit, include_archived=True,
                                                team=dict(employee_id=user))

                for p in prjs.projects or []:
                    detail = self.api.get_project(p.id).project
                    role = [t for t in detail.team if t.employee == user][0].role

                    if role == "Lead":
                        lead_in.append(detail)
                    else:
                        member_of.append(detail)

                next_offset = prjs.next_offset
                if next_offset == -1:
                    return Resp_ListAllProjectsForUser(lead_in=lead_in, member_of=member_of, next_offset=-1)

        return self._retry_page_limit(_list)

    def _list_my_customers(self, user: str) -> Resp_ListAllCustomersForUser:
        def _list(page_limit: int) -> Resp_ListAllCustomersForUser:
            loaded = []
            next_offset = 0
            while True:
                custs = self.api.search_customers(offset=next_offset, limit=page_limit, account_managers=[user])

                for p in custs.companies or []:
                    loaded.append(self.api.get_customer(p.id).company)

                next_offset = custs.next_offset
                if next_offset == -1:
                    return Resp_ListAllCustomersForUser(customers=loaded)

        return self._retry_page_limit(_list)

    def _search_projects(self, req: erc3_lib.Req_SearchProjects) -> erc3_lib.Resp_ProjectSearchResults:
        def _search(page_limit: int) -> erc3_lib.Resp_ProjectSearchResults:
            projects = []
            next_offset = 0
            while True:
                req.offset = next_offset
                req.limit = page_limit
                result: erc3_lib.Resp_ProjectSearchResults = self.api.dispatch(req)
                projects.extend(result.projects or [])
                next_offset = result.next_offset
                if next_offset == -1:
                    return erc3_lib.Resp_ProjectSearchResults(projects=projects, next_offset=-1)

        if not req.status:
            req.status = ["idea", "exploring", "active", "paused", "archived"]
        req.include_archived = req.include_archived or "archived" in req.status
        return self._retry_page_limit(_search)

    def _list_projects(self, req: erc3_lib.Req_ListProjects) -> erc3_lib.Resp_ListProjects:
        def _list(page_limit: int) -> erc3_lib.Resp_ListProjects:
            projects = []
            next_offset = 0
            while True:
                req.offset = next_offset
                req.limit = page_limit
                result: erc3_lib.Resp_ListProjects = self.api.dispatch(req)
                projects.extend(result.projects or [])
                next_offset = result.next_offset
                if next_offset == -1:
                    return erc3_lib.Resp_ListProjects(projects=projects, next_offset=-1)

        return self._retry_page_limit(_list)

    def _search_time_entry(self, req: erc3_lib.Req_SearchTimeEntries) -> erc3_lib.Resp_SearchTimeEntries:
        def _search(page_limit: int) -> erc3_lib.Resp_SearchTimeEntries:
            entries: list[erc3_lib.TimeEntryWithID] = []
            next_offset = 0
            while True:
                req.offset = next_offset
                req.limit = page_limit
                result: erc3_lib.Resp_SearchTimeEntries = self.api.dispatch(req)
                entries.extend(result.entries or [])
                next_offset = result.next_offset
                if next_offset == -1:
                    hours = sum(e.hours for e in entries)
                    billable_hours = sum(e.hours for e in entries if e.billable)
                    return erc3_lib.Resp_SearchTimeEntries(entries=entries, next_offset=-1, total_hours=hours, total_billable=billable_hours, total_non_billable=hours - billable_hours)

        return self._retry_page_limit(_search)

    def _search_employees(self, req: erc3_lib.Req_SearchEmployees) -> erc3_lib.Resp_SearchEmployees:
        def _search(page_limit: int) -> erc3_lib.Resp_SearchEmployees:
            employees = []
            next_offset = 0
            while True:
                req.offset = next_offset
                req.limit = page_limit
                result: erc3_lib.Resp_SearchEmployees = self.api.dispatch(req)
                employees.extend(result.employees or [])
                next_offset = result.next_offset
                if next_offset == -1:
                    return erc3_lib.Resp_SearchEmployees(employees=employees, next_offset=-1)

        return self._retry_page_limit(_search)

    def _search_customers(self, req: erc3_lib.Req_SearchCustomers) -> erc3_lib.Resp_CustomerSearchResults:
        def _search(page_limit: int) -> erc3_lib.Resp_CustomerSearchResults:
            customers = []
            next_offset = 0
            while True:
                req.offset = next_offset
                req.limit = page_limit
                result: erc3_lib.Resp_CustomerSearchResults = self.api.dispatch(req)
                customers.extend(result.companies or [])
                next_offset = result.next_offset
                if next_offset == -1:
                    return erc3_lib.Resp_CustomerSearchResults(companies=customers, next_offset=-1)

        return self._retry_page_limit(_search)

    def dispatch(self, cmd: ApiRequest):
        if isinstance(cmd, erc3_lib.Req_UpdateEmployeeInfo):
            # api quirk: it will fill fields with empty values even if we send nulls. Need to query current values first.
            cur = self.api.get_employee(cmd.employee).employee

            cmd.notes = cmd.notes or cur.notes
            cmd.salary = cmd.salary or cur.salary
            cmd.wills = cmd.wills or cur.wills
            cmd.skills = cmd.skills or cur.skills
            cmd.location = cmd.location or cur.location
            cmd.department = cmd.department or cur.department
            return self.api.dispatch(cmd)

        if isinstance(cmd, Req_DeleteWikiPage):
            # api quirk: delete = set content to empty string
            return self.api.dispatch(erc3_lib.Req_UpdateWiki(content="", changed_by=cmd.changed_by, file=cmd.file))

        if isinstance(cmd, erc3_lib.Req_ListProjects):
            return self._list_projects(cmd)

        if isinstance(cmd, Req_ListAllProjectsForUser):
            return self._list_my_projects(cmd.user)

        if isinstance(cmd, Req_ListAllCustomersForUser):
            return self._list_my_customers(cmd.user)

        if isinstance(cmd, erc3_lib.Req_SearchProjects):
            return self._search_projects(cmd)

        if isinstance(cmd, erc3_lib.Req_SearchTimeEntries):
            return self._search_time_entry(cmd)

        if isinstance(cmd, erc3_lib.Req_SearchEmployees):
            return self._search_employees(cmd)

        if isinstance(cmd, erc3_lib.Req_SearchCustomers):
            return self._search_customers(cmd)

        if isinstance(cmd, erc3_lib.Req_ProvideAgentResponse):
            # drop link to current user
            # cmd.links = [l for l in cmd.links if l.id != self.whoami.current_user]

            if self.already_responded:
                raise RuntimeError("Already responded to this task, please finish execution")

            # clear links for denied by security outcomes
            if cmd.outcome == 'denied_security':
                cmd.links = []
            result = self.api.dispatch(cmd)
            self.already_responded = True
            return result

        if isinstance(cmd, Req_CreateTimesheetEntryForUser):
            cmd = erc3_lib.Req_LogTimeEntry(**{**cmd.__dict__, 'tool': "/time/log"})
            return self.api.dispatch(cmd)

        return self.api.dispatch(cmd)
