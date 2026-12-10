"""Find clients, step 2: search what we already have for the filters, score each match 0-100 and say why.

Sources, all read-only here:
  * leads in the caller's scope (workspace and lead ownership: app/workspaces.filter_rows), including leads a lead harvest
    brought in (a harvest started from this page is a normal job in app/harvest.py; its leads show up here once found);
  * people in the prospect database (app/prospect_search.search_people), only for logins that may read it (not a login
    limited to some workspaces, not a client account), and never their hidden contacts (app/prospect_access).
A harvest plan (keywords x places, ready for POST /api/harvest/jobs) is returned so the page can start one in one click.

The fit score only uses facts already stored on the lead / prospect; every point has a plain reason next to it.
"""
import re
from typing import Optional

from . import client_vocab as V

MAX_LEADS = 200
MAX_PROSPECTS = 50
MAX_HARVEST_KEYWORDS = 3
MAX_HARVEST_PLACES = 10
CLOSED_STAGES = ("unsubscribed", "disqualified", "lost", "won", "customer")
EARLY_STAGES = ("new", "verified", "enriched", "")


def _text(*values) -> str:
    return " " + " ".join(str(v or "") for v in values).lower() + " "


def _has_word(text: str, word: str) -> bool:
    """Word-start match, so 'tech' matches 'technologies' but 'bank' does not match 'riverbank-ish' midword."""
    return re.search(r"(?<![a-z0-9])" + re.escape(word.lower()), text) is not None


def _industry_hit(text: str, keys: list) -> Optional[tuple]:
    for key in keys:
        label, typed, _h, lead_words = V.INDUSTRIES[key]
        for word in (*lead_words, *typed):
            if len(word) >= 3 and _has_word(text, word):
                return key, word
    return None


def _lead_industry_text(lead: dict) -> str:
    custom = lead.get("custom") or {}
    return _text(lead.get("sector"), lead.get("category"), lead.get("industry"), custom.get("industry"), lead.get("company"),
                 " ".join(lead.get("tags") or []), lead.get("source_url") if "osm" in str(lead.get("source") or "") else "")


def _place_hit(lead_places: str, locations: list) -> Optional[str]:
    for loc in locations:
        if loc["kind"] == "country":
            return loc["text"]
        if _has_word(lead_places, loc["text"]) or (loc["kind"] == "pin" and loc["text"] in lead_places):
            return loc["text"]
        for alias, city in V.CITY_ALIASES.items():
            if city == loc["text"] and _has_word(lead_places, alias):
                return loc["text"]
    return None


def _need_signal(lead: dict, need: str) -> str:
    """A fact on the lead that hints at the need (open roles for hiring; calling / support roles for those needs)."""
    roles = _text(lead.get("role"), lead.get("open_role"), " ".join(str(r) for r in (lead.get("roles") or [])),
                  (lead.get("hiring") or {}).get("titles") if isinstance(lead.get("hiring"), dict) else "")
    open_roles = lead.get("open_roles") or 0
    if need == "hiring" and open_roles:
        return f"{open_roles} open roles on record"
    words = {"telecalling": ("telecall", "tele call", "telesales", "calling", "inside sales", "call centre", "call center", "bpo"),
             "customer_support": ("customer support", "customer care", "customer service", "helpdesk", "chat support"),
             "collections": ("collection", "recovery"), "back_office": ("back office", "data entry", "kyc")}.get(need, ())
    hit = next((w for w in words if w in roles), None)
    return f"hiring for {hit} roles" if hit else ""


def _size_check(size_value, size: dict) -> tuple:
    try:
        n = int(size_value or 0)
    except (TypeError, ValueError):
        n = 0
    if not n or (size.get("min") is None and size.get("max") is None):
        return 0, ""
    if (size.get("min") is not None and n < size["min"]) or (size.get("max") is not None and n > size["max"]):
        return -10, f"Size {n} is outside the range asked for"
    return 10, f"Size {n} fits"


