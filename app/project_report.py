"""Per-project funnel by day + spend records, for the dashboards.

milestone dates: a lead may carry explicit `meeting_booked_at` / `customer_at` (set by the caller, a calendar booking or a
call outcome); analytics_range.milestones() prefers them over dates worked out from the timeline.
Spend: collection `project_spend` rows {id, workspace, campaign, date (IST day), kind, amount, note, by, at}.
Report: counts per IST day (same columns as the sheet) for one workspace, optionally one tag, plus spend and cost per result.
"""
import hmac
import os
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from . import analytics_range as ar
from .source_stats import real

IST = ar.IST
SPEND_KINDS = ("meta_ads", "whatsapp", "voicebot", "other")
COLUMNS = ("leads", "contacted", "replied", "interested", "meeting", "customer")
MAX_AMOUNT = 100_000_000
MAX_DAYS = 400


class ReportError(ValueError):
    pass


def key_ok(request) -> bool:
    """Read-only dashboard key in X-Report-Key (env OUTREACH_REPORT_KEY, 24+ characters); no key set = no access."""
    want = os.environ.get("OUTREACH_REPORT_KEY", "")
    got = request.headers.get("x-report-key", "")
    return len(want) >= 24 and hmac.compare_digest(got.encode("utf-8", "replace"), want.encode("utf-8"))


def _when(value, what: str) -> str:
    """A date or date-time as an ISO string with offset (a bare date = 12:00 IST that day)."""
    text = str(value or "").strip()
    try:
        if len(text) <= 10:
            return datetime.combine(date.fromisoformat(text), datetime.min.time().replace(hour=12), IST).isoformat(timespec="seconds")
        d = datetime.fromisoformat(text)
    except ValueError:
        raise ReportError(f"{what}: use a date like 2026-12-16.") from None
    return (d if d.tzinfo else d.replace(tzinfo=IST)).isoformat(timespec="seconds")


def set_dates(store, lead_id: str, meeting_booked_at=None, customer_at=None, by: str = "", only_if_empty: bool = False) -> dict:
    """Record the meeting-booked and/or became-customer date on a lead. Returns the dates now held."""
    changes = {}
    if meeting_booked_at not in (None, ""):
        changes["meeting_booked_at"] = _when(meeting_booked_at, "Meeting booked")
    if customer_at not in (None, ""):
        changes["customer_at"] = _when(customer_at, "Became customer")
    if not changes:
        raise ReportError("Give meeting_booked_at and/or customer_at.")
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")

    def apply(lead):
        use = {k: v for k, v in changes.items() if not (only_if_empty and lead.get(k))}
        if not use:
            return lead
        text = "; ".join(f"{'Meeting booked' if k == 'meeting_booked_at' else 'Became customer'} on {v[:10]}" for k, v in use.items())
        return {**lead, **use, "timeline": [*lead.get("timeline", []), {"at": stamp, "kind": "milestone", "text": text + (f" (by {by})" if by else ""), "by": by}]}
    store.update_lead(lead_id, apply)
    lead = next((l for l in store.read("leads") if l["id"] == lead_id), None)
    if lead is None:
        raise LookupError("Lead not found")
    return {"meeting_booked_at": lead.get("meeting_booked_at"), "customer_at": lead.get("customer_at")}


# ---------- spend ----------

