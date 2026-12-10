"""Find clients, step 3: up to six campaign ideas (segments), each with a one-line pitch, the likely pain, three criteria,
how many companies in our data match and example companies.

Counts and examples are computed from real data only (leads in the caller's scope, and the prospect database for logins
that may read it); with nothing to count the card says "unknown" instead of a number. The pain is written per kind of
work and labelled as a likely pain, not a claim about any one company.
"""
from . import client_finder, client_intent, client_vocab as V

MAX_CARDS = 6
PAINS = {
    "telecalling": "Enquiries go cold because nobody calls them back fast enough.",
    "collections": "Overdue accounts pile up faster than the team can call them.",
    "customer_support": "Customer calls and messages wait too long for an answer.",
    "lead_generation": "Not enough new enquiries to keep the sales team busy.",
    "hiring": "Too many applicants to screen, and good candidates drop out while they wait.",
    "back_office": "Document and data work slows the core team down.",
    "digital_marketing": "Ad spend does not turn into enough enquiries.",
}
NEED_CRITERIA = {
    "telecalling": "Sells or serves many customers by phone",
    "collections": "Lends money or bills customers monthly",
    "customer_support": "Gets a steady flow of customer queries",
    "lead_generation": "Sales team that needs more enquiries",
    "hiring": "Has open roles or hires in volume",
    "back_office": "Handles many documents or forms",
    "digital_marketing": "Wants more customers online",
}
DEFAULT_TARGETS = {"telecalling": ("bfsi", "ecommerce", "healthcare", "real_estate", "education", "insurance"),
                   "collections": ("bfsi", "insurance", "telecom", "education"),
                   "customer_support": ("ecommerce", "telecom", "bfsi", "healthcare", "travel"),
                   "lead_generation": ("real_estate", "education", "it_saas", "healthcare", "automotive"),
                   "hiring": ("staffing", "bpo", "it_saas", "retail", "education", "bfsi"),
                   "back_office": ("bfsi", "insurance", "healthcare", "logistics"),
                   "digital_marketing": ("local", "retail", "hospitality", "education", "real_estate")}
SHORT = {"bfsi": "NBFCs and lenders", "insurance": "insurance companies", "ecommerce": "online brands", "healthcare": "hospitals and clinics",
         "education": "schools, colleges and coaching institutes", "real_estate": "real estate developers", "logistics": "logistics companies",
         "manufacturing": "manufacturers", "it_saas": "software companies", "hospitality": "hotels and restaurants", "retail": "retail chains",
         "telecom": "telecom and broadband companies", "automotive": "vehicle dealers", "travel": "travel agencies",
         "professional": "CA firms and consultants", "bpo": "BPOs and call centres", "staffing": "staffing agencies", "local": "local businesses"}
BENEFIT = {"telecalling": "every enquiry gets a quick call back", "collections": "overdue accounts get called on time",
           "customer_support": "customers get answers faster", "lead_generation": "the sales team gets more enquiries",
           "hiring": "applicants are screened faster and interviews go to the best", "back_office": "paperwork stops slowing the team",
           "digital_marketing": "ad spend turns into enquiries"}
INDUSTRY_PAIN = {
    ("hiring", "staffing"): "Clients want shortlists in days while recruiters wade through hundreds of CVs.",
    ("hiring", "bpo"): "Attrition means hiring agents every month, and screening calls eat the team's day.",
    ("hiring", "retail"): "Store staff turn over fast and every outlet is always hiring.",
    ("hiring", "education"): "Placement drives and admissions bring hundreds of candidates at once.",
    ("hiring", "it_saas"): "Founders spend hours screening for their first sales and tech hires.",
    ("hiring", "bfsi"): "Field sales and collections roles need hiring all year round.",
    ("telecalling", "bfsi"): "Loan enquiries go cold when nobody calls back within the hour.",
    ("telecalling", "ecommerce"): "Cash-on-delivery confirmations and abandoned carts need calls every day.",
    ("telecalling", "healthcare"): "Appointment enquiries and reminders need calls the front desk cannot make.",
    ("telecalling", "real_estate"): "Site-visit leads from ads go cold within hours.",
    ("telecalling", "education"): "Admission enquiries peak for a few weeks and each needs a quick call.",
    ("telecalling", "insurance"): "Renewals and new leads slip without regular calls.",
}
FALLBACK_TARGETS = ("bfsi", "ecommerce", "healthcare", "education", "real_estate", "logistics")


def picks(profile: dict) -> list:
    """[(industry key, why, source page)] — industries the site names first, then the usual buyers of its kind of work."""
    need = (profile.get("needs") or [{}])[0].get("key", "")
    out = [(i["key"], f"Your site mentions '{i['value']}'", i.get("source", "")) for i in profile.get("industries") or []
           if i.get("key") in V.INDUSTRIES][:4]
    for key in DEFAULT_TARGETS.get(need, FALLBACK_TARGETS):
        if len(out) >= MAX_CARDS:
            break
        if key not in {p[0] for p in out}:
            out.append((key, "Suggested: often buys " + V.NEEDS[need][0].lower() if need else "Suggested: a common buyer group", ""))
    return out[:MAX_CARDS]


def card(key: str, why: str, source: str, profile: dict, need: str, place: str) -> dict:
    label = V.INDUSTRIES[key][0]
    query = V.INDUSTRIES[key][1][0] + (f" in {place}" if place else "") + (f" that need {V.NEEDS[need][1][0]}" if need else "")
    f = client_intent.parse(query)
    name = profile.get("name") or "We"
    short = SHORT.get(key, label)
    pitch = f"{name} for {short}: {BENEFIT[need]}." if need in BENEFIT else f"{name} for {short}."
    criteria = [f"Industry: {label}", f"Location: {place}" if place else "Location: anywhere (add a city to narrow it)",
                NEED_CRITERIA.get(need, "Can be reached by e-mail or phone")]
    return {"key": key, "title": label + (f" in {place}" if place else ""), "query": query, "filters": f, "why": why,
            "source": source, "suggested": not source, "pitch": pitch, "pain": INDUSTRY_PAIN.get((need, key)) or PAINS.get(need, "Growth depends on reaching more of the right customers."),
            "pain_is_likely": True, "criteria": criteria}


def cards(store, user, profile: dict, leads: list, prospects_allowed: bool, extra: list = ()) -> dict:
    need = (profile.get("needs") or [{}])[0].get("key", "")
    place = (profile.get("locations") or [{}])[0].get("value", "")
    out = []
    for key, why, source in picks(profile):
        c = card(key, why, source, profile, need, place)
        found = client_finder.search_leads(leads, c["filters"])
        pros = client_finder.search_prospects(store, user, c["filters"]) if prospects_allowed else {"rows": [], "matched": 0}
        known = found["matched"] + (pros["matched"] or 0)
        c["count"] = known if known else None
        c["count_note"] = (f"{found['matched']} in your leads" + (f", {pros['matched']} in the prospect database" if pros["matched"] else "")
                           if known else "unknown: nothing in your data yet (start a harvest to count)")
        c["share"] = round(100 * found["matched"] / len(leads), 1) if leads and found["matched"] else None
        c["examples"] = [r["company"] for r in (found["rows"] + pros["rows"])[:3] if r.get("company")]
        out.append(c)
    return {"cards": out, "leads_in_data": len(leads), "need": need, "place": place}
