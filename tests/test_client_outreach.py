"""First-e-mail drafts from real facts, the approval queue and its sending guards, warm leads across channels, cost per
result, roles and workspace isolation, and the whole journey for every kind of company."""
import pytest
from fastapi.testclient import TestClient

from app import client_drafts
from app.main import create_app

from .test_find_clients import LEADS_CSV, make, search

PROFILE = {"name": "CallPro", "website": "https://callpro.in", "summary": ["CallPro runs outbound telecalling teams for growing companies."],
           "offerings": ["Outbound telecalling", "Inbound customer support"], "proof_points": ["Since 2012 we have handled 40 million calls."],
           "needs": [{"key": "telecalling"}], "locations": [{"value": "Noida"}]}


def ids_of(c, *companies):
    by = {l["company"]: l["id"] for l in c.get("/api/leads").json()}
    return [by[x] for x in companies]


def setup(c):
    c.put("/api/find-clients/profile", json={"profile": PROFILE})


# ---------- drafts ----------
def test_rule_draft_uses_only_real_facts(tmp_path):
    c = make(tmp_path)
    setup(c)
    lid = ids_of(c, "Shree Finance")[0]
    r = c.post("/api/client-drafts/generate", json={"lead_ids": [lid], "need": "telecalling"}).json()
    d = r["drafts"][0]
    assert r["created"] == 1 and d["status"] == "draft" and d["source"] == "rules"
    assert d["body"].startswith("Hi Amit") and "Shree Finance is hiring for the Telecaller role." in d["body"]
    assert "CallPro runs outbound telecalling teams for growing companies." in d["body"] and "40 million calls" in d["body"]
    assert "What we offer: Outbound telecalling and Inbound customer support." in d["body"] and "if customer calls keeps your team busy" in d["body"]
    assert {f["key"] for f in d["facts"]} >= {"company", "city", "sector", "hiring"}
    assert d["subject"] == "Shree Finance: a quick question about customer calls"


def test_opener_falls_back_through_facts():
    facts = client_drafts.lead_facts({"company": "Glow", "city": "Jaipur", "sector": "Beauty salon", "source": "x"})
    assert client_drafts.opener(facts)[0] == "I came across Glow while looking at beauty salon businesses in Jaipur."
    facts = client_drafts.lead_facts({"company": "Glow", "rating": 4.6, "reviews_count": 120, "maps_url": "https://maps"})
    assert "4.6 rating from 120 reviews" in client_drafts.opener(facts)[0]
    assert client_drafts.opener(client_drafts.lead_facts({"company": "Glow"}))[0] == "I came across Glow."


def test_skips_no_email_closed_and_existing(tmp_path):
    c = make(tmp_path)
    store = c.app.state.store
    lid, other = ids_of(c, "Glow Salon", "Kart Bazaar")
    store.update_lead(lid, lambda l: {**l, "email": None})
    c.post(f"/api/leads/{other}/stage", json={"stage": "unsubscribed"})
    r = c.post("/api/client-drafts/generate", json={"lead_ids": [lid, other, "nope"]}).json()
    assert r["created"] == 0 and {s["reason"] for s in r["skipped"]} == {"no email address yet", "closed, unsubscribed or do-not-contact", "not found"}
    third = ids_of(c, "CodeNest")[0]
    c.post("/api/client-drafts/generate", json={"lead_ids": [third]})
    assert c.post("/api/client-drafts/generate", json={"lead_ids": [third]}).json()["skipped"][0]["reason"] == "already has a draft waiting"
    assert c.post("/api/client-drafts/generate", json={"lead_ids": [third], "replace": True}).json()["created"] == 1
    assert c.get("/api/client-drafts").json()["counts"]["draft"] == 1


def test_ai_draft_is_dropped_when_it_invents_a_number(tmp_path):
    c = make(tmp_path, ai='{"subject": "Hello Shree", "body": "Hi Amit, we helped 300 NBFCs cut costs by 45%. Talk? Regards"}')
    c.put("/api/integrations/llm", json={"mode": "api", "values": {"provider": "anthropic", "api_key": "k"}})
    setup(c)
    d = c.post("/api/client-drafts/generate", json={"lead_ids": ids_of(c, "Shree Finance")}).json()["drafts"][0]
    assert d["source"] == "rules" and "dropped" in d["note"] and "300" not in d["body"]