def add_spend(store, body: dict, by: str, workspaces_ok: Optional[set]) -> dict:
    ws = str(body.get("workspace") or "main").strip()[:60]
    if workspaces_ok is not None and ws not in workspaces_ok:
        raise ReportError("That workspace is not yours.")
    kind = str(body.get("kind") or "").strip()
    if kind not in SPEND_KINDS:
        raise ReportError(f"kind must be one of: {', '.join(SPEND_KINDS)}.")
    try:
        amount = round(float(body.get("amount")), 2)
    except (TypeError, ValueError):
        raise ReportError("amount: type a number.") from None
    if not 0 < amount <= MAX_AMOUNT:
        raise ReportError("amount: more than 0 and at most 100,000,000.")
    try:
        day = date.fromisoformat(str(body.get("date") or datetime.now(IST).date().isoformat())[:10]).isoformat()
    except ValueError:
        raise ReportError("date: use a day like 2026-12-16.") from None
    row = {"id": uuid.uuid4().hex[:10], "workspace": ws, "campaign": str(body.get("campaign") or "").strip()[:80], "date": day,
           "kind": kind, "amount": amount, "note": str(body.get("note") or "").strip()[:200], "by": by,
           "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    store.update("project_spend", lambda rows: [*rows[-49999:], row])
    return row


def list_spend(store, workspaces_ok: Optional[set], workspace: str = "", date_from: str = "", date_to: str = "") -> list:
    return [r for r in store.read("project_spend")
            if (workspaces_ok is None or r["workspace"] in workspaces_ok) and (not workspace or r["workspace"] == workspace)
            and (not date_from or r["date"] >= date_from) and (not date_to or r["date"] <= date_to)]


def remove_spend(store, spend_id: str, workspaces_ok: Optional[set]) -> bool:
    rows = store.read("project_spend")
    row = next((r for r in rows if r["id"] == spend_id), None)
    if row is None or (workspaces_ok is not None and row["workspace"] not in workspaces_ok):
        return False
    store.update("project_spend", lambda rs: [r for r in rs if r["id"] != spend_id])
    return True


# ---------- report ----------

def _day_of(dt: Optional[datetime]) -> Optional[str]:
    return dt.astimezone(IST).date().isoformat() if dt else None


def _per(spend: float, n: int):
    return round(spend / n, 2) if n and spend else None


def funnel_daily(store, workspace: str, tag: str = "", date_from: str = "", date_to: str = "", campaign: str = "") -> dict:
    today = datetime.now(IST).date()
    try:
        end = date.fromisoformat(date_to[:10]) if date_to else today
        start = date.fromisoformat(date_from[:10]) if date_from else end - timedelta(days=29)
    except ValueError:
        raise ReportError("from / to: use days like 2026-12-16.") from None
    if end < start or (end - start).days >= MAX_DAYS:
        raise ReportError(f"from must be on or before to, and the range at most {MAX_DAYS} days.")
    workspace = (workspace or "").strip() or "main"
    tag_l = tag.strip().lower()
    leads = [l for l in real(store.read("leads")) if (l.get("workspace") or "main") == workspace
             and (not tag_l or tag_l in {str(t).lower() for t in (l.get("tags") or [])})
             and (not campaign or l.get("campaign_id") == campaign)]
    days = {(start + timedelta(days=i)).isoformat(): {"date": (start + timedelta(days=i)).isoformat(), **{c: 0 for c in COLUMNS}}
            for i in range((end - start).days + 1)}
    for lead in leads:
        marks = ar.milestones(lead)
        d = _day_of(ar._t(lead.get("created_at")))
        if d in days:
            days[d]["leads"] += 1
        for step in ar.FUNNEL:
            d = _day_of(marks.get(step))
            if d in days:
                days[d][step] += 1
    spend = list_spend(store, None, workspace, start.isoformat(), end.isoformat())
    if campaign:
        spend = [r for r in spend if r["campaign"] in ("", campaign)]
    for row in days.values():
        for kind in SPEND_KINDS:
            row[f"spend_{kind}"] = 0.0
    for r in spend:
        days[r["date"]][f"spend_{r['kind']}"] = round(days[r["date"]][f"spend_{r['kind']}"] + r["amount"], 2)
    for row in days.values():
        row["spend_total"] = round(sum(row[f"spend_{k}"] for k in SPEND_KINDS), 2)
    rows = list(days.values())
    total = {c: sum(r[c] for r in rows) for c in COLUMNS}
    total.update({f"spend_{k}": round(sum(r[f"spend_{k}"] for r in rows), 2) for k in (*SPEND_KINDS, "total")})
    total.update(cost_per_lead=_per(total["spend_total"], total["leads"]), cost_per_meeting=_per(total["spend_total"], total["meeting"]),
                 cost_per_customer=_per(total["spend_total"], total["customer"]))
    return {"workspace": workspace, "tag": tag, "campaign": campaign, "from": start.isoformat(), "to": end.isoformat(),
            "currency": "INR", "lead_count": len(leads), "rows": rows, "total": total}
