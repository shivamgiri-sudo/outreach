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


NEED_TERMS = {
    "telecalling": ("telecalling", "call centre", "call center", "bpo", "contact centre", "contact center", "telesales", "outbound calling"),
    "collections": ("collection agency", "debt recovery", "loan recovery", "recovery services"),
    "customer_support": ("customer support", "customer care", "call centre", "bpo", "helpdesk", "customer service"),
    "lead_generation": ("lead generation", "appointment setting", "telemarketing"),
    "hiring": ("recruitment", "staffing", "hiring platform", "talent acquisition", "manpower"),
    "back_office": ("back office", "data entry", "bpo", "kpo"),
    "digital_marketing": ("digital marketing", "performance marketing", "seo agency", "social media marketing"),
}
MIN_OWN = 4                      # fewer than this from our own data: ask the connected search API to fill the list
MAX_OWN_PER_TERM = 15


def own_terms(profile: dict) -> list:
    """Words that mark a company as selling what this business sells: the needs it serves and its own offerings."""
    terms = []
    for need in profile.get("needs") or []:
        terms += NEED_TERMS.get(need.get("key"), ())
    for off in (profile.get("offerings") or [])[:5]:
        words = re.sub(r"[^\w\s&-]", " ", off.get("value", "")).lower().split()
        if 2 <= len(words) <= 4:
            terms.append(" ".join(words))
    return list(dict.fromkeys(t for t in terms if len(t) >= 3))[:12]


JOB_SITE = ("job", "career", "fresher", "naukri", "indeed", "shine.com", "monster", "foundit", "glassdoor", "ambitionbox", "workindia",
            "apna.co", "quikr", "olx", "linkedin", "recruit", "vacanc", "walkin", "capage")


def _clean_domain(value: str) -> str:
    return _host(value if "//" in str(value) else f"https://{value}") if value else ""


REGISTER_WORDS = {"call centre": ("call cent", "callcent"), "call center": ("call cent",), "bpo": ("bpo",), "kpo": ("kpo",),
                  "telecalling": ("telecall", "tele call", "teleservice", "telemarket"), "contact centre": ("contact cent",),
                  "contact center": ("contact cent",), "customer care": ("customer care",), "customer support": ("customer support", "customer service"),
                  "collection agency": ("collection", "recovery"), "debt recovery": ("recovery",), "recruitment": ("recruit", "staffing", "manpower"),
                  "staffing": ("staffing",), "back office": ("back office",), "data entry": ("data entry",),
                  "digital marketing": ("digital marketing",), "lead generation": ("lead gen",), "outsourcing": ("outsourc",)}


def _from_register(store, terms: list, own_name: str, city: str) -> list:
    """Active companies in the local MCA company register (data.gov.in) whose registered NAME carries the words of this
    business (call centre, BPO, teleservices ...). The free register has no websites or phone numbers, so these rows
    show the company, its CIN and where it is registered; a link can be found later."""
    try:
        from . import company_register
        repo = company_register.repo_for(store)
        if not repo.q1("SELECT cin FROM mca_companies LIMIT 1"):
            return []
        needles = list(dict.fromkeys(w for t in terms for w in REGISTER_WORDS.get(t, ()) if len(w) >= 3))[:8]
        if not needles:
            return []
        where = " OR ".join("LOWER(name) LIKE ?" for _ in needles)
        rows = repo.q(f"SELECT cin, name, status, state, address, incorporated FROM mca_companies WHERE ({where}) "
                      f"AND (status IS NULL OR LOWER(status) LIKE 'active%') LIMIT 400", [f"%{w}%" for w in needles])
    except Exception:  # noqa: BLE001 - no register, or it cannot be read: not a reason to fail the whole step
        return []
    out = []
    for r in rows:
        name = str(r.get("name") or "").strip()
        if not name or name.lower() == (own_name or "").lower():
            continue
        hits = sum(1 for w in needles if w in name.lower())
        near = bool(city) and city in f"{r.get('address') or ''} {r.get('state') or ''}".lower()
        out.append({"name": name[:80], "domain": "", "url": "", "cin": r.get("cin"),
                    "snippet": f"CIN {r.get('cin')} · {r.get('state') or ''}{(' · since ' + str(r['incorporated'])[:4]) if r.get('incorporated') else ''}".strip(" ·"),
                    "source": "MCA company register", "query": ", ".join(t for t in terms if any(w in name.lower() for w in REGISTER_WORDS.get(t, ())))[:60],
                    "_score": hits + (2 if near else 0)})
    out.sort(key=lambda r: (-r["_score"], r["name"].lower()))
    return [{k: v for k, v in r.items() if k != "_score"} for r in out]


