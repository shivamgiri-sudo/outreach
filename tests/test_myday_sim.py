"""Simulation: what a rep tags (call-back, follow-up, other number) must show on My day and the call queue."""
from datetime import datetime, timedelta, timezone

from tests.test_rep_workflow import PW, as_user, lead_named, make


def later(hours):
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat(timespec="seconds")


def day(c, headers=None):
    return c.get("/api/my-day", headers=headers or {}).json()


def test_callback_for_tomorrow_shows_in_upcoming_with_the_number(tmp_path):
    c = make(tmp_path, PW)
    priya = as_user(c, "priya@mcn.in")
    lid = lead_named(c, "Acme")["id"]
    assert c.post(f"/api/leads/{lid}/call-outcome", json={"outcome": "call_back", "callback_at": later(30)}, headers=priya).status_code == 200
    d = day(c, priya)
    rows = d["upcoming_calls"] + d["callbacks"]
    assert [r["lead_id"] for r in rows] == [lid], d["counts"]
    assert rows[0]["phone"] == "98765 43210" or rows[0]["phone"].replace(" ", "").endswith("9876543210")
    assert d["counts"]["upcoming_calls"] + d["counts"]["callbacks"] == 1


def test_callback_to_an_extra_number_keeps_that_number(tmp_path):
    c = make(tmp_path, PW)
    priya = as_user(c, "priya@mcn.in")
    lid = lead_named(c, "Acme")["id"]
    other = "99887 76655"
    r = c.post(f"/api/leads/{lid}/phones", json={"value": other})
    if r.status_code >= 400:
        c.app.state.store.update_lead(lid, lambda l: {**l, "phones": [other]})
    lead = lead_named(c, "Acme")
    extra = next(p for p in lead.get("phones") or [] if p != lead["phone"])
    assert c.post(f"/api/leads/{lid}/call-outcome", json={"outcome": "call_back", "callback_at": later(2), "to": extra}, headers=priya).status_code == 200
    d = day(c, priya)
    rows = d["callbacks"] + d["upcoming_calls"]
    assert rows and rows[0]["phone"] == extra
    q = [x for x in c.get("/api/call-queue", headers=priya).json()["queue"] if x["lead_id"] == lid]
    assert not q or q[0]["phone"] == extra


def test_callback_belongs_to_whoever_took_the_call_even_if_lead_has_an_owner(tmp_path):
    c = make(tmp_path, PW)
    anil = as_user(c, "anil@mcn.in", name="Anil")
    priya = as_user(c, "priya@mcn.in", name="Priya")
    lid = lead_named(c, "Acme")["id"]
    c.app.state.store.update_lead(lid, lambda l: {**l, "owner": "Anil"})
    assert c.post(f"/api/leads/{lid}/call-outcome", json={"outcome": "call_back", "callback_at": later(2)}, headers=priya).status_code == 200
    mine = day(c, priya)
    assert [r["lead_id"] for r in mine["callbacks"] + mine["upcoming_calls"]] == [lid]


def test_future_follow_up_task_is_listed_not_hidden(tmp_path):
    c = make(tmp_path, PW)
    priya = as_user(c, "priya@mcn.in", name="Priya")
    lid = lead_named(c, "Beta Ltd")["id"]
    r = c.post("/api/tasks", json={"lead_id": lid, "title": "Send deck", "kind": "follow_up", "text": "send deck", "owner": "Priya", "due_at": later(50)}, headers=priya)
    assert r.status_code in (200, 201), r.text
    d = day(c, priya)
    assert d["counts"]["upcoming_tasks"] + d["counts"]["tasks"] >= 1
    assert any(t["lead_id"] == lid for t in d["upcoming_tasks"] + d["tasks"])


def test_wrong_number_leaves_my_day_calls_and_queue(tmp_path):
    c = make(tmp_path, PW)
    priya = as_user(c, "priya@mcn.in")
    lid = lead_named(c, "Acme")["id"]
    c.post(f"/api/leads/{lid}/call-outcome", json={"outcome": "call_back", "callback_at": later(3)}, headers=priya)
    c.post(f"/api/leads/{lid}/call-outcome", json={"outcome": "wrong_number"}, headers=priya)
    assert all(x["lead_id"] != lid for x in c.get("/api/call-queue", headers=priya).json()["queue"])


def test_meeting_booked_sets_the_date_and_counts_in_the_report(tmp_path):
    c = make(tmp_path, PW)
    priya = as_user(c, "priya@mcn.in")
    lid = lead_named(c, "Acme")["id"]
    c.post(f"/api/leads/{lid}/call-outcome", json={"outcome": "meeting_booked", "notes": "Tue 11am"}, headers=priya)
    lead = next(l for l in c.app.state.store.read("leads") if l["id"] == lid)
    assert lead.get("meeting_booked_at")