def test_ai_draft_kept_when_it_sticks_to_facts(tmp_path):
    body = "Hi Amit,\n\nI saw that Shree Finance is hiring for Telecaller. CallPro runs outbound telecalling teams. Since 2012 we have handled 40 million calls. Worth a chat?\n\nRegards"
    c = make(tmp_path, ai='{"subject": "Telecalling for Shree Finance", "body": ' + __import__("json").dumps(body) + '}')
    c.put("/api/integrations/llm", json={"mode": "api", "values": {"provider": "anthropic", "api_key": "k"}})
    setup(c)
    d = c.post("/api/client-drafts/generate", json={"lead_ids": ids_of(c, "Shree Finance")}).json()["drafts"][0]
    assert d["source"] == "ai" and d["body"] == body


def test_edit_review_and_send_in_practice_mode(tmp_path):
    c = make(tmp_path)
    setup(c)
    a, b = ids_of(c, "Shree Finance", "Noida Loans")
    drafts = c.post("/api/client-drafts/generate", json={"lead_ids": [a, b]}).json()["drafts"]
    d1, d2 = drafts[0]["id"], drafts[1]["id"]
    r = c.post("/api/client-drafts/send", json={"ids": [d1]}).json()
    assert r["results"][0]["reason"] == "approve it first"
    assert c.post("/api/client-drafts/review", json={"ids": [d1, d2], "action": "approve"}).json()["changed"] == 2
    c.put(f"/api/client-drafts/{d2}", json={"subject": "Edited", "body": "Hi Ravi,\n\nShort note.\n\nRegards"})
    rows = {x["id"]: x for x in c.get("/api/client-drafts?status=all").json()["drafts"]}
    assert rows[d2]["status"] == "draft" and rows[d2]["edited"]          # an edit needs approval again
    r = c.post("/api/client-drafts/send", json={"ids": [d1, d2]}).json()
    assert r["mode"] == "practice" and r["practice"] == 1 and r["sent"] == 0
    out = c.get("/api/outbox").json()
    assert len(out) == 1 and out[0]["status"] == "dry_run" and "Unsubscribe" in out[0]["body"]
    assert c.get("/api/settings").json()["live_sending"] is False                # sending settings untouched
    assert c.put(f"/api/client-drafts/{d1}", json={"subject": "x", "body": "y"}).status_code == 200   # practice row may be edited
    assert c.put("/api/client-drafts/nope", json={"subject": "x", "body": "y"}).status_code == 404
    assert c.put(f"/api/client-drafts/{d1}", json={"subject": "", "body": "y"}).status_code == 400


def test_send_guards_domain_per_day_unsubscribed_and_per_click_cap(tmp_path):
    c = make(tmp_path)
    store = c.app.state.store
    csv = "company,contact_name,email,city,sector\n" + "".join(f"Fin{i},P{i},p{i}@fin{i}.in,Noida,NBFC\n" for i in range(8)) + \
          "Fin0 Two,Q,q@fin0.in,Noida,NBFC\n"
    c.post("/api/leads/import", json={"csv": csv, "source": "apollo"})
    ids = [l["id"] for l in c.get("/api/leads").json() if l["company"].startswith("Fin")]
    drafts = c.post("/api/client-drafts/generate", json={"lead_ids": ids}).json()["drafts"]
    did = [d["id"] for d in drafts]
    c.post("/api/client-drafts/review", json={"ids": did, "action": "approve"})
    unsub = next(d for d in drafts if d["company"] == "Fin3")
    c.post(f"/api/leads/{unsub['lead_id']}/stage", json={"stage": "unsubscribed"})
    store.update("settings", lambda s: {**s, "per_run_cap": 3})
    r = c.post("/api/client-drafts/send", json={"ids": did}).json()
    assert r["practice"] == 3 and r["waiting"] >= 1
    r2 = c.post("/api/client-drafts/send", json={"ids": did}).json()
    r3 = c.post("/api/client-drafts/send", json={"ids": did}).json()
    reasons = [x.get("reason", "") for x in r2["results"] + r3["results"]]
    assert any("one e-mail per company per day: fin0.in" in x for x in reasons), reasons
    assert any("may not be emailed" in x for x in reasons), reasons
    assert len([m for m in store.read("outbox")]) == 7          # 9 drafts: one unsubscribed, one second address at fin0.in


def test_platform_stop_switch_blocks_sending(tmp_path):
    c = make(tmp_path)
    from app import platform_controls
    store = c.app.state.store
    d = c.post("/api/client-drafts/generate", json={"lead_ids": ids_of(c, "CodeNest")}).json()["drafts"][0]
    c.post("/api/client-drafts/review", json={"ids": [d["id"]], "action": "approve"})
    platform_controls.set_stop(store, True, "test", "audit")
    assert c.post("/api/client-drafts/send", json={"ids": [d["id"]]}).status_code == 409


