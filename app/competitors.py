"""Find clients, step 2: how buyers search for what you sell, and who else sells it.

"How buyers search": short search phrases built from the business profile (the kind of work, its offerings, its city).
Competitors, from lawful sources only, in this order:
  1. an official web-search API the owner connected (Brave Search, or Google Programmable Search for older projects;
     app/sources): up to MAX_QUERIES queries of those phrases; results on social sites, job boards and directories are
     dropped (app/sources/search_common.clean_results) and a result is only kept as a link to a company's own site;
  2. otherwise the companies already in our data (prospect database, leads) that describe themselves with the same words.
When neither finds anything the answer says so; nothing is guessed. Search result text is shown, never followed.
"""
import re
from urllib.parse import urlparse

from . import client_vocab as V

MAX_QUERIES = 2
MAX_COMPETITORS = 8
SEARCH_SOURCES = ("brave_search", "google_cse")
NOT_COMPANIES = ("youtube.com", "facebook.com", "instagram.com", "twitter.com", "x.com", "quora.com", "reddit.com", "medium.com",
                 "sulekha.com", "tradeindia.com", "clutch.co", "goodfirms.co", "g2.com", "capterra", "crunchbase.com", "zaubacorp.com",
                 "tofler.in", "economictimes", "timesofindia", "hindustantimes", "ndtv.com", "moneycontrol.com", "wikipedia")
NEED_PHRASES = {
    "telecalling": ("telecalling services", "outbound call centre services", "telesales outsourcing"),
    "collections": ("collection agency services", "debt recovery agency"),
    "customer_support": ("customer support outsourcing", "inbound call centre services"),
    "lead_generation": ("lead generation company", "appointment setting services"),
    "hiring": ("recruitment software", "candidate screening platform", "hiring platform"),
    "back_office": ("back office outsourcing", "data entry services"),
    "digital_marketing": ("digital marketing agency", "performance marketing agency"),
}


def buyer_phrases(profile: dict) -> list:
    """Up to 6 short phrases a buyer might type into a search engine to find a business like this one."""
    city = (profile.get("locations") or [{}])[0].get("value", "")
    out = []
    for need in profile.get("needs") or []:
        out += list(NEED_PHRASES.get(need.get("key"), ()))[:2]
    for off in profile.get("offerings") or []:
        words = re.sub(r"[^\w\s&-]", " ", off.get("value", "")).split()
        if 2 <= len(words) <= 5:
            out.append(" ".join(words).lower())
    out = list(dict.fromkeys(out))[:4]
    if city:
        out += [f"{p} {city}" for p in out[:2]]
    return out[:6]


def _host(url: str) -> str:
    return (urlparse(url).hostname or "").lower().removeprefix("www.")


def _from_search(store, phrases: list, own: str, transports: dict) -> dict:
    from .sources import registry
    from .sources.search_common import clean_results
    saved = store.read("integrations")
    for sid in SEARCH_SOURCES:
        spec = registry.get(sid)
        if spec is None:
            continue
        conn = registry.connection(spec, saved)
        if not conn["connected"]:
            continue
        mod = __import__(f"app.sources.{sid}", fromlist=["search"])
        ctx = registry.make_ctx(store, transports or {}, 10).bind(spec, conn["values"])
        rows, seen, used, errors = [], {own}, [], []
        for q in phrases[:MAX_QUERIES]:
            try:
                results = ctx.cached(f"competitors:{q}", lambda q=q: clean_results(mod.search(ctx, q, 15)), cost=1)
            except Exception as exc:  # noqa: BLE001 - a refused key or quota: say so, keep going
                errors.append(f"{spec.title}: {str(exc)[:120]}")
                continue
            used.append(q)
            for r in results:
                host = _host(r["url"])
                if not host or host in seen or any(n in host for n in NOT_COMPANIES):
                    continue
                seen.add(host)
                name = re.split(r"\s[-|–:]\s", r["title"])[0].strip()[:80] or host
                rows.append({"name": name, "domain": host, "url": r["url"], "snippet": r["snippet"][:200], "source": spec.title, "query": q})
        try:
            ctx.cache.flush()
        except Exception:  # noqa: BLE001
            pass
        return {"rows": rows[:MAX_COMPETITORS], "source": spec.title, "queries": used, "errors": errors}
    return {"rows": [], "source": "", "queries": [], "errors": []}


def _from_own_data(store, profile: dict, leads: list, own: str, prospects_allowed: bool) -> list:
    words = [w for n in profile.get("needs") or [] for w in V.NEEDS.get(n.get("key"), ("", ()))[1] if len(w) >= 6][:8]
    if not words:
        return []
    rows, seen = [], {own}
    if prospects_allowed:
        try:
            from . import prospect_search
            res = prospect_search.search_companies(store, {"keywords": words}, "relevance", 1, 20)
            for c in res.get("results") or []:
                if c.get("domain") and c["domain"] not in seen:
                    seen.add(c["domain"])
                    rows.append({"name": c.get("name") or c["domain"], "domain": c["domain"], "url": f"https://{c['domain']}",
                                 "snippet": c.get("industry") or "", "source": "your prospect database", "query": ", ".join(words[:3])})
        except Exception:  # noqa: BLE001 - empty or unavailable prospect database
            pass
    for l in leads:
        text = f" {l.get('sector') or ''} {l.get('category') or ''} {l.get('company') or ''} ".lower()
        dom = l.get("domain") or ""
        if dom and dom not in seen and any(w in text for w in words):
            seen.add(dom)
            rows.append({"name": l.get("company") or dom, "domain": dom, "url": l.get("website") or f"https://{dom}",
                         "snippet": l.get("sector") or "", "source": "your leads", "query": ", ".join(words[:3])})
    return rows[:MAX_COMPETITORS]


def find(store, profile: dict, leads: list, prospects_allowed: bool, transports: dict = None, allow_search: bool = True) -> dict:
    phrases = buyer_phrases(profile)
    own = _host(profile.get("website") or "")
    found = _from_search(store, phrases, own, transports) if phrases and allow_search else {"rows": [], "source": "", "queries": [], "errors": []}
    rows, source, note = found["rows"], found["source"], ""
    if not rows:
        rows = _from_own_data(store, profile, leads, own, prospects_allowed)
        source = "your own data" if rows else ""
    if not rows:
        note = ("No competitors found. " + ("The search gave no company sites. " if found["queries"] else
                "No search API is connected: connect Brave Search under Data sources to look them up. ") +
                "You can type the ones you know.")
    elif source == "your own data":
        note = "No search API is connected, so these come from companies already in your data that use the same words."
    return {"buyer_phrases": phrases, "competitors": rows, "source": source, "queries": found["queries"],
            "errors": found["errors"], "note": note}
