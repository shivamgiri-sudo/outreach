"""Warm leads: everyone who showed interest on any channel, in one list, hottest first.

Signals, all read from what is already stored (nothing here changes a lead):
  * replies on e-mail, WhatsApp, LinkedIn or SMS (lead timeline `[label] (channel, source) text`, app/reply_inbox.parse_reply):
    interested, a question, "not now", "talk to someone else";
  * logged calls (collection `activities`, type call, app/activities.CALL_OUTCOMES): interested, meeting booked, call back,
    connected;
  * meetings booked (app/analytics_range.milestones) and e-mail opens / clicks (lead["engagement"]).
A lead that refused, unsubscribed, was lost or is a do-not-contact is left out; a customer is left out too (already won).
Older signals count less: full weight in the last 7 days, half up to the window, then nothing.
"""
from datetime import datetime, timedelta, timezone
from typing import Optional

from .reply_inbox import parse_reply

REPLY_POINTS = {"interested": 50, "question": 35, "wrong_person": 12, "not_now": 10, "other": 8}
CALL_POINTS = {"meeting_booked": 60, "interested": 45, "call_back": 25, "connected": 8}
MEETING_POINTS = 60
COLD_OUT = ("unsubscribed", "disqualified", "lost", "won", "customer")
REFUSALS = ("not_interested", "unsubscribe", "bounce")
NEXT = {"meeting": "Prepare for the meeting and confirm the time.", "interested": "Call today and offer two times for a meeting.",
        "question": "Answer the question, then ask for a short call.", "call_back": "Call back at the time they asked.",
        "not_now": "Note the month they gave and follow up then.", "wrong_person": "Ask who handles this and reach out to them.",
        "opens": "They keep reading your e-mails: call them.", "other": "Read their message and reply."}
MAX_ROWS = 300


def _when(stamp) -> Optional[datetime]:
    try:
        t = datetime.fromisoformat(str(stamp or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _weight(at: Optional[datetime], now: datetime, days: int) -> float:
    if at is None:
        return 0.5
    age = (now - at).days
    return 1.0 if age <= 7 else 0.5 if age <= days else 0.0


def lead_signals(lead: dict, calls: list) -> tuple:
    """([signal], refused?) for one lead. A signal: {channel, kind, at, text, points}."""
    out, refused, last_reply = [], False, None
    for e in lead.get("timeline") or []:
        p = parse_reply(e)
        if not p:
            continue
        last_reply = p["label"]
        if p["label"] in REPLY_POINTS:
            out.append({"channel": p["channel"] or "email", "kind": p["label"], "at": e.get("at"), "text": p["text"][:200],
                        "points": REPLY_POINTS[p["label"]]})
    if last_reply in REFUSALS:
        refused = True
    for c in calls:
        if c.get("outcome") in CALL_POINTS:
            out.append({"channel": "call", "kind": c["outcome"], "at": c.get("at"), "text": (c.get("body") or "")[:200],
                        "points": CALL_POINTS[c["outcome"]], "by": c.get("by") or ""})
    if calls and calls[-1].get("outcome") == "not_interested":
        refused = True
    from .analytics_range import milestones
    met = milestones(lead).get("meeting")
    if met:
        out.append({"channel": "meeting", "kind": "meeting", "at": met.isoformat() if hasattr(met, "isoformat") else str(met),
                    "text": "Meeting booked", "points": MEETING_POINTS})
    eng = lead.get("engagement") or {}
    opens, clicks = int(eng.get("opens") or 0), int(eng.get("clicks") or 0)
    if opens >= 2 or clicks:
        out.append({"channel": "email", "kind": "opens", "at": eng.get("last_open_at") or eng.get("last_click_at"),
                    "text": f"Opened {opens} times" + (f", clicked {clicks}" if clicks else ""), "points": min(20, 4 * opens + 8 * clicks)})
    return out, refused


def build(leads: list, activities: list, now: Optional[datetime] = None, days: int = 30, channel: str = "") -> dict:
    now = now or datetime.now(timezone.utc)
    days = max(1, min(int(days or 30), 365))
    calls_by = {}
    for a in activities:
        if a.get("type") == "call" and a.get("lead_id"):
            calls_by.setdefault(a["lead_id"], []).append(a)
    for rows in calls_by.values():
        rows.sort(key=lambda a: a.get("at") or "")
    rows, by_channel = [], {}
    for lead in leads:
        if (lead.get("stage") or "") in COLD_OUT or lead.get("dnc"):
            continue
        signals, refused = lead_signals(lead, calls_by.get(lead["id"], []))
        if refused or not signals:
            continue
        for s in signals:
            s["weight"] = _weight(_when(s["at"]), now, days)
        live = [s for s in signals if s["weight"] > 0]
        if not live:
            continue
        if channel and not any(s["channel"] == channel for s in live):
            continue
        heat = min(100, round(sum(s["points"] * s["weight"] for s in live)))
        live.sort(key=lambda s: s.get("at") or "", reverse=True)
        best = max(live, key=lambda s: s["points"])
        for s in live:
            by_channel[s["channel"]] = by_channel.get(s["channel"], 0) + 1
        rows.append({"lead_id": lead["id"], "company": lead.get("company") or "", "contact": lead.get("contact_name") or "",
                     "title": lead.get("title") or "", "phone": lead.get("phone") or "", "email": lead.get("email") or "",
                     "stage": lead.get("stage") or "", "owner": lead.get("owner") or "", "campaign_id": lead.get("campaign_id") or "",
                     "heat": heat, "band": "hot" if heat >= 60 else "warm", "channels": sorted({s["channel"] for s in live}),
                     "last_at": live[0].get("at"), "last": live[0], "signals": live[:8],
                     "next_step": NEXT.get("meeting" if best["kind"] in ("meeting", "meeting_booked") else best["kind"], NEXT["other"])})
    rows.sort(key=lambda r: (-r["heat"], str(r["last_at"] or "")), reverse=False)
    return {"total": len(rows), "hot": sum(1 for r in rows if r["band"] == "hot"), "warm": sum(1 for r in rows if r["band"] == "warm"),
            "by_channel": by_channel, "days": days, "leads": rows[:MAX_ROWS]}
