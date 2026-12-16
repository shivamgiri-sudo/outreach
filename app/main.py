"""Outreach OS API."""
import hmac
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from . import brand as brand_mod
from . import integrations
from .lead_model import build_lead as _build_lead, contactless_match as _contactless_match, event as _event, merge_contact as _merge_contact, now_iso as _now
from .contact_rules import CONSENT_CHANNELS, add_consent
from .prompt_gen import build_prompt, build_prompt_body, with_guardrails
from .ai import ai_write_prompt
from .scoring import score_lead
from .stages import ALL_STAGES, EXIT_STAGES, STAGES, can_move
from .rep_workflow import stage_rule
from .activation import next_nudge
from .enrich import polite_fetch
from .routes_enrich import make_router as make_enrich_router
from fastapi import Request
from . import audit
from . import workspaces as workspaces_mod
from .routes_workspaces import make_router as make_workspaces_router
from fastapi.responses import JSONResponse

from . import auth
from . import workspace_guard
from .routes_auth import LOCAL_OWNER, make_router as make_auth_router, role_guard
from .routes_security import make_router as make_security_router
from .web_security import make_limiters, rate_limit_middleware, security_headers_middleware
from .autorun import start_background
from . import email_gate
from .routes_email_gate import make_router as make_email_gate_router
from .routes_deliverability import make_router as make_deliverability_router
from .routes_lead_sources import make_router as make_lead_sources_router
from .http_util import post_json
from . import routes_growth
from .growth_core import webhook_secret
from .routes_setup import make_router as make_setup_router
from .routes_guides import make_router as make_guides_router
from .routes_brand import make_router as make_brand_router
from .senders import make_email_sender, make_transactional_sender
from .routes_workflows import make_router as make_workflows_router
from .routes_flows import make_router as make_flows_router
from .workflows import fire
from .routes_insights import make_router as make_insights_router
from .routes_today import make_router as make_today_router
from .routes_providers import make_router as make_providers_router
from .routes_activities import make_router as make_activities_router
from .routes_linkedin import make_router as make_linkedin_router
from . import lead_access, linkedin_stages
from .routes_linkedin_accounts import make_router as make_linkedin_accounts_router
from .routes_lists import make_router as make_lists_router
from .routes_assignment import make_router as make_assignment_router
from .routes_assignment_rules import make_router as make_assignment_rules_router
from .routes_companies import make_router as make_companies_router
from .routes_prospects import make_router as make_prospects_router
from .routes_call_log import make_router as make_call_log_router
from .routes_leaderboard import make_router as make_leaderboard_router
from .routes_call_retry import make_router as make_call_retry_router
from .routes_analytics import make_router as make_analytics_router
from .routes_audit import make_router as make_audit_router
from .routes_contacts import make_router as make_contacts_router
from .routes_password import PUBLIC_PATHS as PASSWORD_PUBLIC_PATHS, make_router as make_password_router
from .routes_reports import PUBLIC_PREFIX as REPORT_FILE_PREFIX, make_router as make_reports_router
from .routes_tracking import PUBLIC_PREFIX as TRACK_PREFIX, make_router as make_tracking_router
from . import routes_mail_relay
from . import project_report, routes_project_report
from . import extension_api
from .routes_extension import make_router as make_extension_router
from .routes_compliance import make_router as make_compliance_router
from .privacy import lead_hashes, record_consent as ledger_consent
from .activities import close_call_tasks, on_became_interested
from .routes_whatsapp import make_router as make_whatsapp_router
from .routes_growth import make_router as make_growth_router
from .routes_jobs import make_router as make_jobs_router
from .routes_campaigns import make_router as make_campaigns_router
from .sources.routes import make_router as make_sources_router
from .campaigns import run_due_campaigns
from .routes_find_leads import make_router as make_find_leads_router
from .routes_hiring_engine import make_router as make_hiring_engine_router
from .routes_reply_inbox import make_router as make_reply_inbox_router
from .routes_rep import make_router as make_rep_router
from .routes_icp import make_router as make_icp_router
from .routes_mcp import make_router as make_mcp_router
from .routes_signals import make_router as make_signals_router
from .routes_linkedin_agent import make_router as make_linkedin_agent_router
from .routes_linkedin_cloud import make_router as make_linkedin_cloud_router
from .routes_linkedin_runner import PUBLIC_PATHS as RUNNER_PUBLIC_PATHS, make_router as make_linkedin_runner_router
from . import linkedin_runner
from .providers import get_json
from .senders import make_transactional_sender
from .routes_channels import make_router as make_channels_router
from .channels.http import request as channel_request
from .channels.poller import start_imap_poller
from .channels.webhooks import gate_allows
from . import capture_connectors, inbound_auth, source_names, source_stats
from .routes_inbound import make_router as make_inbound_router, run_sheet_syncs
from .routes_capture import make_router as make_capture_router
from .routes_import import make_router as make_import_router
from .routes_exports import make_router as make_exports_router
from .lead_import import quick_rows
from . import lead_fields as lead_fields_mod
from .routes_outreach import make_router
from .routes_sequences import make_router as make_sequences_router
from .routes_lead_fields import make_router as make_lead_fields_router
from .routes_lead_ops import make_router as make_lead_ops_router
from .routes_lead_ageing import make_router as make_lead_ageing_router
from .routes_send_audit import make_router as make_send_audit_router
from .lead_ops import with_list_extras
from . import sales_import as sales_import_mod
from .store import Store
from .suggest import suggest_next
from .unsubscribe import ensure_cutover