def _from_own_data(store, profile: dict, leads: list, own: str, prospects_allowed: bool) -> list:
    """Companies we already hold (prospect database, harvested businesses, your leads) that describe themselves with the
    words of this business, best match first. Each company is scored by how many of the terms it matches, with a bonus
    for a match in its name and for being in the same city. Nothing leaves the server; no search service is used."""
    terms = own_terms(profile)
    if not terms:
        return []
    city = ((profile.get("locations") or [{}])[0].get("value") or "").lower()
    terms_set = set(terms)
    found = {}

    def add(name, domain, url, text, city_text, source, term):
        domain = _clean_domain(domain or url)
        generic = re.sub(r"\s+", " ", str(name or "").lower()).strip() in terms_set or len(str(name or "").strip()) < 3
        if not domain or domain == own or generic or any(n in domain for n in (*NOT_COMPANIES, *JOB_SITE)):
            return                                   # a company needs its own site; job boards and bare keywords are not competitors
        key = domain
        row = found.setdefault(key, {"name": (name or domain)[:80], "domain": domain, "url": url or (f"https://{domain}" if domain else ""),
                                     "snippet": str(text or "")[:200], "source": source, "terms": set(), "score": 0.0})
        if term not in row["terms"]:
            row["terms"].add(term)
            row["score"] += 1
            if term in str(name).lower():
                row["score"] += 1                                    # the term is in the company's own name
            if city and city in str(city_text or "").lower():
                row["score"] += 0.5
        if source not in row["source"]:
            row["source"] += f", {source}"

    if prospects_allowed:
        try:
            from . import prospect_search
            for term in terms[:8]:
                for c in prospect_search.search_companies(store, {"q": term}, "relevance", 1, MAX_OWN_PER_TERM).get("results") or []:
                    add(c.get("name"), c.get("domain"), "", c.get("industry") or "", f"{c.get('hq_city') or ''} {c.get('hq_state') or ''}",
                        "your prospect database", term)
        except Exception:  # noqa: BLE001 - empty or unavailable prospect database
            pass
    try:
        for r in store.read("harvest_results"):                      # businesses a harvest found on maps / OpenStreetMap
            text = f"{r.get('name') or ''} {r.get('category') or ''}".lower()
            for term in terms:
                if term in text:
                    add(r.get("name"), r.get("domain"), r.get("website"), r.get("category"), r.get("address"), "harvested businesses", term)
    except Exception:  # noqa: BLE001
        pass
    for l in leads:
        text = f"{l.get('company') or ''} {l.get('sector') or ''} {l.get('category') or ''} {l.get('industry') or ''}".lower()
        for term in terms:
            if term in text:
                add(l.get("company"), l.get("domain"), l.get("website"), l.get("sector") or l.get("category"), l.get("city"), "your leads", term)
    ranked = sorted(found.values(), key=lambda r: (-r["score"], r["name"].lower()))
    return [{"name": r["name"], "domain": r["domain"], "url": r["url"], "snippet": r["snippet"], "source": r["source"].lstrip(", "),
             "query": ", ".join(sorted(r["terms"])[:3])} for r in ranked[:MAX_COMPETITORS]]


def find(store, profile: dict, leads: list, prospects_allowed: bool, transports: dict = None, allow_search: bool = True) -> dict:
    """Own data first; when that gives fewer than MIN_OWN companies the connected search API (Brave) fills the list up."""
    phrases = buyer_phrases(profile)
    own = _host(profile.get("website") or "")
    rows = _from_own_data(store, profile, leads, own, prospects_allowed)
    city = ((profile.get("locations") or [{}])[0].get("value") or "").lower()
    register = _from_register(store, own_terms(profile), profile.get("name") or "", city)
    have = {r["name"].lower() for r in rows}
    rows = [*rows, *[r for r in register if r["name"].lower() not in have]][:MAX_COMPETITORS]
    source, note = ("your own data" if rows else ""), ""
    found = {"rows": [], "source": "", "queries": [], "errors": []}
    if len(rows) < MIN_OWN and phrases and allow_search:
        found = _from_search(store, phrases, own, transports)
        have = {r["domain"] for r in rows}
        rows = [*rows, *[r for r in found["rows"] if r["domain"] not in have]][:MAX_COMPETITORS]
        if found["rows"]:
            source = f"{source} + {found['source']}" if source else found["source"]
    if not rows:
        note = ("No competitors found. Nothing in your own data matches these words" +
                (" and the search gave no company sites. " if found["queries"] else
                 ", and no search API is connected (connect Brave Search under Data sources to look further). ") +
                "You can type the ones you know.")
    elif source == "your own data" and len(rows) < MIN_OWN:
        note = "Only a few companies in your own data match; connect Brave Search under Data sources to look further."
    return {"buyer_phrases": phrases, "competitors": rows, "source": source, "queries": found["queries"],
            "errors": found["errors"], "note": note, "terms": own_terms(profile)}
