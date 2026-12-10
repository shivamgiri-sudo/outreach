"""Cost per result for each campaign: per lead, per reply, per meeting and per client won, from unit costs the owner types.

Counts come from what is stored: a campaign's leads (lead["campaign_id"]), e-mails sent to them for real (outbox status
"sent"; practice e-mails cost nothing), WhatsApp messages sent (whatsapp_outbox status "sent"), calls logged
(activities type call), Google Places credits used by the harvests that brought those leads in (harvest_jobs credits,
shared out by each job's leads), and replies / meetings / customers (app/analytics_range.milestones). Spend = each count x
its unit cost + the campaign's own fixed amount. A result with no count shows "no result yet" instead of a cost.
Settings key "campaign_costs" = {currency, units: {email, whatsapp, call, lead, places_credit}, fixed: {campaign_id: amount}}.
"""
from collections import defaultdict

UNITS = ("email", "whatsapp", "call", "lead", "places_credit")
UNIT_LABELS = {"email": "Per e-mail sent", "whatsapp": "Per WhatsApp message", "call": "Per call logged",
               "lead": "Per lead bought / found", "places_credit": "Per Google Places credit"}
DEFAULT_UNITS = {"email": 0.0, "whatsapp": 0.0, "call": 0.0, "lead": 0.0, "places_credit": 0.0}
MAX_AMOUNT = 10_000_000
NO_CAMPAIGN = "__none__"


def get_config(store) -> dict:
    saved = store.read("settings").get("campaign_costs") or {}
    units = {**DEFAULT_UNITS, **{k: float(v) for k, v in (saved.get("units") or {}).items() if k in UNITS}}
    return {"currency": saved.get("currency") or "INR", "units": units, "fixed": dict(saved.get("fixed") or {})}


def _amount(value, what: str) -> float:
    try:
        n = round(float(value), 4)
    except (TypeError, ValueError):
        raise ValueError(f"{what}: type a number.") from None
    if n < 0 or n > MAX_AMOUNT:
        raise ValueError(f"{what}: between 0 and {MAX_AMOUNT:,}.")
    return n


def save_config(store, raw: dict, campaign_ids: set) -> dict:
    raw = raw if isinstance(raw, dict) else {}
    cur = get_config(store)
    units = dict(cur["units"])
    for k, v in (raw.get("units") or {}).items():
        if k in UNITS:
            units[k] = _amount(v, UNIT_LABELS[k])
    fixed = dict(cur["fixed"])
    for cid, v in (raw.get("fixed") or {}).items():
        if cid in campaign_ids or cid == NO_CAMPAIGN:
            fixed[cid] = _amount(v, "Fixed amount")
    currency = str(raw.get("currency") or cur["currency"]).upper()[:3]
    if not currency.isalpha():
        raise ValueError("Currency: three letters, for example INR.")
    out = {"currency": currency, "units": units, "fixed": fixed}
    store.update("settings", lambda s: {**s, "campaign_costs": out})
    return out


def _per(spend: float, count: int):
    return round(spend / count, 2) if count and spend else None


def report(store, leads: list, campaigns: list) -> dict:
    """{config, rows[], totals} for the leads in the caller's scope."""
    from .analytics_range import milestones
    cfg = get_config(store)
    u = cfg["units"]
    by_campaign = defaultdict(list)
    for l in leads:
        by_campaign[l.get("campaign_id") or NO_CAMPAIGN].append(l)
    ids = {l["id"] for l in leads}
    emails, whatsapps, calls, booked = defaultdict(int), defaultdict(int), defaultdict(int), set()
    for m in store.read("outbox"):
        if m.get("status") == "sent" and m.get("lead_id") in ids:
            emails[m["lead_id"]] += 1
    for m in store.read("whatsapp_outbox"):
        if m.get("status") == "sent" and m.get("lead_id") in ids:
            whatsapps[m["lead_id"]] += 1
    for a in store.read("activities"):
        if a.get("type") == "call" and a.get("lead_id") in ids:
            calls[a["lead_id"]] += 1
            if a.get("outcome") == "meeting_booked":
                booked.add(a["lead_id"])        # a call that booked a meeting counts as a meeting
    job_credits, job_leads = {}, defaultdict(int)
    for j in store.read("harvest_jobs"):
        job_credits[j.get("id")] = float(j.get("credits_used") or 0)
    for l in leads:
        for jid in l.get("harvest_jobs") or []:
            job_leads[jid] += 1
    names = {c["id"]: c.get("name") or c["id"] for c in campaigns}
    rows = []
    for cid, group in by_campaign.items():
        if cid != NO_CAMPAIGN and cid not in names:
            names[cid] = f"Campaign {cid} (deleted)"
        marks = [{**m, "meeting": m["meeting"] or (l["id"] in booked)} for l, m in ((l, milestones(l)) for l in group)]
        n = {"leads": len(group), "emails": sum(emails[l["id"]] for l in group), "whatsapp": sum(whatsapps[l["id"]] for l in group),
             "calls": sum(calls[l["id"]] for l in group), "replied": sum(1 for m in marks if m["replied"]),
             "meetings": sum(1 for m in marks if m["meeting"]), "customers": sum(1 for m in marks if m["customer"])}
        credits = sum(job_credits.get(jid, 0) / max(1, job_leads[jid]) for l in group for jid in (l.get("harvest_jobs") or []))
        parts = {"emails": n["emails"] * u["email"], "whatsapp": n["whatsapp"] * u["whatsapp"], "calls": n["calls"] * u["call"],
                 "leads": n["leads"] * u["lead"], "places": credits * u["places_credit"], "fixed": float(cfg["fixed"].get(cid) or 0)}
        spend = round(sum(parts.values()), 2)
        rows.append({"campaign_id": cid, "name": "No campaign" if cid == NO_CAMPAIGN else names[cid], **n,
                     "places_credits": round(credits, 2), "spend": spend, "parts": {k: round(v, 2) for k, v in parts.items()},
                     "per_lead": _per(spend, n["leads"]), "per_reply": _per(spend, n["replied"]),
                     "per_meeting": _per(spend, n["meetings"]), "per_customer": _per(spend, n["customers"])})
    for c in campaigns:
        if c["id"] not in by_campaign:
            rows.append({"campaign_id": c["id"], "name": names[c["id"]], "leads": 0, "emails": 0, "whatsapp": 0, "calls": 0,
                         "replied": 0, "meetings": 0, "customers": 0, "places_credits": 0,
                         "spend": float(cfg["fixed"].get(c["id"]) or 0), "parts": {"fixed": float(cfg["fixed"].get(c["id"]) or 0)},
                         "per_lead": None, "per_reply": None, "per_meeting": None, "per_customer": None})
    rows.sort(key=lambda r: (r["campaign_id"] == NO_CAMPAIGN, -r["spend"], r["name"].lower()))
    tot = {k: sum(r[k] for r in rows) for k in ("leads", "emails", "whatsapp", "calls", "replied", "meetings", "customers", "spend")}
    tot.update(per_lead=_per(tot["spend"], tot["leads"]), per_reply=_per(tot["spend"], tot["replied"]),
               per_meeting=_per(tot["spend"], tot["meetings"]), per_customer=_per(tot["spend"], tot["customers"]))
    return {"config": cfg, "unit_labels": UNIT_LABELS, "rows": rows, "totals": tot,
            "configured": any(v for v in cfg["units"].values()) or any(v for v in cfg["fixed"].values())}
