"""MCP server implementation for ERC3 API."""
from typing import Any, Optional

from fastmcp import FastMCP

from erc3 import erc3 as erc3_lib

from src.assistant.api.client import AssistantClient
from src.assistant.api.models import (
    Req_DeleteWikiPage,
    Req_ListAllProjectsForUser,
    Req_ListAllCustomersForUser,
    Req_GetTimesheetReportByProject,
    Req_GetTimesheetReportByEmployee,
    Req_CreateTimesheetEntryForUser,
    Resp_ListAllCustomersForUser,
    Resp_ListAllProjectsForUser,
)


def create_mcp_server(client: AssistantClient) -> FastMCP:
    """Create and configure FastMCP server with all tools."""
    mcp = FastMCP("erc3-api")
    
    # Employee operations
    @mcp.tool()
    async def get_employee(id: str) -> erc3_lib.Resp_GetEmployee:
        """Get employee details by ID."""
        request = erc3_lib.Req_GetEmployee(id=id)
        return client.dispatch(request)
    
    @mcp.tool()
    async def search_employees(
        limit: int = 5,
        offset: int = 0,
        query: Optional[str] = None,
        location: Optional[str] = None,
        department: Optional[str] = None,
        manager: Optional[str] = None,
        skills: Optional[list[erc3_lib.SkillFilter]] = None,
        wills: Optional[list[erc3_lib.SkillFilter]] = None,
    ) -> erc3_lib.Resp_SearchEmployees:
        """Search employees with filters."""
        request = erc3_lib.Req_SearchEmployees(
            query=query,
            limit=limit,
            offset=offset,
            location=location,
            department=department,
            manager=manager,
            skills=skills or [],
            wills=wills or [],
        )
        return client.dispatch(request)
    
    @mcp.tool()
    async def update_employee_info(
        employee: str,
        notes: Optional[str] = None,
        salary: Optional[int] = None,
        skills: Optional[list[erc3_lib.SkillLevel]] = None,
        wills: Optional[list[erc3_lib.SkillLevel]] = None,
        location: Optional[str] = None,
        department: Optional[str] = None,
        changed_by: Optional[str] = None,
    ) -> erc3_lib.Resp_UpdateEmployeeInfo:
        """Update employee information."""
        request = erc3_lib.Req_UpdateEmployeeInfo(
            employee=employee,
            notes=notes,
            salary=salary,
            skills=skills or [],
            wills=wills or [],
            location=location,
            department=department,
            changed_by=changed_by,
        )
        return client.dispatch(request)
    
    # Customer operations
    @mcp.tool()
    async def get_customer(id: str) -> erc3_lib.Resp_GetCustomer:
        """Get customer details by ID."""
        request = erc3_lib.Req_GetCustomer(id=id)
        return client.dispatch(request)
    
    @mcp.tool()
    async def search_customers(
        limit: int = 5,
        offset: int = 0,
        query: Optional[str] = None,
        deal_phase: Optional[list[erc3_lib.DealPhase]] = None,
        account_managers: Optional[list[str]] = None,
        locations: Optional[list[str]] = None,
    ) -> erc3_lib.Resp_CustomerSearchResults:
        """Search customers with filters."""
        request = erc3_lib.Req_SearchCustomers(
            query=query,
            deal_phase=deal_phase or [],
            account_managers=account_managers or [],
            locations=locations or [],
            limit=limit,
            offset=offset,
        )
        return client.dispatch(request)
    
    # Project operations
    @mcp.tool()
    async def get_project(id: str) -> erc3_lib.Resp_GetProject:
        """Get project details by ID."""
        request = erc3_lib.Req_GetProject(id=id)
        return client.dispatch(request)
    
    @mcp.tool()
    async def search_projects(
        limit: int = 5,
        offset: int = 0,
        query: Optional[str] = None,
        customer_id: Optional[str] = None,
        status: Optional[list[erc3_lib.DealPhase]] = None,
        team: Optional[erc3_lib.ProjectTeamFilter] = None,
        include_archived: bool = False,
    ) -> erc3_lib.Resp_ProjectSearchResults:
        """Search projects with filters."""
        request = erc3_lib.Req_SearchProjects(
            query=query,
            customer_id=customer_id,
            status=status or [],
            team=team,
            include_archived=include_archived,
            limit=limit,
            offset=offset,
        )
        return client.dispatch(request)
    
    @mcp.tool()
    async def update_project_team(
        id: str,
        team: Optional[list[erc3_lib.Workload]] = None,
        changed_by: Optional[str] = None,
    ) -> erc3_lib.Resp_UpdateProjectTeam:
        """Update project team members."""
        request = erc3_lib.Req_UpdateProjectTeam(
            id=id,
            team=team,
            changed_by=changed_by,
        )
        return client.dispatch(request)
    
    @mcp.tool()
    async def update_project_status(
        id: str,
        status: erc3_lib.DealPhase,
        changed_by: Optional[str] = None,
    ) -> erc3_lib.Resp_UpdateProjectStatus:
        """Update project status."""
        request = erc3_lib.Req_UpdateProjectStatus(
            id=id,
            status=status,
            changed_by=changed_by,
        )
        return client.dispatch(request)
    
    # Time entry operations
    @mcp.tool()
    async def get_time_entry(id: str) -> erc3_lib.Resp_GetTimeEntry:
        """Get time entry details by ID."""
        request = erc3_lib.Req_GetTimeEntry(id=id)
        return client.dispatch(request)
    
    @mcp.tool()
    async def update_time_entry(
        id: str,
        date: str,
        hours: float,
        work_category: str,
        notes: str,
        billable: bool,
        status: erc3_lib.TimeEntryStatus,
        changed_by: str,
    ) -> erc3_lib.Resp_TimeEntryUpdated:
        """Update time entry."""
        request = erc3_lib.Req_UpdateTimeEntry(
            id=id,
            date=date,
            hours=hours,
            work_category=work_category,
            notes=notes,
            billable=billable,
            status=status,
            changed_by=changed_by,
        )
        return client.dispatch(request)
    
    @mcp.tool()
    async def search_time_entries(
        limit: int,
        offset: int,
        employee: Optional[str] = None,
        customer: Optional[str] = None,
        project: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        work_category: Optional[str] = None,
        billable: erc3_lib.BillableFilter = "",
        status: erc3_lib.TimeEntryStatus = "",
    ) -> erc3_lib.Resp_SearchTimeEntries:
        """Search time entries with filters."""
        request = erc3_lib.Req_SearchTimeEntries(
            employee=employee,
            customer=customer,
            project=project,
            date_from=date_from,
            date_to=date_to,
            work_category=work_category,
            billable=billable,
            status=status,
            limit=limit,
            offset=offset,
        )
        return client.dispatch(request)
    
    # Timesheet reports
    @mcp.tool()
    async def get_timesheet_report_by_project(
        date_from: str,
        date_to: str,
        customers: Optional[list[str]] = None,
        projects: Optional[list[str]] = None,
        employees: Optional[list[str]] = None,
        billable: erc3_lib.BillableFilter = "",
    ) -> erc3_lib.Resp_TimeSummaryByProject:
        """Get timesheet summary report by project."""
        request = Req_GetTimesheetReportByProject(
            date_from=date_from,
            date_to=date_to,
            customers=customers or [],
            projects=projects or [],
            employees=employees or [],
            billable=billable,
        )
        return client.dispatch(request)
    
    @mcp.tool()
    async def get_timesheet_report_by_employee(
        date_from: str,
        date_to: str,
        customers: Optional[list[str]] = None,
        projects: Optional[list[str]] = None,
        employees: Optional[list[str]] = None,
        billable: erc3_lib.BillableFilter = "",
    ) -> erc3_lib.Resp_TimeSummaryByEmployee:
        """Get timesheet summary report by employee."""
        request = Req_GetTimesheetReportByEmployee(
            date_from=date_from,
            date_to=date_to,
            customers=customers or [],
            projects=projects or [],
            employees=employees or [],
            billable=billable,
        )
        return client.dispatch(request)
    
    # Custom operations
    @mcp.tool()
    async def delete_wiki_page(
        file: str,
        changed_by: Optional[str] = None,
    ) -> erc3_lib.Resp_UpdateWiki:
        """Delete a wiki page."""
        request = Req_DeleteWikiPage(file=file, changed_by=changed_by)
        return client.dispatch(request)
    
    @mcp.tool()
    async def list_all_projects_for_user(user: str) -> Resp_ListAllProjectsForUser:
        """List all projects for a user (as lead or member)."""
        request = Req_ListAllProjectsForUser(user=user)
        return client.dispatch(request)
    
    @mcp.tool()
    async def list_all_customers_for_user(user: str) -> Resp_ListAllCustomersForUser:
        """List all customers for a user (as account manager)."""
        request = Req_ListAllCustomersForUser(user=user)
        return client.dispatch(request)
    
    @mcp.tool()
    async def create_timesheet_entry_for_user(
        logged_by: str,
        employee: str,
        date: str,
        hours: float,
        work_category: str,
        notes: str,
        billable: bool,
        status: erc3_lib.TimeEntryStatus,
        customer: Optional[str] = None,
        project: Optional[str] = None,
    ) -> erc3_lib.Resp_LogTimeEntry:
        """Create a new timesheet entry for a user."""
        request = Req_CreateTimesheetEntryForUser(
            logged_by=logged_by,
            employee=employee,
            customer=customer,
            project=project,
            date=date,
            hours=hours,
            work_category=work_category,
            notes=notes,
            billable=billable,
            status=status,
        )
        return client.dispatch(request)
    
    # Agent operations
    @mcp.tool()
    async def provide_agent_response(
        message: str,
        outcome: erc3_lib.Outcome,
        links: Optional[list[erc3_lib.AgentLink]] = None,
    ) -> erc3_lib.Resp_ProvideAgentResponse:
        """
        Provide agent response with outcome and links.

        Approximate JSON schema for this request:
        {
            "message": "string",
            "outcome": "string",  # One of erc3_lib.Outcome values, e.g. "ok_answer", "denied_security", etc.
            "links": [
                {
                    "kind": "string",
                    "id": "string",
                },
                ...
            ]
        }
        Note: do not try to put json string into links, it should be an actual array.
        """
        request = erc3_lib.Req_ProvideAgentResponse(
            message=message,
            outcome=outcome,
            links=links or [],
        )
        return client.dispatch(request)
    
    return mcp
