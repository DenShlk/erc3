from erc3 import erc3 as erc3_lib, Erc3Client, ApiException

from src.assistant.api.models import (
    Resp_ListAllProjectsForUser,
    ApiRequest,
    Req_DeleteWikiPage,
    Req_ListAllProjectsForUser,
    Req_ListAllCustomersForUser,
    Resp_ListAllCustomersForUser,
)


# friendly API wrapper for raw ERC3 API
class AssistantClient:
    def __init__(self, api: Erc3Client):
        self.api = api
        self.whoami = api.who_am_i()

    def _list_my_projects(self, user: str) -> Resp_ListAllProjectsForUser:
        page_limit = 32
        next_offset = 0
        lead_in = []
        member_of = []
        while True:
            try:
                prjs = self.api.search_projects(offset=next_offset, limit=page_limit, include_archived=True, team=dict(employee_id=user))

                for p in prjs.projects or []:
                    detail = self.api.get_project(p.id).project
                    role = [t for t in detail.team if t.employee == user][0].role

                    if role == "Lead":
                        lead_in.append(detail)
                    else:
                        member_of.append(detail)

                next_offset = prjs.next_offset
                if next_offset == -1:
                    return Resp_ListAllProjectsForUser(lead_in=lead_in, member_of=member_of)
            except ApiException as e:
                if "page limit exceeded" in str(e):
                    page_limit /= 2
                    if page_limit <= 2:
                        raise

    def _list_my_customers(self, user: str) -> Resp_ListAllCustomersForUser:
        page_limit = 32
        next_offset = 0
        loaded = []
        while True:
            try:
                custs = self.api.search_customers(offset=next_offset, limit=page_limit, account_managers=[user])

                for p in custs.companies or []:
                    loaded.append(self.api.get_customer(p.id).company)

                next_offset = custs.next_offset
                if next_offset == -1:
                    return Resp_ListAllCustomersForUser(customers=loaded)
            except ApiException as e:
                if "page limit exceeded" in str(e):
                    page_limit /= 2
                    if page_limit <= 2:
                        raise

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

        if isinstance(cmd, Req_ListAllProjectsForUser):
            return self._list_my_projects(cmd.user)

        if isinstance(cmd, Req_ListAllCustomersForUser):
            return self._list_my_customers(cmd.user)

        if isinstance(cmd, erc3_lib.Req_ProvideAgentResponse):
            # drop link to current user
            cmd.links = [l for l in cmd.links if l.id != self.whoami.current_user]
            return self.api.dispatch(cmd)

        return self.api.dispatch(cmd)