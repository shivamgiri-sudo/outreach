"""Meeting/customer dates on a lead, spend per workspace, and the read-only per-project daily funnel."""
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request

from . import audit, project_report as pr, workspaces

PATH = "/api/report/funnel-daily"


def make_router(store) -> APIRouter:
    router = APIRouter()

    def allowed(request: Request) -> Optional[set]:
        user = getattr(request.state, "user", None)
        return workspaces.allowed_of(user) if user is not None else None

    def manager(request: Request):
        user = getattr(request.state, "user", None)
        if user is not None and user.get("role", "owner") not in ("owner", "admin"):
            raise HTTPException(403, "Only an owner or admin can change spend.")

    def who(request: Request) -> str:
        return audit.actor_of(getattr(request.state, "user", None))["name"]

    @router.post("/api/leads/{lead_id}/milestones")
    def milestones(lead_id: str, body: dict, request: Request):
        try:
            return pr.set_dates(store, lead_id, body.get("meeting_booked_at"), body.get("customer_at"), who(request))
        except pr.ReportError as exc:
            raise HTTPException(400, str(exc)) from None
        except LookupError:
            raise HTTPException(404, "Lead not found") from None

    @router.get("/api/project-spend")
    def spend_list(request: Request, workspace: str = "", date_from: str = Query("", alias="from"), date_to: str = Query("", alias="to")):
        manager(request)
        return pr.list_spend(store, allowed(request), workspace, date_from[:10], date_to[:10])

    @router.post("/api/project-spend")
    def spend_add(body: dict, request: Request):
        manager(request)
        try:
            return pr.add_spend(store, body or {}, who(request), allowed(request))
        except pr.ReportError as exc:
            raise HTTPException(400, str(exc)) from None

    @router.delete("/api/project-spend/{spend_id}")
    def spend_delete(spend_id: str, request: Request):
        manager(request)
        if not pr.remove_spend(store, spend_id, allowed(request)):
            raise HTTPException(404, "Spend record not found")
        return {"ok": True}

    @router.get(PATH)
    def daily(request: Request, workspace: str = "main", tag: str = "", campaign: str = "",
              date_from: str = Query("", alias="from"), date_to: str = Query("", alias="to")):
        ok = allowed(request)
        if ok is not None and workspace not in ok:
            raise HTTPException(403, "That workspace is not yours.")
        try:
            return pr.funnel_daily(store, workspace, tag, date_from, date_to, campaign)
        except pr.ReportError as exc:
            raise HTTPException(400, str(exc)) from None

    return router