BASE_URL = os.environ.get("OUTREACH_BASE_URL", "http://localhost:8000")
PUBLIC_API_PATHS = ("/api/login", "/api/auth/status", "/api/login/code", "/api/login/setup/start", "/api/login/setup/confirm")
# Read-only without a login: the sign-in page shows the brand, and recipients' mail apps load the logo.
PUBLIC_GET_PATHS = ("/api/brand/public", "/api/brand/logo",
                    "/api/calltracker/connect/callback")   # DialHalo sends the browser back here; it only redirects to the app
def open_store(data_file):
    """JSON file by default; MySQL when OUTREACH_DATABASE_URL is set (the data file path is then only used for restore copies)."""
    url = os.environ.get("OUTREACH_DATABASE_URL", "").strip()
    if url:
        from .store_mysql import MySqlStore
        return MySqlStore(data_file, url)
    return Store(data_file)


DEFAULT_DATA_FILE = Path(os.environ.get("OUTREACH_DATA_FILE") or Path(__file__).resolve().parent.parent / "data" / "store.json")


class ImportBody(BaseModel):
    csv: str
    source: str = "manual"


class StageBody(BaseModel):
    stage: str
    reason: str = ""          # needed to go back a stage (or, for an owner, to skip steps with force)
    force: bool = False


class ConsentBody(BaseModel):
    text: str
    source: str = ""
    channel: str = ""
    move_to_interested: bool = False      # also move to Interested (when allowed) and give the caller a call task


class NoteBody(BaseModel):
    text: str
    kind: str = "note"


class EditBody(BaseModel):
    contact_name: Optional[str] = None
    company: Optional[str] = None
    title: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    website: Optional[str] = None
    country: Optional[str] = None
    linkedin_url: Optional[str] = None
    reason: str = ""


class IntegrationBody(BaseModel):
    mode: str
    values: dict = {}


class StoryBody(BaseModel):
    title: str
    industry: str = ""
    result: str = ""
    quote: str = ""
    permission: bool = False


class PromptBody(BaseModel):
    channel: str = "email"
    industry: str = "any"
    role: str = ""
    tone: str = "warm"
    language: str = "English"
    goal: str = ""
    story: str = ""
    dos: str = ""
    donts: str = ""
    use_ai: bool = False


LOCAL_HOSTS = ("127.0.0.1", "::1", "localhost", "testclient")
PROXY_HEADERS = ("x-forwarded-for", "forwarded", "x-real-ip")


def _caller(request) -> str:
    return request.client.host if request.client else ""


def _is_local(request) -> bool:
    """A request from this computer that did not come through a proxy or tunnel.

    The Host header must be a local name too: a reverse proxy on the same machine that forwards a public domain
    (even without X-Forwarded-For) is refused, so a missing password can never expose the API to the internet.
    """
    host = (request.headers.get("host") or "").rsplit(":", 1)[0].strip("[]").lower()
    return (_caller(request) in LOCAL_HOSTS and host in LOCAL_HOSTS + ("testserver",)
            and not any(h in request.headers for h in PROXY_HEADERS))


def _present(lead: dict) -> dict:
    scored = score_lead({**lead, "consent_yes": bool(lead.get("consent"))})
    activation = lead.get("activation")
    return {**lead, "source_id": lead.get("source_id") or source_names.source_id(lead.get("source")), "score": scored["score"], "band": scored["band"], "signals": scored["signals"],
            "suggestion": (suggest_next(lead["stage"], scored["band"], brand_mod.CURRENT["claim_url"] or None,
                                        brand_mod.CURRENT["product"], True) if brand_mod.CURRENT["generic"]
                           else suggest_next(lead["stage"], scored["band"])),
            "nudge": next_nudge(activation, datetime.now(timezone.utc)) if activation else None}