def score_lead(lead: dict, f: dict) -> Optional[dict]:
    """{score, reasons, excluded?} for one lead, or None when it does not match the request at all."""
    ind_text = _lead_industry_text(lead)
    if f["exclude_industries"] and _industry_hit(ind_text, f["exclude_industries"]):
        return {"excluded": "industry you asked to leave out"}
    stage = lead.get("stage") or ""
    reasons, score = [], 0
    if f["industries"]:
        hit = _industry_hit(ind_text, f["industries"])
        if not hit:
            return None
        score += 35
        reasons.append(f"Industry: {V.INDUSTRIES[hit[0]][0]} (matched '{hit[1]}')")
    elif f["keywords"]:
        words = [w for w in f["keywords"] if _has_word(ind_text + _text(lead.get("notes"), lead.get("title")), w)]
        if not words:
            return None
        score += 25
        reasons.append(f"Matches: {', '.join(words)}")
    places = _text(lead.get("city"), lead.get("state"), lead.get("pin"), lead.get("address"), lead.get("location"))
    if f["locations"]:
        place = _place_hit(places, f["locations"])
        if not place:
            return {"near_miss": True}
        score += 25
        reasons.append(f"Location: {place}")
    if stage in CLOSED_STAGES or lead.get("dnc") or lead.get("erased"):
        return {"excluded": "already a customer, closed, unsubscribed or do-not-contact"}
    if (sig := _need_signal(lead, f["need"])):
        score += 10
        reasons.append(f"Need signal: {sig}")
    pts, why = _size_check(lead.get("company_size"), f["size"])
    score += pts
    if why:
        reasons.append(why)
    email_ok = bool(lead.get("email")) and (lead.get("email_check") or {}).get("status") != "invalid"
    if f["require"]["email"] and not email_ok:
        return {"excluded": "no usable email (you asked for email)"}
    if f["require"]["phone"] and not lead.get("phone"):
        return {"excluded": "no phone (you asked for phone)"}
    if email_ok:
        score += 10 + (5 if (lead.get("email_check") or {}).get("status") == "valid" else 0)
        reasons.append("Has email" + (" (mailbox checked)" if (lead.get("email_check") or {}).get("status") == "valid" else ""))
    if lead.get("phone"):
        score += 5
        reasons.append("Has phone")
    if not email_ok and not lead.get("phone"):
        reasons.append("No email or phone yet: enrich before outreach")
    if lead.get("website") or lead.get("domain"):
        score += 5
    title = _text(lead.get("title"))
    if lead.get("contact_name") and any(_has_word(title, t.split()[0]) for t in f["titles"]):
        score += 5
        reasons.append(f"Contact is a {lead.get('title')}")
    if stage not in EARLY_STAGES:
        score -= 10
        reasons.append(f"Already in outreach (stage: {stage})")
    return {"score": max(0, min(100, score)), "reasons": reasons}


def _lead_row(lead: dict, fit: dict) -> dict:
    return {"kind": "lead", "id": lead["id"], "company": lead.get("company") or lead.get("domain") or "",
            "contact": lead.get("contact_name") or "", "title": lead.get("title") or "", "city": lead.get("city") or "",
            "sector": lead.get("sector") or lead.get("category") or "", "email": bool(lead.get("email")), "phone": bool(lead.get("phone")),
            "website": lead.get("website") or lead.get("domain") or "", "stage": lead.get("stage") or "",
            "size": lead.get("company_size") or None,
            "campaign_id": lead.get("campaign_id") or "", "score": fit["score"], "reasons": fit["reasons"]}


def search_leads(leads: list, f: dict) -> dict:
    rows, near, excluded = [], 0, {}
    harvest_id = f.get("harvest_id") or ""
    if not (f["industries"] or f["keywords"] or f["locations"] or harvest_id):
        return {"rows": [], "matched": 0, "near_misses": 0, "excluded": []}
    for lead in leads:
        if harvest_id and harvest_id not in (lead.get("harvest_jobs") or []):
            continue
        fit = score_lead(lead, f)
        if fit is None:
            continue
        if fit.get("near_miss"):
            near += 1
        elif fit.get("excluded"):
            excluded[fit["excluded"]] = excluded.get(fit["excluded"], 0) + 1
        else:
            rows.append(_lead_row(lead, fit))
    rows.sort(key=lambda r: (-r["score"], r["company"].lower()))
    return {"rows": rows[:MAX_LEADS], "matched": len(rows), "near_misses": near,
            "excluded": [{"reason": k, "count": v} for k, v in sorted(excluded.items(), key=lambda kv: -kv[1])]}


def prospect_filters(f: dict) -> dict:
    words = [w for key in f["industries"] for w in V.INDUSTRIES[key][3][:6]] or f["keywords"]
    cities = [l["text"] for l in f["locations"] if l["kind"] == "city"]
    states = [l["text"] for l in f["locations"] if l["kind"] == "state"]
    out = {"keywords": words[:20], "city": cities, "state": states, "not_in_crm": True}
    if f["size"]["min"] is not None:
        out["employees_min"] = f["size"]["min"]
    if f["size"]["max"] is not None:
        out["employees_max"] = f["size"]["max"]
    if f["require"]["email"]:
        out["has_email"] = True
    if f["require"]["phone"]:
        out["has_phone"] = True
    return out


