"""Simulation: Meta lead -> Call now task -> call-back -> meeting -> customer -> daily report, in two workspaces."""
from datetime import datetime, timedelta, timezone

from app import project_report, workspaces

from .capture_helpers import add_connector, make_client, tasks_for
from .test_meta_pull import FORM, TOKEN, FakeGraph, meta_row, pull_now


def later(h):
    return (datetime.now(timezone.utc) + timedelta(hours=h)).isoformat(timespec="seconds")


def test_full_funnel_and_isolation(tmp_path, monkeypatch):
    monkeypatch.setenv("OUTREACH_REPORT_KEY", "k" * 32)
    graph = FakeGraph([meta_row(n) for n in range(5)], page_size=10)
    client, store = make_client(tmp_path, capture_graph_transport=graph)
    a = workspaces.create(store, "Employer", "t")
    b = workspaces.create(store, "Nimantran", "t")
    conn = add_connector(client, "meta_ads", "Meta", page_access_token=TOKEN, form_ids=[FORM], workspace=a["id"],
                         default_tags=["Meta Leads for BMI Employer"])
    assert pull_now(client, conn)["new"] == 5
    leads = [l for l in store.read("leads") if l.get("workspace") == a["id"]]
    assert len(leads) == 5 and all("Meta Leads for BMI Employer" in l["tags"] for l in leads)
    assert all(any(t.get("kind") == "call" for t in tasks_for(store, l["id"])) for l in leads)        # a Call now task per lead
    assert not store.read("outbox") and not store.read("whatsapp_outbox")                          # no automatic messages
    ids = [l["id"] for l in leads]

    client.post(f"/api/leads/{ids[0]}/call-outcome", json={"outcome": "connected"})
    client.post(f"/api/leads/{ids[1]}/call-outcome", json={"outcome": "call_back", "callback_at": later(30)})
    client.post(f"/api/leads/{ids[2]}/call-outcome", json={"outcome": "meeting_booked", "notes": "Tue"})
    client.post(f"/api/leads/{ids[3]}/call-outcome", json={"outcome": "meeting_booked", "notes": "Wed"})
    client.post(f"/api/leads/{ids[3]}/milestones", json={"customer_at": datetime.now().date().isoformat()})
    project_report.add_spend(store, {"workspace": a["id"], "kind": "meta_ads", "amount": 900}, "t", None)
    project_report.add_spend(store, {"workspace": b["id"], "kind": "meta_ads", "amount": 5000}, "t", None)

    rep = client.get("/api/report/funnel-daily", params={"workspace": a["id"], "tag": "Meta Leads for BMI Employer"}).json()
    t = rep["total"]
    assert (t["leads"], t["meeting"], t["customer"]) == (5, 2, 1), t
    assert t["spend_total"] == 900.0 and t["cost_per_meeting"] == 450.0 and t["cost_per_customer"] == 900.0
    other = client.get("/api/report/funnel-daily", params={"workspace": b["id"]}).json()
    assert other["total"]["leads"] == 0 and other["total"]["spend_total"] == 5000.0           # nothing leaks across workspaces
    assert client.get("/api/report/funnel-daily", params={"workspace": a["id"], "tag": "Nope"}).json()["total"]["leads"] == 0
    assert client.get("/api/report/funnel-daily", params={"workspace": a["id"], "from": "2026-12-30", "to": "2026-12-01"}).status_code == 400
    assert client.get("/api/my-day").json()["counts"]["upcoming_calls"] + client.get("/api/my-day").json()["counts"]["callbacks"] >= 1