# ---------- warm leads ----------
def test_warm_leads_from_email_whatsapp_and_calls(tmp_path):
    c = make(tmp_path)
    store = c.app.state.store
    a, b, w, n = ids_of(c, "Shree Finance", "Pune Care Hospital", "Kart Bazaar", "CodeNest")
    c.post(f"/api/leads/{a}/reply", json={"text": "Yes interested, please call me tomorrow"})
    c.post(f"/api/leads/{b}/activity", json={"type": "call", "outcome": "meeting_booked", "notes": "Demo Friday"})
    from app.inbound import apply_reply
    apply_reply(store, w, "Haan, details bhejo", "whatsapp", source="test")
    c.post(f"/api/leads/{n}/reply", json={"text": "Not interested, remove me"})
    r = c.get("/api/warm-leads").json()
    got = {x["company"]: x for x in r["leads"]}
    assert "Shree Finance" in got and "Pune Care Hospital" in got and "CodeNest" not in got
    assert got["Pune Care Hospital"]["channels"] == ["call", "meeting"] or "call" in got["Pune Care Hospital"]["channels"]
    assert r["by_channel"].get("email") and r["leads"][0]["heat"] >= r["leads"][-1]["heat"]
    assert got["Kart Bazaar"]["channels"] == ["whatsapp"]
    only_calls = c.get("/api/warm-leads?channel=call").json()
    assert {x["company"] for x in only_calls["leads"]} == {"Pune Care Hospital"}


# ---------- cost per result ----------
def test_cost_per_result(tmp_path):
    c = make(tmp_path)
    camp = c.post("/api/campaigns", json={"name": "NBFC push"}).json()
    ids = ids_of(c, "Shree Finance", "Noida Loans")
    c.post("/api/find-clients/add", json={"lead_ids": ids, "campaign_id": camp["id"]})
    c.post(f"/api/leads/{ids[0]}/activity", json={"type": "call", "outcome": "meeting_booked"})
    c.post(f"/api/leads/{ids[1]}/activity", json={"type": "call", "outcome": "no_answer"})
    r = c.get("/api/campaign-costs").json()
    assert r["configured"] is False and next(x for x in r["rows"] if x["campaign_id"] == camp["id"])["per_lead"] is None
    r = c.put("/api/campaign-costs", json={"units": {"call": 50, "lead": 10}, "fixed": {camp["id"]: 1000}}).json()
    row = next(x for x in r["rows"] if x["campaign_id"] == camp["id"])
    assert row["calls"] == 2 and row["spend"] == 1120 and row["per_lead"] == 560 and row["per_meeting"] == 1120 and row["per_customer"] is None
    assert c.put("/api/campaign-costs", json={"units": {"call": -1}}).status_code == 400
    assert c.put("/api/campaign-costs", json={"units": {"call": "abc"}}).status_code == 400


# ---------- roles and workspaces ----------
def logged_in(tmp_path):
    c = TestClient(create_app(data_file=tmp_path / "a.json", admin_password="admin-pass-123"), client=("203.0.113.9", 50000))
    ho = {"Authorization": "Bearer " + c.post("/api/login", json={"password": "admin-pass-123"}).json()["token"]}
    c.post("/api/leads/import", json={"csv": LEADS_CSV, "source": "apollo"}, headers=ho)
    w = c.post("/api/workspaces", json={"name": "Client One"}, headers=ho).json()
    c.post("/api/users", json={"email": "raj@example.com", "name": "Raj", "role": "caller", "password": "long-password-1", "workspaces": [w["id"]]}, headers=ho)
    c.post("/api/users", json={"email": "cal@example.com", "name": "Cal", "role": "caller", "password": "long-password-1", "all_workspaces": True}, headers=ho)
    tok = lambda e: {"Authorization": "Bearer " + c.post("/api/login", json={"email": e, "password": "long-password-1"}).json()["token"]}
    return c, ho, tok("raj@example.com"), tok("cal@example.com"), w


def test_callers_draft_but_cannot_approve_send_or_set_costs(tmp_path):
    c, ho, hr, hc, w = logged_in(tmp_path)
    lid = next(l["id"] for l in c.get("/api/leads", headers=ho).json() if l["company"] == "CodeNest")
    d = c.post("/api/client-drafts/generate", json={"lead_ids": [lid]}, headers=hc).json()["drafts"][0]
    assert c.post("/api/client-drafts/review", json={"ids": [d["id"]], "action": "approve"}, headers=hc).status_code == 403
    assert c.post("/api/client-drafts/send", json={"ids": [d["id"]]}, headers=hc).status_code == 403
    assert c.put("/api/campaign-costs", json={"units": {"call": 1}}, headers=hc).status_code == 403
    assert c.put("/api/find-clients/profile", json={"profile": PROFILE}, headers=hc).status_code == 403
    assert c.post("/api/client-drafts/review", json={"ids": [d["id"]], "action": "approve"}, headers=ho).json()["changed"] == 1


