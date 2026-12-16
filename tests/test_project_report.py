"""Meeting/customer dates, spend records and the per-project daily funnel (read-only dashboard key)."""
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app import project_report
from app.main import create_app

KEY = "k" * 32


def make(tmp_path, monkeypatch):
    monkeypatch.setenv("OUTREACH_REPORT_KEY", KEY)
    c = TestClient(create_app(data_file=tmp_path / "d.json"))
    return c, c.app.state.store


def lead(i, ws="main", tags=(), stage="new", days_ago=1, **extra):
    at = (datetime.now(timezone.utc) - timedelta(days=days_ago)).isoformat(timespec="seconds")
    return {"id": f"L{i}", "contact_name": f"P{i}", "email": f"p{i}@acme{i}.in", "company": f"Acme{i}", "stage": stage, "workspace": ws,
            "tags": list(tags), "created_at": at, "timeline": [], "source": "meta", **extra}


def test_dates_spend_and_daily_report(tmp_path, monkeypatch):
    c, store = make(tmp_path, monkeypatch)
    today = datetime.now(project_report.IST).date()
    d1, d2 = (today - timedelta(days=2)).isoformat(), (today - timedelta(days=1)).isoformat()
    store.update("leads", lambda rows: [*rows, lead(1, tags=["Meta Leads for BMI Employer"]), lead(2, tags=["Meta Leads for BMI Employer"]),
                                         lead(3, tags=["other"]), lead(4, ws="nim", tags=["Meta Leads for BMI Employer"])])
    assert project_report.set_dates(store, "L1", meeting_booked_at=d2, customer_at=today.isoformat())["meeting_booked_at"].startswith(d2)
    project_report.set_dates(store, "L2", meeting_booked_at=d1)
    project_report.set_dates(store, "L2", meeting_booked_at=d2, only_if_empty=True)            # keeps the first date
    assert next(l for l in store.read("leads") if l["id"] == "L2")["meeting_booked_at"].startswith(d1)
    project_report.add_spend(store, {"workspace": "main", "kind": "meta_ads", "amount": 1000, "date": d2}, "t", None)
    project_report.add_spend(store, {"workspace": "main", "kind": "whatsapp", "amount": 200, "date": d2}, "t", None)
    project_report.add_spend(store, {"workspace": "nim", "kind": "meta_ads", "amount": 999, "date": d2}, "t", None)

    r = c.get("/api/report/funnel-daily", params={"workspace": "main", "tag": "Meta Leads for BMI Employer", "from": d1, "to": today.isoformat()},
              headers={"x-report-key": KEY})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["lead_count"] == 2 and body["total"]["leads"] == 2
    assert body["total"]["meeting"] == 2 and body["total"]["customer"] == 1
    assert body["total"]["spend_total"] == 1200.0 and body["total"]["cost_per_meeting"] == 600.0 and body["total"]["cost_per_customer"] == 1200.0
    by = {x["date"]: x for x in body["rows"]}
    assert by[d1]["meeting"] == 1 and by[d2]["meeting"] == 1 and by[d2]["spend_meta_ads"] == 1000.0
    assert len(body["rows"]) == 3


def test_report_needs_the_key_and_is_read_only(tmp_path, monkeypatch):
    monkeypatch.setenv("OUTREACH_REPORT_KEY", KEY)
    c = TestClient(create_app(data_file=tmp_path / "d.json", admin_password="pw-for-tests-123"))
    assert c.get("/api/report/funnel-daily").status_code == 401
    assert c.get("/api/report/funnel-daily", headers={"x-report-key": "wrong" * 8}).status_code == 401
    assert c.post("/api/project-spend", json={"kind": "meta_ads", "amount": 5}, headers={"x-report-key": KEY}).status_code == 401
    assert c.get("/api/project-spend", headers={"x-report-key": KEY}).status_code == 401


def test_spend_validation():
    import pytest
    for bad in ({"kind": "x", "amount": 1}, {"kind": "meta_ads", "amount": -1}, {"kind": "meta_ads", "amount": "abc"},
                {"kind": "meta_ads", "amount": 1, "date": "nope"}):
        with pytest.raises(project_report.ReportError):
            project_report.add_spend(type("S", (), {"update": lambda *a: None})(), bad, "t", None)


def test_workspace_admin_reads_own_workspace_only(tmp_path):
    c = TestClient(create_app(data_file=tmp_path / "d.json", admin_password="pw-for-tests-123"))
    tok = c.post("/api/login", json={"password": "pw-for-tests-123"}).json()["token"]
    owner = {"Authorization": f"Bearer {tok}"}
    ws = c.post("/api/workspaces", json={"name": "Nim"}, headers=owner).json()["id"]
    c.post("/api/users", json={"email": "raj@mcn.in", "name": "Raj", "role": "admin", "password": "long-password-1", "workspaces": [ws]}, headers=owner)
    rtok = c.post("/api/login", json={"email": "raj@mcn.in", "password": "long-password-1"}).json()["token"]
    raj = {"Authorization": f"Bearer {rtok}"}
    assert c.get("/api/report/funnel-daily", params={"workspace": ws}, headers=raj).status_code == 200
    assert c.get("/api/report/funnel-daily", params={"workspace": "main"}, headers=raj).status_code == 403
    ok = c.post("/api/project-spend", json={"workspace": ws, "kind": "voicebot", "amount": 50}, headers=raj)
    assert ok.status_code == 200, ok.text
    assert c.post("/api/project-spend", json={"workspace": "main", "kind": "voicebot", "amount": 50}, headers=raj).status_code == 400
