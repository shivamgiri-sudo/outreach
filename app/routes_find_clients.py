"""Find clients API: read your website, competitors, campaign ideas, plain-language search, decision makers, add to a list.

Roles (app/routes_auth.py): reading the website, searching and adding to a list follow lead import (callers too); saving
the business profile is for owners and workspace admins. Logins limited to some workspaces (app/workspace_guard.py)
may use these routes: every one works only on that login's own leads (app/workspaces.filter_rows + lead ownership),
never reads the shared prospect database for them, and cannot put leads into a campaign (campaigns are not theirs).
A harvest is started with the existing POST /api/harvest/jobs (its own roles and checks).
"""
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from . import (accounts, audit, client_campaigns, client_finder, client_intent, client_people, competitors, lead_access, lists,
               site_profile, workspace_guard, workspaces)

MAX_IDS = 500


class WebsiteBody(BaseModel):
    url: str = Field(min_length=3, max_length=300)


class ProfileBody(BaseModel):
    profile: dict = Field(default_factory=dict)


class TextBody(BaseModel):
    text: str = Field(default="", max_length=client_intent.MAX_TEXT)


class FiltersBody(BaseModel):
    filters: dict = Field(default_factory=dict)


class PeopleBody(BaseModel):
    lead_ids: List[str] = Field(default_factory=list, max_length=MAX_IDS)
    titles: List[str] = Field(default_factory=list, max_length=12)


class AddBody(BaseModel):
    lead_ids: List[str] = Field(default_factory=list, max_length=MAX_IDS)
    list_id: str = Field(default="", max_length=40)
    list_name: str = Field(default="", max_length=80)
    campaign_id: str = Field(default="", max_length=40)