def create_app(data_file: Path = DEFAULT_DATA_FILE, fetcher=polite_fetch, admin_password: Optional[str] = None,
               email_transport=post_json, ai_transport=post_json, apollo_transport=post_json,
               channel_transport=None, smtp_factory=None, imap_factory=None, resolver=None,
               inbound_processor=None, delivery_processor=None, campaign_transports=None,
               capture_graph_transport=None, capture_sheet_fetcher=None, signal_fetch=None, admin_login: Optional[str] = None) -> FastAPI:
    password = admin_password if admin_password is not None else os.environ.get("OUTREACH_ADMIN_PASSWORD", "")
    # Server admin password sign-in (app/super_admin.py): off unless OUTREACH_ADMIN_LOGIN=1, then on the server only.
    # A password handed in by code (tests, the agent simulator) keeps working anywhere unless admin_login says otherwise.
    from . import super_admin
    admin_login = admin_login or ("any" if admin_password is not None else super_admin.admin_login_mode(os.environ.get("OUTREACH_ADMIN_LOGIN", "")))
    limiter = auth.LoginLimiter()
    docs = os.environ.get("OUTREACH_ENABLE_DOCS") == "1"
    def lead_scope_guard(request: Request) -> None:
        """A login limited to some workspaces gets 404 for any /…/{lead_id} route of a lead outside them (read or write),
        so knowing an id is not enough to call, note or move another client's lead. With lead ownership on, a member also
        cannot read (404) or act on (409, with the owner's name) a lead of someone else on ANY lead route."""
        lead_id, task_id = request.path_params.get("lead_id"), request.path_params.get("task_id")
        _, allowed = getattr(request.state, "workspace_scope", (None, None))
        hider = workspaces_mod._OWN.get()
        if not (lead_id or task_id) or (allowed is None and hider is None):
            return
        if task_id and not lead_id:                     # a task belongs to its lead's workspace
            lead_id = next((t.get("lead_id") for t in store.read("tasks") if t.get("id") == task_id), None)
            if not lead_id:
                return
        lead = next((l for l in store.read("leads") if l.get("id") == lead_id), None)
        if lead is None:
            return
        if allowed is not None and workspaces_mod.ws_of(lead) not in allowed:
            raise HTTPException(404, "Not found")
        if hider is not None and hider(lead):
            if request.method in ("GET", "HEAD"):
                raise HTTPException(404, "Not found")
            raise HTTPException(409, lead_access.refusal(store, getattr(request.state, "user", None), lead) or "This lead belongs to someone else.")

    from . import account_guard, routes_signup
    app = FastAPI(title="Outreach OS", dependencies=[Depends(account_guard.guard), Depends(role_guard), Depends(workspace_guard.guard), Depends(workspaces_mod.scope_dependency), Depends(lead_scope_guard)], docs_url="/docs" if docs else None,
                  redoc_url="/redoc" if docs else None, openapi_url="/openapi.json" if docs else None)
    app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                       allow_methods=["*"], allow_headers=["*"], expose_headers=["X-Renewed-Token"])
    store = open_store(data_file)
    app.state.store = store
    from . import accounts as accounts_mod
    from . import account_limits as account_limits_mod
    accounts_mod.migrate(store)               # existing data becomes account "mcn" (settings only; idempotent)
    from . import calltracker as calltracker_mod
    from . import calltracker_links, calltracker_sync
    calltracker_links.rows(store)             # one DialHalo connection per workspace -> links keyed by id (idempotent)
    if any(not (l.get("dh_workspace") or {}).get("id") for l in calltracker_links.all_links(store)):
        from . import calltracker_connect         # best effort, in the background: never slows or fails the start-up
        threading.Thread(target=calltracker_connect.fill_missing_workspaces, args=(store,), daemon=True, name="calltracker-names").start()
    ensure_cutover(store)                     # signed unsubscribe links start now; older unsigned ones get 60 days
    source_names.backfill(store)              # adds source_id next to source on older leads (idempotent, never rewrites source)

    @app.middleware("http")
    async def require_login(request: Request, call_next):
        path = request.url.path
        open_path = (not path.startswith("/api/") or path in PUBLIC_API_PATHS or request.method == "OPTIONS"
                     or (path in PUBLIC_GET_PATHS and request.method in ("GET", "HEAD"))
                     # Office runner: pairing with a one-time code, installers and bundle (each checks its code / token itself).
                     or path in RUNNER_PUBLIC_PATHS
                     or routes_signup.is_public(request.method, path)         # sign-up, Google / Microsoft, magic links
                     # Forgot password (always the same answer) and the signed report download link (the token is the key).
                     or (path in PASSWORD_PUBLIC_PATHS and request.method == "POST")
                     or (path.startswith(REPORT_FILE_PREFIX) and request.method in ("GET", "HEAD"))
                     or (path.startswith(TRACK_PREFIX) and request.method in ("GET", "HEAD"))      # email open / click tracking
                     or (path in (routes_mail_relay.PATH, routes_mail_relay.INBOX_PATH) and request.method == "POST" and routes_mail_relay.key_ok(request))   # sheet mail relay (shared key)
                     or (path == routes_project_report.PATH and request.method == "GET" and project_report.key_ok(request))   # dashboard read key
                     or (path == "/api/activation/event" and webhook_secret(store, routes_growth.WEBHOOK_SECRET)
                         and hmac.compare_digest(request.headers.get("x-webhook-secret", "").encode("utf-8", "replace"),
                                                 webhook_secret(store, routes_growth.WEBHOOK_SECRET).encode("utf-8")))
                     # Integrations hub: only the exact webhook / OAuth-callback routes, and only when their secret checks out.
                     or (path.startswith(("/api/webhooks/", "/api/oauth/")) and await gate_allows(store, request))
                     # DialHalo webhooks: only for a connection that exists; the route checks its signature, timestamp, replays.
                     or (path.startswith("/api/calltracker/hook/") and request.method == "POST"
                         and calltracker_mod.by_id(store, path.rsplit("/", 1)[-1][:40]) is not None)
                     # Lead capture: only the exact public capture addresses, and only when the token / signature / key checks out.
                     or (path.startswith("/api/inbound/") and await inbound_auth.gate_allows(store, request)))
        if open_path:
            return await call_next(request)
        token = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
        if token.startswith(extension_api.TOKEN_PREFIX):
            # Chrome-assistant pairing token: only the few /api/extension/ routes, never anything else.
            agent = extension_api.authenticate(store, password, token)
            if agent is None:
                return JSONResponse({"detail": "Login required"}, status_code=401)
            if not extension_api.path_allowed(request.method, path):
                return JSONResponse({"detail": "A pairing token can only be used by the Chrome assistant."}, status_code=403)
            if agent["sub"] == "local" and not _is_local(request):
                return JSONResponse({"detail": "This app has no password yet, so it only answers on this computer."}, status_code=403)
            request.state.user = agent
            return await call_next(request)
        if token.startswith(linkedin_runner.TOKEN_PREFIX):
            # Office runner token: only the runner's own routes (slots, heartbeat), never anything else.
            runner = linkedin_runner.authenticate(store, token)
            if runner is None:
                return JSONResponse({"detail": "Login required"}, status_code=401)
            if not linkedin_runner.path_allowed(request.method, path):
                return JSONResponse({"detail": "An office runner token can only be used by the office runner."}, status_code=403)
            request.state.user = runner
            return await call_next(request)
        if not auth.auth_on(store, password):
            if not _is_local(request):
                return JSONResponse({"detail": "This app has no password yet, so it only answers on this computer. "
                                               "Set OUTREACH_ADMIN_PASSWORD before opening it to anyone else."}, status_code=403)
            request.state.user = LOCAL_OWNER
            return await call_next(request)
        user = auth.authenticate(store, password, token)
        if user is None or (user["sub"] == auth.ADMIN_SUBJECT and not super_admin.admin_login_allowed(request, admin_login)):
            return JSONResponse({"detail": "Login required"}, status_code=401)
        request.state.user = user
        response = await call_next(request)
        renewed = auth.renewal(store, user) if path != "/api/logout" else None
        if renewed:
            response.headers["X-Renewed-Token"] = renewed
        return response

    # Outer layers (added last, run first): rate limits, then security headers on every response, even a 429 or 401.
    app.middleware("http")(rate_limit_middleware(make_limiters()))
    app.middleware("http")(security_headers_middleware(docs))
    app.include_router(make_auth_router(store, password, limiter, admin_login))
    app.include_router(make_security_router(store, password, limiter))
    app.include_router(super_admin.make_router(store, admin_login, password, limiter))

    email_sender = make_email_sender(store, email_transport, BASE_URL, channel_transport, smtp_factory)
    transactional_sender = make_transactional_sender(store, email_transport, channel_transport, smtp_factory)
    from . import alerts as alerts_mod
    alerts_mod.SENDER = transactional_sender

    def find(lead_id: str) -> tuple:
        leads = store.read("leads")
        for i, lead in enumerate(leads):
            if lead["id"] == lead_id:
                return leads, i
        raise HTTPException(404, "Lead not found")

    def change_lead(lead_id: str, change) -> dict:
        """Apply `change` to the latest saved copy of one lead (atomic) and return it presented."""
        saved = store.update_lead(lead_id, change)
        if saved is None:
            raise HTTPException(404, "Lead not found")
        return _present(saved)

    @app.get("/api/dashboard")
    def dashboard():
        leads = source_stats.real([_present(lead) for lead in workspaces_mod.filter_rows(store.read("leads"))])     # labelled test leads are not counted
        by_stage = {s: 0 for s in ALL_STAGES}
        for lead in leads:
            by_stage[lead["stage"]] += 1
        from . import pipeline_funnel
        reached = {s: 0 for s in ALL_STAGES}                           # where leads really are (calls, replies and LinkedIn acceptances move them even if nobody changed the stored stage)
        for stage in pipeline_funnel.effective_stages(store, leads).values():
            reached[stage] = reached.get(stage, 0) + 1
        setup = integrations.describe(store.read("integrations"))
        return {
            "total_leads": len(leads),
            "by_source": source_stats.by_source(leads),
            **source_stats.inbound_counts(leads),
            "inbound_connectors": sum(1 for c in capture_connectors.all_connectors(store) if c.get("enabled", True)),
            "hot": sum(1 for lead in leads if lead["band"] == "hot"),
            "by_stage": by_stage,
            "funnel": [{"stage": s, "count": reached[s]} for s in STAGES],
            "exits": [{"stage": s, "count": reached[s]} for s in EXIT_STAGES],
            "setup_done": sum(1 for i in setup if i["status"] == "configured"),
            "setup_total": len(setup),
            "reminders": [
                {"lead_id": lead["id"], "company": lead["company"], "text": lead["suggestion"]["action"]}
                for lead in leads if lead["band"] == "hot" and lead["stage"] not in ("customer", "advocate", "unsubscribed", "disqualified")
            ][:10],
        }

    @app.get("/api/leads")
    def list_leads(request: Request):
        seen = lead_access.visible_leads(store, getattr(request.state, "user", None), workspaces_mod.filter_rows(store.read("leads")))   # ownership on: a member sees own leads
        from . import email_state, lead_grid
        return email_state.mark(store, lead_grid.mark_dnd(store, linkedin_stages.list_extras(store, with_list_extras(store, sorted((_present(lead) for lead in seen), key=lambda x: -x["score"])))))

    @app.get("/api/leads/{lead_id}")
    def get_lead(lead_id: str, request: Request):
        leads, i = find(lead_id)
        if not workspaces_mod.visible(leads[i]) or not lead_access.can_see(store, getattr(request.state, "user", None), leads[i]):
            raise HTTPException(404, "Lead not found")
        from . import email_state
        return email_state.mark_one(store, _present(leads[i]))

    @app.post("/api/leads/import")
    def import_leads(body: ImportBody, request: Request):
        """Quick paste: the simple importer, now reading Apollo, Sales Navigator and other column names too. A member who
        pastes owns the new leads and gets a list; rows that belong to someone else are skipped and reported."""
        try:
            rows = quick_rows(body.csv, lead_fields_mod.list_fields(store)) if body.csv.strip() else []
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        account_limits_mod.check_current(store, "imports_per_day", len(rows))        # the account's daily imports limit
        from . import upload_owner
        user = getattr(request.state, "user", None)
        member = upload_owner.is_member(user)
        if member:
            upload_owner.check_caps(store, user, len(rows))
        own = upload_owner.Ownership(upload_owner.user_name(user), "quick paste") if member else None
        placed, owned_elsewhere, new_ids = [], [], []
        stats = {}
        erased = set(store.read("suppressed_hashes"))
        blocked = set(store.read("suppressed"))      # do-not-contact list, as the smart import skips it

        amap = accounts_mod.ws_account_map(store)
        target_account = amap.get(workspaces_mod.for_new_lead(), accounts_mod.MCN)
        same = lambda l: accounts_mod.account_of_lead(amap, l) == target_account     # dedupe within one account only

        def merge_in(leads: list) -> list:
            keys = lambda l: {l["dedupe_key"], *(f"{k}:{l.get(k)}" for k in ("email", "phone", "domain"))}   # merges re-key
            ours = [l for l in leads if same(l)]
            seen = set().union(*map(keys, ours))
            mine = set().union(*map(keys, workspaces_mod.filter_rows(ours, owned=False))) if workspaces_mod.scoped(owned=False) else seen
            created = duplicates = rejected = merged = suppressed = elsewhere = 0
            limited_login = workspaces_mod._SCOPE.get()[1] is not None
            for row in rows:
                lead = _build_lead(row, body.source)
                if lead is None:
                    rejected += 1
                elif lead_hashes(lead) & erased or (lead.get("email") or "") in blocked:
                    suppressed += 1                  # this person asked for their data to be erased
                elif lead["dedupe_key"] in seen:
                    if lead["dedupe_key"] in mine or limited_login:     # SECURITY: a limited login is not told it is held elsewhere
                        duplicates += 1
                        twin = next((l for l in leads if l.get("dedupe_key") == lead["dedupe_key"] and same(l) and workspaces_mod.visible_ws(l)), None)
                        if own and twin is not None:
                            if own.conflict(twin):
                                owned_elsewhere.append({"lead_id": twin["id"], "owner": twin["owner"]})
                                continue                  # somebody else's lead: not touched, not merged
                            placed.append(twin["id"])
                            leads[leads.index(twin)] = own.stamp(twin)
                        sales_import_mod.reimport(leads, lead["dedupe_key"], row, lambda l: same(l) and workspaces_mod.visible_ws(l), datetime.now(timezone.utc))
                    else:
                        elsewhere += 1               # held in another workspace: skipped, nothing about it shown
                elif ((target := _contactless_match(leads, lead)) is not None and workspaces_mod.visible_ws(leads[target])
                      and same(leads[target])):
                    if own and own.conflict(leads[target]):
                        owned_elsewhere.append({"lead_id": leads[target]["id"], "owner": leads[target]["owner"]})
                        continue
                    leads[target] = _merge_contact(leads[target], lead)
                    if own:
                        leads[target] = own.stamp(leads[target])
                        placed.append(leads[target]["id"])
                    seen |= keys(leads[target]) | {lead["dedupe_key"]}
                    merged += 1
                else:
                    seen.add(lead["dedupe_key"])
                    leads.append(own.stamp(lead) if own else lead)
                    new_ids.append(lead["id"])
                    if own:
                        placed.append(lead["id"])
                    created += 1
            stats.update(created=created, duplicates=duplicates, rejected=rejected, merged=merged, **({"suppressed": suppressed} if suppressed else {}),
                         **({"elsewhere": elsewhere} if elsewhere else {}))
            return leads
        store.update("leads", merge_in)
        if not member and stats.get("created"):
            from . import assignment
            assignment.assign_created(store, new_ids)
        if member:
            row = upload_owner.finish_upload(store, own.uploader, "Quick paste " + _now()[:10], list(dict.fromkeys(placed)), "quick paste", blocked)
            stats.update(list_id=(row or {}).get("id"), owned_by_other=owned_elsewhere)
        return stats

    @app.post("/api/leads/{lead_id}/stage")
    def move_stage(lead_id: str, body: StageBody, request: Request):
        find(lead_id)
        user = getattr(request.state, "user", None)
        who = audit.actor_of(user)["name"]
        reason = body.reason.strip()[:500]
        is_owner = (user or {}).get("role", "owner") == "owner"
        refused = {}

        def move(lead: dict):
            # Normal moves follow app/stages.py; going back needs a reason; skipping steps needs an owner, force and a reason.
            rule = stage_rule(lead["stage"], body.stage, bool(lead.get("consent")))
            if rule == "no" or (rule == "reason" and not reason) or (rule == "owner" and not (is_owner and body.force and reason)):
                refused.update({"from": lead["stage"], "rule": rule})
                return None
            why = f": {reason}" if reason else ""
            return {**lead, "stage": body.stage, "timeline": [*lead["timeline"], {**_event("stage", f"{lead['stage']} → {body.stage} (by {who}){why}"), "by": who,
                                                                                **({"reason": reason} if reason else {})}]}
        store.update_lead(lead_id, move)
        if refused:
            hint = {"reason": " Going back a stage needs a reason.", "owner": " Skipping steps needs an owner, with a reason."}.get(refused["rule"], "")
            raise HTTPException(400, f"Cannot move from {refused['from']} to {body.stage}.{hint}")
        audit.record_stage(store, request, lead_id, body.stage)
        if body.stage in ("customer", "advocate"):
            project_report.set_dates(store, lead_id, customer_at=datetime.now(timezone.utc).isoformat(), by=who, only_if_empty=True)
        if body.stage == "interested":
            on_became_interested(store, lead_id, "Moved to Interested")
        if body.stage == "unsubscribed":
            ledger_consent(store, lead_id, "withdrawn", "any", "", "moved to Unsubscribed by a person", "person",
                           audit.actor_of(getattr(request.state, "user", None))["name"])
        fire(store, "stage_change", body.stage, lead_id)
        return _present(next(l for l in store.read("leads") if l["id"] == lead_id))

    @app.post("/api/leads/{lead_id}/consent")
    def record_consent(lead_id: str, body: ConsentBody, request: Request):
        text = body.text.strip()
        if len(text) < 3:
            raise HTTPException(400, "Write what they said and how (for example: 'Yes on a call with Amit, 3 Nov').")
        channel = (body.channel or "any").strip().lower()
        if channel not in (*CONSENT_CHANNELS, "any"):
            raise HTTPException(400, "Pick the channel they agreed to: email, call, WhatsApp or SMS.")
        who = audit.actor_of(getattr(request.state, "user", None))["name"]
        saved = change_lead(lead_id, lambda lead: {
            **lead, "consent": add_consent(lead, {"text": text[:500], "at": _now(), "source": body.source or "recorded by a person",
                                                  "channel": channel}),
            "consent_withdrawn_at": None,
            "timeline": [*lead["timeline"], {**_event("consent", f"Said yes ({channel}): {text[:500]} (recorded by {who})"), "by": who}]})
        ledger_consent(store, lead_id, "given", channel, text, body.source or "recorded by a person", "person", who)
        if body.move_to_interested:
            moved = store.update_lead(lead_id, lambda lead: {**lead, "stage": "interested", "timeline": [*lead["timeline"], {
                **_event("stage", f"{lead['stage']} → interested (consent recorded by {who})"), "by": who}]}
                if can_move(lead["stage"], "interested", has_consent=True) else None)
            if moved and moved["stage"] == "interested":
                on_became_interested(store, lead_id, "Said yes" + (f" ({body.channel})" if body.channel else ""))
                fire(store, "stage_change", "interested", lead_id)
            saved = _present(next(l for l in store.read("leads") if l["id"] == lead_id))
        return saved

    @app.patch("/api/leads/{lead_id}")
    def edit_lead(lead_id: str, body: EditBody, request: Request):
        """Correct contact details by hand. Logged with who, when, old and new value; shown in the lead journey."""
        user = getattr(request.state, "user", None)
        if user and not auth.can_edit_contacts(user):
            raise HTTPException(403, "Your login is not allowed to edit contact details. Ask an owner.")
        changes = {k: v for k, v in body.model_dump(exclude={"reason"}).items() if v is not None}
        if not changes:
            raise HTTPException(400, "Nothing to change.")
        try:
            result = audit.edit_contact(store, lead_id, changes, audit.actor_of(getattr(request.state, "user", None)), body.reason.strip())
        except LookupError:
            raise HTTPException(404, "Lead not found")
        except audit.EditRefused as exc:
            raise HTTPException(400, str(exc)) from exc
        return {**_present(result["lead"]), "changed": result["changed"]}

    @app.get("/api/leads/{lead_id}/changes")
    def lead_changes(lead_id: str):
        find(lead_id)
        return audit.log_for(store, lead_id)

    @app.get("/api/change-log")
    def change_log(limit: int = 300):
        hidden = workspaces_mod.hidden_ids(store.read("leads"))       # another workspace's corrections stay out
        return [r for r in audit.log_for(store, "", 20000) if r.get("lead_id") not in hidden][:max(1, min(limit, 1000))]

    @app.post("/api/leads/{lead_id}/note")
    def add_note(lead_id: str, body: NoteBody, request: Request):
        who = audit.actor_of(getattr(request.state, "user", None))["name"]
        saved = change_lead(lead_id, lambda lead: {**lead, "timeline": [*lead["timeline"], {**_event(body.kind, body.text), "by": who}]})
        if body.kind == "call":
            close_call_tasks(store, lead_id, body.text)
            saved = _present(next(l for l in store.read("leads") if l["id"] == lead_id))
        return saved

    @app.get("/api/integrations")
    def list_integrations(request: Request):
        rows = integrations.describe(store.read("integrations"))
        user = getattr(request.state, "user", None)
        if accounts_mod.is_client(user):          # a client sees only the platform connections granted to its account
            granted = set((accounts_mod.find(store, accounts_mod.of_user(user)) or {}).get("integrations_granted") or [])
            rows = [r for r in rows if r.get("id") in granted]
        return rows

    @app.put("/api/integrations/{integration_id}")
    def save_integration(integration_id: str, body: IntegrationBody, request: Request):
        if integration_id not in integrations.known_ids():
            raise HTTPException(404, "Unknown integration")
        if body.mode not in next(i for i in integrations.CATALOGUE + integrations.SOURCE_CATALOGUE if i["id"] == integration_id)["modes"]:
            raise HTTPException(400, "This connection does not offer that mode")
        saved = store.read("integrations")
        existing = saved.get(integration_id, {}).get("values", {})
        merged = {**existing, **{k: v for k, v in body.values.items() if v and not str(v).startswith("••••")}}
        if merged.get("click_to_call_url") and body.mode == "api":
            from .channels.config import dial_link_problem
            if dial_link_problem(merged["click_to_call_url"]):
                raise HTTPException(400, dial_link_problem(merged["click_to_call_url"]))
        # keep hub data (other providers, last test, tokens) stored next to mode / values
        from . import audit_settings
        with audit_settings.watch(store, request, f"Connection: {integration_id}", "integration.save", "integrations", integration_id, all_secret=True):
            store.write("integrations", {**saved, integration_id: {**saved.get(integration_id, {}), "mode": body.mode, "values": merged}})
        return next(i for i in integrations.describe(store.read("integrations"), all_cards=True) if i["id"] == integration_id)

    @app.get("/api/stories")
    def list_stories():
        return store.read("stories")

    @app.post("/api/stories")
    def add_story(body: StoryBody):
        story = {"id": uuid.uuid4().hex[:8], **body.model_dump(), "created_at": _now()}
        store.write("stories", [*store.read("stories"), story])
        return story

    @app.post("/api/prompts/generate")
    def generate_prompt(body: PromptBody, request: Request):
        spec = body.model_dump()
        profile = brand_mod.prompt_profile(accounts_mod.view_for(store, getattr(request.state, "user", None)))
        if body.use_ai:
            written = ai_write_prompt(store, build_prompt_body(spec, profile=profile), ai_transport)
            if written:
                return {"prompt": with_guardrails(written, profile), "ai": True}
            return {"prompt": build_prompt(spec, profile=profile), "ai": False,
                    "note": "The AI writer is not connected or did not answer, so the standard template was used."}
        return {"prompt": build_prompt(spec, profile=profile), "ai": False}

    app.include_router(make_lead_ops_router(store, _present))     # before the outreach routes: /api/leads/bulk
    app.include_router(make_lead_ageing_router(store))
    app.include_router(make_send_audit_router(store))
    app.include_router(make_router(store, _build_lead, _present, email_sender, ai_transport))
    app.include_router(make_jobs_router(store, _build_lead, _present))
    app.include_router(make_growth_router(store, _build_lead, _present))
    app.include_router(make_sequences_router(store))
    app.include_router(make_lead_fields_router(store, _present))
    brand_mod.remember(store)
    app.include_router(make_brand_router(store))
    app.include_router(make_enrich_router(store, fetcher, apollo_transport))
    app.include_router(make_workflows_router(store, ai_transport))
    app.include_router(make_flows_router(store, email_sender, channel_transport, resolver, ai_transport))
    app.include_router(make_setup_router(store, email_transport, ai_transport, apollo_transport, BASE_URL, routes_growth.WEBHOOK_SECRET, lambda: bool(password),
                                           source_transports={"fetch": fetcher, **(campaign_transports or {})}))
    app.include_router(make_guides_router())
    app.include_router(make_whatsapp_router(store, _present))
    app.include_router(make_insights_router(store, _present))
    app.include_router(make_today_router(store, _present))
    app.include_router(make_providers_router(store, fetcher))
    app.include_router(make_activities_router(store, transactional_sender))
    from .growth_core import public_base_url as _public_base_url
    base_url_of = lambda: _public_base_url(store, BASE_URL)
    app.include_router(make_reports_router(store, base_url_of, transactional_sender))
    app.include_router(make_password_router(store, base_url_of, transactional_sender))
    from . import routes_console
    app.include_router(routes_signup.make_router(store, password, base_url_of, transactional_sender))
    app.include_router(routes_console.make_router(store, password, base_url_of, transactional_sender))
    app.include_router(make_contacts_router(store, _present))
    app.include_router(make_tracking_router(store, base_url_of))
    app.include_router(routes_project_report.make_router(store))
    app.include_router(routes_mail_relay.make_router(store, smtp_factory, resolver, imap_factory))
    app.include_router(make_linkedin_router(store))
    app.include_router(make_linkedin_accounts_router(store))
    app.include_router(make_lists_router(store, _present))
    app.include_router(make_assignment_router(store))
    app.include_router(make_assignment_rules_router(store))
    app.include_router(make_companies_router(store))
    app.include_router(make_workspaces_router(store))
    from .routes_accounts import make_router as make_accounts_router
    app.include_router(make_accounts_router(store))
    from .routes_account_usage import make_router as make_account_usage_router
    app.include_router(make_account_usage_router(store))
    app.include_router(make_audit_router(store))
    app.include_router(make_analytics_router(store))
    from .routes_email_checker import make_router as make_email_checker_router
    app.include_router(make_email_checker_router(store))
    from .routes_reverse_lookup import make_router as make_reverse_lookup_router
    app.include_router(make_reverse_lookup_router(store, fetcher))       # reverse email lookup (free steps only)
    from .routes_hiring_signal import make_router as make_hiring_signal_router
    app.include_router(make_hiring_signal_router(store, fetcher))
    from .routes_lead_research import make_router as make_lead_research_router
    app.include_router(make_lead_research_router(store, (campaign_transports or {}).get("domain_signals")))   # domain signals, search links, ask-contact
    from .routes_company_register import make_router as make_company_register_router
    app.include_router(make_company_register_router(store, {"fetch": fetcher, **(campaign_transports or {})}))   # MCA company register
    from .routes_funnel import make_router as make_funnel_router
    app.include_router(make_funnel_router(store))
    app.include_router(make_extension_router(store, transactional_sender))
    app.include_router(make_compliance_router(store))
    app.include_router(make_channels_router(store, channel_transport or channel_request, smtp_factory, imap_factory, resolver,
                                            BASE_URL, _present, inbound_processor, delivery_processor, transactional_sender))
    app.include_router(make_import_router(store))
    app.include_router(make_inbound_router(store, BASE_URL, capture_graph_transport, capture_sheet_fetcher))
    app.include_router(make_capture_router(store, BASE_URL, capture_graph_transport))
    app.include_router(make_exports_router(store, _present))
    # Campaigns: Apollo / Google Places / Firecrawl POSTs, Hunter / verifier GETs, careers pages and the crawler.
    campaign_io = {"post": apollo_transport, "get": get_json, "fetch": fetcher, **(campaign_transports or {})}
    app.include_router(make_campaigns_router(store, campaign_io, _present, transactional_sender))
    app.include_router(make_find_leads_router(store, campaign_io, transactional_sender))
    app.include_router(make_prospects_router(store, campaign_io))
    app.include_router(make_hiring_engine_router(store, campaign_io))
    app.include_router(make_reply_inbox_router(store))
    app.include_router(make_rep_router(store, _present))
    app.include_router(make_call_log_router(store))
    app.include_router(make_leaderboard_router(store))
    app.include_router(make_call_retry_router(store))
    app.include_router(make_icp_router(store, ai_transport))
    app.include_router(make_mcp_router(store))
    app.include_router(make_signals_router(store, signal_fetch, ai_transport))
    app.include_router(make_linkedin_agent_router(store, transactional_sender))
    cloud_router = make_linkedin_cloud_router(store, data_file)
    app.state.linkedin_cloud = cloud_router
    app.include_router(cloud_router)
    app.include_router(make_linkedin_runner_router(store, cloud_router))
    app.include_router(make_sources_router(store, campaign_io))
    app.include_router(make_email_gate_router(store, campaign_io))
    app.include_router(make_deliverability_router(store))
    app.include_router(make_lead_sources_router(store))
    from .routes_calltracker import make_router as make_calltracker_router
    app.include_router(make_calltracker_router(store, BASE_URL))
    from .routes_harvest import make_router as make_harvest_router
    app.include_router(make_harvest_router(store, campaign_io))          # lead harvest (keyword x location jobs)
    from .routes_find_clients import make_router as make_find_clients_router
    from .routes_client_outreach import make_router as make_client_outreach_router
    app.include_router(make_find_clients_router(store, {**campaign_io, "ai": ai_transport}))   # website profile, competitors, find clients
    app.include_router(make_client_outreach_router(store, email_sender, BASE_URL, ai_transport))   # draft queue, warm leads, costs
    from .routes_lead_webhook import make_router as make_lead_webhook_router
    app.include_router(make_lead_webhook_router(store))                  # lead webhook / Google Sheets push (owner only)
    if any(j.get("status") == "pending" for j in store.read("ct_outbox")) or store.read("ct_unmatched") or calltracker_sync.wanted(store):
        calltracker_mod.kick(store)               # pushes queued before a restart carry on; numbers not in Outreach are re-checked; lead sync sweeps
    from . import calltracker_kit as _kit
    _kit.start_loop(store)                        # nightly reconcile of calls a webhook missed (no-op in tests)
    if os.environ.get("OUTREACH_AUTORUN") == "1":
        from .inbound_meta_pull import run_meta_pulls
        start_background(store, email_sender, capture_runner=lambda: run_sheet_syncs(store, capture_sheet_fetcher),
                         pull_runner=lambda: run_meta_pulls(store, capture_graph_transport),
                         campaign_runner=lambda now: run_due_campaigns(
            store, now, campaign_io, transactional_sender, ignore_hours=os.environ.get("OUTREACH_IGNORE_BUSINESS_HOURS") == "1"),
                         gate_runner=lambda: email_gate.check_pending(store, campaign_io, background=True))
        start_imap_poller(store, imap_factory)
        from . import recrawl
        recrawl.start_loop(store, fetcher)            # monthly re-read of active leads' websites: 20 domains an hour at most
    return app


app = create_app()
