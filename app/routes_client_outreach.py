"""Draft queue (personalised first e-mails), warm leads across channels, and cost per result per campaign.

Roles (app/routes_auth.py): callers draft and edit; approving and pressing "Send approved" is for owners and workspace
admins (ADMIN_WRITES, checked again here); the unit costs are owner-only. Logins limited to some workspaces may use the
drafts and warm-leads routes, which only ever show or touch that login's own leads (app/workspace_guard.py); the cost
page is not open to them (campaigns are the platform account's).
"""
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from . import audit, campaign_costs, client_drafts, lead_access, site_profile, warm_leads, workspaces

MAX_IDS = 200


class GenerateBody(BaseModel):
    lead_ids: List[str] = Field(default_factory=list, max_length=MAX_IDS)
    need: str = Field(default="", max_length=40)
    replace: bool = False
    campaign_id: str = Field(default="", max_length=40)
    profile: Optional[dict] = None          # the profile on screen (a caller cannot save it); else the saved one


class EditBody(BaseModel):
    subject: str = Field(default="", max_length=400)
    body: str = Field(default="", max_length=8000)


class IdsBody(BaseModel):
    ids: List[str] = Field(default_factory=list, max_length=MAX_IDS)
    action: str = Field(default="", max_length=20)


class CostBody(BaseModel):
    currency: Optional[str] = Field(default=None, max_length=3)
    units: dict = Field(default_factory=dict)
    fixed: dict = Field(default_factory=dict)


def make_router(store, email_sender, base_url: str, ai_transport=None) -> APIRouter:
    router = APIRouter()

    def user_of(request: Request):
        return getattr(request.state, "user", None)

    def actor(request: Request) -> dict:
        return audit.actor_of(user_of(request))

    def my_leads(request: Request) -> list:
        return lead_access.visible_leads(store, user_of(request), workspaces.filter_rows(store.read("leads")))

    def manager(request: Request) -> None:
        user = user_of(request)
        if user is not None and user.get("role") not in ("owner", "admin"):
            raise HTTPException(403, "Only an owner or a workspace admin can approve or send.")

    @router.get("/api/client-drafts")
    def listing(request: Request, status: str = ""):
        ids = {l["id"] for l in my_leads(request)}
        return client_drafts.listing(store, ids, status[:20])

    @router.post("/api/client-drafts/generate")
    def generate(body: GenerateBody, request: Request):
        profile = site_profile.clean_profile(body.profile) if body.profile else site_profile.get_profile(store, workspaces.for_new_lead() or "main")
        out = client_drafts.generate(store, my_leads(request), body.lead_ids, actor(request)["name"], body.need, profile,
                                     body.replace, ai_transport, body.campaign_id)
        audit.record(store, user_of(request), "client_drafts.generate", f"{out['created']} drafts", f"{len(out['skipped'])} skipped")
        return out

    @router.put("/api/client-drafts/{draft_id}")
    def edit(draft_id: str, body: EditBody, request: Request):
        ids = {l["id"] for l in my_leads(request)}
        try:
            row = client_drafts.edit(store, draft_id[:20], ids, body.subject, body.body, actor(request)["name"])
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        if row is None:
            raise HTTPException(404, "Draft not found")
        return row

    @router.post("/api/client-drafts/review")
    def review(body: IdsBody, request: Request):
        manager(request)
        ids = {l["id"] for l in my_leads(request)}
        try:
            out = client_drafts.review(store, body.ids, ids, body.action, actor(request)["name"])
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        audit.record(store, user_of(request), f"client_drafts.{body.action}", f"{out['changed']} drafts", "")
        return out

    @router.post("/api/client-drafts/send")
    def send(body: IdsBody, request: Request):
        manager(request)
        from datetime import datetime, timezone
        from .growth_core import public_base_url
        user, who = user_of(request), actor(request)
        try:
            out = client_drafts.send_approved(store, body.ids, my_leads(request), datetime.now(timezone.utc), public_base_url(store, base_url),
                                              email_sender, who["name"], who["email"], may_send=lambda lead: lead_access.refusal(store, user, lead))
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from None
        audit.record(store, user, "client_drafts.send", f"{out['sent']} sent, {out['practice']} practice",
                     f"held {out['held']}, failed {out['failed']}, waiting {out['waiting']}; mode {out['mode']}")
        return out

    @router.get("/api/warm-leads")
    def warm(request: Request, days: int = 30, channel: str = ""):
        leads = my_leads(request)
        lead_ids = {l["id"] for l in leads}
        acts = [a for a in store.read("activities") if a.get("lead_id") in lead_ids]
        return warm_leads.build(leads, acts, days=days, channel=channel[:20])

    @router.get("/api/campaign-costs")
    def costs(request: Request):
        return campaign_costs.report(store, my_leads(request), store.read("campaigns"))

    @router.put("/api/campaign-costs")
    def save_costs(body: CostBody, request: Request):
        try:
            cfg = campaign_costs.save_config(store, body.model_dump(exclude_none=True), {c["id"] for c in store.read("campaigns")})
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        audit.record(store, user_of(request), "campaign_costs.save", "unit costs", ", ".join(f"{k} {v}" for k, v in cfg["units"].items()))
        return campaign_costs.report(store, my_leads(request), store.read("campaigns"))

    return router