def search_prospects(store, user, f: dict) -> dict:
    if not f["industries"] and not f["keywords"]:
        return {"rows": [], "matched": 0}
    from . import prospect_access, prospect_search
    try:
        res = prospect_search.search_people(store, prospect_filters(f), "relevance", 1, MAX_PROSPECTS)
    except Exception:  # noqa: BLE001 - an empty or unavailable prospect database must not break the search
        return {"rows": [], "matched": 0}
    people = prospect_access.apply(store, user, res.get("results") or [])
    rows = []
    for p in people:
        if p.get("suppressed"):
            continue
        co = p.get("company") or {}
        p = {**p, "c_industry": co.get("industry"), "c_name": co.get("name"), "c_hq_city": co.get("hq_city"), "company_name": co.get("name")}
        reasons, score = [], 30
        if f["industries"]:
            hit = _industry_hit(_text(p.get("c_industry"), p.get("company_name"), p.get("c_name")), f["industries"])
            reasons.append(f"Industry: {V.INDUSTRIES[hit[0]][0]} (matched '{hit[1]}')" if hit else "Company keywords match")
            score += 5 if hit else 0
        if f["locations"]:
            place = _place_hit(_text(p.get("city"), p.get("state"), p.get("c_hq_city")), f["locations"])
            if place:
                score += 25
                reasons.append(f"Location: {place}")
        if p.get("email"):
            score += 10 + (5 if p.get("email_status") == "verified" else 0)
            reasons.append("Has email" + (" (verified)" if p.get("email_status") == "verified" else ""))
        if p.get("has_phone"):
            score += 5
            reasons.append("Has phone")
        title = _text(p.get("title"))
        if any(_has_word(title, t.split()[0]) for t in f["titles"]):
            score += 10
            reasons.append(f"Decision maker: {p.get('title')}")
        rows.append({"kind": "prospect", "id": p.get("id"), "company": p.get("company_name") or p.get("c_name") or p.get("company_domain") or "",
                     "contact": p.get("full_name") or "", "title": p.get("title") or "", "city": p.get("city") or p.get("c_hq_city") or "",
                     "sector": p.get("c_industry") or "", "email": bool(p.get("email")), "phone": bool(p.get("has_phone")),
                     "website": p.get("company_domain") or "", "stage": "", "size": co.get("employees") or None, "score": min(100, score), "reasons": reasons})
    rows.sort(key=lambda r: -r["score"])
    return {"rows": rows, "matched": res.get("total", len(rows))}


def harvest_plan(f: dict) -> dict:
    """Keywords x places for a lead harvest, or why one cannot start yet."""
    keywords = [w for key in f["industries"] for w in V.INDUSTRIES[key][2]][:MAX_HARVEST_KEYWORDS] or f["keywords"][:MAX_HARVEST_KEYWORDS]
    places = [l["text"] for l in f["locations"] if l["kind"] in ("city", "pin")][:MAX_HARVEST_PLACES]
    if not keywords:
        return {"ready": False, "why": "Pick an industry (or type a word) to search the map for.", "keywords": [], "locations": places}
    if not places:
        return {"ready": False, "why": "Add a city or PIN code: a map search needs a place.", "keywords": keywords, "locations": []}
    return {"ready": True, "why": "", "keywords": keywords, "locations": places, "pairs": len(keywords) * len(places)}


def search(store, user, f: dict, leads: list, prospects_allowed: bool) -> dict:
    found = search_leads(leads, f)
    pros = search_prospects(store, user, f) if prospects_allowed else {"rows": [], "matched": 0, "skipped": True}
    known = {r["company"].lower() for r in found["rows"]}
    pros_rows = [r for r in pros["rows"] if r["company"].lower() not in known]
    return {"filters": f, "leads": found["rows"], "prospects": pros_rows,
            "counts": {"leads_scanned": len(leads), "leads_matched": found["matched"], "near_misses": found["near_misses"],
                       "excluded": found["excluded"], "prospects_matched": pros["matched"], "prospects_shown": len(pros_rows),
                       "prospects_skipped": bool(pros.get("skipped"))},
            "harvest": harvest_plan(f)}