def make_router(store, transports: Optional[dict] = None) -> APIRouter:
    router = APIRouter()
    ai_transport = (transports or {}).get("ai")
    fetch = (transports or {}).get("site_fetch")
    source_transports = {k: v for k, v in (transports or {}).items() if k in ("source_http", "fetch")}

    def user_of(request: Request):
        return getattr(request.state, "user", None)

    def who(request: Request) -> str:
        return audit.actor_of(user_of(request))["name"]

    def my_leads(request: Request) -> list:
        return lead_access.visible_leads(store, user_of(request), workspaces.filter_rows(store.read("leads")))

    def prospects_ok(request: Request) -> bool:
        return not workspace_guard.limited(user_of(request)) and not accounts.current_is_client()

    def manager(request: Request) -> None:
        user = user_of(request)
        if user is not None and user.get("role") not in ("owner", "admin"):
            raise HTTPException(403, "Only an owner or a workspace admin can change the business profile.")

    def ws() -> str:
        return workspaces.for_new_lead() or "main"

    def campaign_cards(request: Request, profile: dict) -> dict:
        return client_campaigns.cards(store, user_of(request), profile, my_leads(request), prospects_ok(request))

    @router.get("/api/find-clients/meta")
    def meta(request: Request):
        from . import ai
        from .sources import registry
        saved = store.read("integrations")
        search = [s for s in competitors.SEARCH_SOURCES if registry.get(s) and registry.connection(registry.get(s), saved)["connected"]]
        return {**client_intent.labels(), "ai_connected": bool(ai._llm_config(store)), "search_connected": search,
                "prospects_allowed": prospects_ok(request), "profile_saved": site_profile.get_profile(store, ws()) is not None,
                "campaigns_allowed": not workspace_guard.limited(user_of(request))}

    @router.post("/api/find-clients/website")
    def read_website(body: WebsiteBody, request: Request):
        try:
            out = site_profile.read_site(store, body.url, fetch=fetch, transport=ai_transport)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        audit.record(store, user_of(request), "find_clients.website", out["profile"].get("website", ""),
                     "manual form" if out["manual"] else f"{len(out['profile'].get('pages') or [])} pages read")
        return {**out, **({} if out["manual"] else campaign_cards(request, out["profile"]))}

    @router.get("/api/find-clients/profile")
    def read_profile(request: Request):
        saved = site_profile.get_profile(store, ws())
        return {"profile": saved, **(campaign_cards(request, saved) if saved else {"cards": []})}

    @router.put("/api/find-clients/profile")
    def save_profile(body: ProfileBody, request: Request):
        manager(request)
        saved = site_profile.save_profile(store, ws(), body.profile)
        audit.record(store, user_of(request), "find_clients.profile", saved.get("name") or saved.get("website") or ws(), "business profile saved")
        return {"profile": saved, **campaign_cards(request, saved)}

    @router.post("/api/find-clients/campaigns")
    def campaigns(body: ProfileBody, request: Request):
        profile = site_profile.clean_profile(body.profile) if body.profile else (site_profile.get_profile(store, ws()) or site_profile.blank_profile())
        return campaign_cards(request, profile)

    @router.post("/api/find-clients/competitors")
    def find_competitors(body: ProfileBody, request: Request):
        profile = site_profile.clean_profile(body.profile) if body.profile else (site_profile.get_profile(store, ws()) or site_profile.blank_profile())
        user = user_of(request)
        may_search = prospects_ok(request) and (user is None or user.get("role") in ("owner", "admin"))   # search APIs spend credits
        return competitors.find(store, profile, my_leads(request), prospects_ok(request), source_transports, allow_search=may_search)

    @router.post("/api/find-clients/interpret")
    def interpret(body: TextBody):
        return client_intent.interpret(store, body.text, ai_transport)

    @router.post("/api/find-clients/search")
    def search(body: FiltersBody, request: Request):
        f = client_intent.clean(body.filters)
        return client_finder.search(store, user_of(request), f, my_leads(request), prospects_ok(request))

    @router.post("/api/find-clients/people")
    def people(body: PeopleBody, request: Request):
        return client_people.decision_makers(store, user_of(request), my_leads(request), body.lead_ids, body.titles, prospects_ok(request))

    @router.post("/api/find-clients/add")
    def add(body: AddBody, request: Request):
        user = user_of(request)
        ids = lists.resolve(store, body.lead_ids, user=user)
        if not ids:
            raise HTTPException(400, "Pick leads first.")
        out = {"leads": len(ids)}
        if body.campaign_id:
            if workspace_guard.limited(user):
                raise HTTPException(403, "Campaigns belong to the platform account; add the leads to a list instead.")
            camp = next((c for c in store.read("campaigns") if c.get("id") == body.campaign_id), None)
            if camp is None:
                raise HTTPException(404, "Campaign not found")
            tagged, kept = set(ids), {"n": 0, "set": 0}

            def apply(rows):
                res = []
                for l in rows:
                    if l["id"] in tagged:
                        if l.get("campaign_id") and l["campaign_id"] != body.campaign_id:
                            kept["n"] += 1
                        elif not l.get("campaign_id"):
                            l = {**l, "campaign_id": body.campaign_id}
                            kept["set"] += 1
                    res.append(l)
                return res
            store.update("leads", apply)
            out["campaign"] = {"id": body.campaign_id, "name": camp.get("name"), "added": kept["set"], "kept_other_campaign": kept["n"]}
        if body.list_id:
            row = lists.get(store, body.list_id)
            if row is None or not workspaces.visible(row):
                raise HTTPException(404, "List not found")
            lists.set_members(store, body.list_id, ids, [], who(request))
            out["list"] = {"id": body.list_id, "name": row.get("name")}
        elif body.list_name.strip():
            mine = "" if user is None or lead_access.is_admin(user, ws()) else who(request)
            row = lists.create(store, body.list_name.strip(), ids, who(request), "find clients", assigned_to=mine)
            out["list"] = {"id": row["id"], "name": row["name"]}
        if "list" not in out and "campaign" not in out:
            raise HTTPException(400, "Pick a list or a campaign.")
        audit.record(store, user, "find_clients.add", (out.get("list") or out.get("campaign") or {}).get("name", ""), f"{len(ids)} leads")
        return out

    return router