def test_workspace_login_sees_only_its_own_leads(tmp_path):
    c, ho, hr, hc, w = logged_in(tmp_path)
    f = c.post("/api/find-clients/interpret", json={"text": "NBFCs in Noida"}, headers=hr).json()
    r = c.post("/api/find-clients/search", json={"filters": f}, headers=hr).json()
    assert r["leads"] == [] and r["counts"]["prospects_skipped"] is True
    lid = next(l["id"] for l in c.get("/api/leads", headers=ho).json() if l["company"] == "Shree Finance")
    assert c.post("/api/client-drafts/generate", json={"lead_ids": [lid]}, headers=hr).json()["skipped"][0]["reason"] == "not found"
    c.post("/api/client-drafts/generate", json={"lead_ids": [lid]}, headers=ho)
    assert c.get("/api/client-drafts", headers=hr).json()["drafts"] == []
    assert c.get("/api/warm-leads", headers=hr).json()["leads"] == []
    assert c.get("/api/campaign-costs", headers=hr).status_code == 403
    assert c.post("/api/find-clients/add", json={"lead_ids": [lid], "campaign_id": "x"}, headers=hr).status_code == 400
    assert c.post("/api/find-clients/people", json={"lead_ids": [lid]}, headers=hr).json()["companies"] == []
    assert c.get("/api/find-clients/meta", headers=hr).json()["prospects_allowed"] is False
    c.put("/api/find-clients/profile", json={"profile": PROFILE}, headers=ho)
    assert c.get("/api/find-clients/profile", headers=hr).json()["profile"] is None      # main's profile is not theirs


# ---------- the whole journey, per kind of company ----------
JOURNEYS = [
    ("NBFCs in Noida that need telecalling", "Shree Finance"), ("Pune ke hospitals jinko calling chahiye", "Pune Care Hospital"),
    ("ecommerce brands in Bangalore for customer support", "Kart Bazaar"), ("coaching institutes in Jaipur", "Bright Coaching"),
    ("real estate builders in Thane", "Thane Homes"), ("logistics companies in NCR", "Swift Cargo"),
    ("manufacturers in Ludhiana jinko collection chahiye", "Ludhiana Steel Works"), ("SaaS companies in Gurgaon", "CodeNest"),
    ("resorts in Goa", "Goa Sands Resort"), ("jewellery retail in Jaipur", "Jaipur Jewels"), ("telecom ISPs in Mumbai", "FiberNet Mumbai"),
    ("salons in Jaipur", "Glow Salon"), ("insurance wale Mumbai mein", "Mumbai Insure"),
]


@pytest.mark.parametrize("text,company", JOURNEYS)
def test_journey_describe_list_campaign_draft_approve_reply_warm_cost(tmp_path, text, company):
    c = make(tmp_path)
    setup(c)
    found = search(c, text)
    assert [x["company"] for x in found["leads"]][:1] == [company]
    ids = [found["leads"][0]["id"]]
    camp = c.post("/api/campaigns", json={"name": text[:40]}).json()
    assert c.post("/api/find-clients/add", json={"lead_ids": ids, "campaign_id": camp["id"], "list_name": text[:40]}).json()["campaign"]["added"] == 1
    f = c.post("/api/find-clients/interpret", json={"text": text}).json()
    d = c.post("/api/client-drafts/generate", json={"lead_ids": ids, "need": f["need"], "campaign_id": camp["id"]}).json()["drafts"][0]
    assert company in d["body"] and "{{" not in d["body"]
    c.post("/api/client-drafts/review", json={"ids": [d["id"]], "action": "approve"})
    assert c.post("/api/client-drafts/send", json={"ids": [d["id"]]}).json()["practice"] == 1
    c.post(f"/api/leads/{ids[0]}/reply", json={"text": "Interested, call me"})
    assert [x["company"] for x in c.get("/api/warm-leads").json()["leads"]] == [company]
    c.put("/api/campaign-costs", json={"units": {"lead": 25}, "fixed": {camp["id"]: 75}})
    row = next(x for x in c.get("/api/campaign-costs").json()["rows"] if x["campaign_id"] == camp["id"])
    assert row["leads"] == 1 and row["replied"] == 1 and row["per_reply"] == 100 and row["emails"] == 0   # practice e-mails cost nothing
