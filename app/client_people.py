"""Find clients, step 5: the decision makers we already know at each picked company, from lawful sources only.

Per lead: its own contact (name, title), the extra people saved on it (lead["people"], added by a person or the company's
own site through app/site_people.py), and people of the same company domain in the prospect database (Apollo and other
connected providers, company websites), the hidden ones redacted (app/prospect_access) and only for logins that may
read that database. When none is known the company is listed with "unknown" (never a guessed name). LinkedIn is never read.
"""
from typing import Optional

MAX_COMPANIES = 100
MAX_PEOPLE = 5
SENIOR = ("founder", "owner", "ceo", "director", "head", "chief", "president", "partner", "vp", "vice president", "manager", "gm")


def _rank(title: str, wanted: list) -> int:
    t = (title or "").lower()
    if any(w.split()[0].lower() in t for w in wanted or []):
        return 0
    return 1 if any(s in t for s in SENIOR) else 2


def _prospects(store, user, domain: str) -> list:
    if not domain:
        return []
    try:
        from . import prospect_access, prospect_db
        found = prospect_db.get_company(store, domain)
    except Exception:  # noqa: BLE001 - empty or unavailable prospect database
        return []
    if not found:
        return []
    people = prospect_access.apply(store, user, found.get("people") or [])
    return [{"name": p.get("full_name") or "", "title": p.get("title") or "", "email": bool(p.get("email")),
             "source": "prospect database (" + ", ".join(p.get("sources") or ["provider"]) + ")", "person_id": p.get("id"),
             "country": p.get("country") or ""} for p in people if p.get("full_name") and not p.get("suppressed")]


def decision_makers(store, user, leads: list, lead_ids: list, titles: Optional[list], prospects_allowed: bool) -> dict:
    by_id = {l["id"]: l for l in leads}
    rows = []
    for lid in list(dict.fromkeys(lead_ids or []))[:MAX_COMPANIES]:
        lead = by_id.get(lid)
        if lead is None:
            continue
        people = []
        if lead.get("contact_name"):
            people.append({"name": lead["contact_name"], "title": lead.get("title") or "", "email": bool(lead.get("email")),
                           "source": f"lead record ({lead.get('source') or 'import'})", "country": lead.get("country") or ""})
        for p in lead.get("people") or []:
            if isinstance(p, dict) and p.get("name"):
                people.append({"name": p["name"], "title": p.get("title") or "", "email": bool(p.get("email")),
                               "source": p.get("source") or "saved on the lead", "country": lead.get("country") or ""})
        if prospects_allowed:
            people += _prospects(store, user, lead.get("domain") or "")
        seen, unique = set(), []
        for p in sorted(people, key=lambda p: _rank(p["title"], titles)):
            key = p["name"].strip().lower()
            if key not in seen:
                seen.add(key)
                unique.append(p)
        rows.append({"lead_id": lid, "company": lead.get("company") or lead.get("domain") or "", "country": lead.get("country") or "",
                     "people": unique[:MAX_PEOPLE], "known": bool(unique)})
    return {"companies": rows, "with_people": sum(1 for r in rows if r["known"]), "unknown": sum(1 for r in rows if not r["known"])}
