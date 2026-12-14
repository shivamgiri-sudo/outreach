"""Mail relay for the BMI sheet (app/routes_mail_relay.py): open only with the shared key, same provider as the app."""
import pytest
from fastapi.testclient import TestClient

from app.channels import config
from app.main import create_app
from tests.channel_fakes import SMTPFactory

KEY = "k" * 32
SMTP = {"from_name": "BookMyInterview.ai", "from_email": "support@bookmyinterview.ai", "smtp_host": "smtp.example.in", "smtp_port": "465",
        "smtp_security": "ssl", "smtp_username": "support@bookmyinterview.ai", "smtp_password": "pw"}
MAIL = {"to": "asha@acme-retail.in", "subject": "Hiring at your company?", "body": "Hi Asha,\n\nhello.\n\nIf you do not want these e-mails, reply STOP."}


@pytest.fixture
def rig(tmp_path, monkeypatch):
    monkeypatch.setenv("OUTREACH_RELAY_KEY", KEY)
    factory = SMTPFactory()
    c = TestClient(create_app(data_file=tmp_path / "d.json", smtp_factory=factory, resolver=lambda h: ["93.184.216.34"]))
    store = c.app.state.store
    config.save_provider(store, "email_send", "smtp", SMTP, resolver=lambda h: ["93.184.216.34"])
    config.set_active(store, "email_send", "smtp")
    return c, factory, store


def post(c, key=KEY, **over):
    return c.post("/api/relay/email", json={**MAIL, **over}, headers={"X-Relay-Key": key} if key else {})


def test_a_request_with_the_key_is_sent_through_the_connected_provider(rig):
    c, factory, _ = rig
    r = post(c)
    assert r.status_code == 200 and r.json()["status"] == "sent"
    msg = factory.clients[0].sent[0]
    assert msg["To"] == MAIL["to"] and "support@bookmyinterview.ai" in msg["From"] and msg["Subject"] == MAIL["subject"]
    assert "reply STOP" in msg.get_content()


def test_no_key_or_a_wrong_key_is_refused_and_nothing_is_sent(rig):
    c, factory, _ = rig
    assert post(c, key=None).status_code == 401
    assert post(c, key="x" * 32).status_code == 401
    assert factory.clients == []


def test_without_a_server_key_the_route_is_closed_even_for_an_empty_header(rig, monkeypatch):
    c, factory, _ = rig
    monkeypatch.delenv("OUTREACH_RELAY_KEY")
    assert post(c, key="").status_code == 401 and post(c, key=KEY).status_code == 401
    assert factory.clients == []


def test_a_short_server_key_is_never_accepted(rig, monkeypatch):
    c, factory, _ = rig
    monkeypatch.setenv("OUTREACH_RELAY_KEY", "short")
    assert post(c, key="short").status_code == 401
    assert factory.clients == []


def test_the_key_opens_only_the_relay_route(tmp_path, monkeypatch):
    monkeypatch.setenv("OUTREACH_RELAY_KEY", KEY)
    c = TestClient(create_app(data_file=tmp_path / "d.json", admin_password="correct horse battery staple"))
    assert c.get("/api/leads").status_code == 401
    assert c.get("/api/leads", headers={"X-Relay-Key": KEY}).status_code == 401
    assert c.post("/api/relay/email", json=MAIL).status_code == 401


def test_unsubscribed_or_bad_addresses_are_refused(rig):
    c, factory, store = rig
    store.update("suppressed", lambda rows: [*rows, "asha@acme-retail.in"])
    assert post(c).status_code == 409
    assert post(c, to="not-an-address").status_code in (401, 422)
    assert factory.clients == []


def test_the_daily_cap_stops_the_relay(rig, monkeypatch):
    c, factory, _ = rig
    monkeypatch.setenv("OUTREACH_RELAY_DAILY", "2")
    assert [post(c, to=f"a{i}@acme-retail.in").status_code for i in range(3)] == [200, 200, 429]


def test_a_provider_login_failure_is_reported_not_swallowed(tmp_path, monkeypatch):
    monkeypatch.setenv("OUTREACH_RELAY_KEY", KEY)
    c = TestClient(create_app(data_file=tmp_path / "d.json", smtp_factory=SMTPFactory(fail_login=True), resolver=lambda h: ["93.184.216.34"]))
    config.save_provider(c.app.state.store, "email_send", "smtp", SMTP, resolver=lambda h: ["93.184.216.34"])
    config.set_active(c.app.state.store, "email_send", "smtp")
    assert post(c).status_code == 502


def test_no_connected_provider_is_a_clear_error(tmp_path, monkeypatch):
    monkeypatch.setenv("OUTREACH_RELAY_KEY", KEY)
    c = TestClient(create_app(data_file=tmp_path / "d.json"))
    assert post(c).status_code == 503


# ---- inbox (read-only reply reader) -------------------------------------------------------------------------------
from email.message import EmailMessage

from tests.channel_fakes import FakeIMAP

IMAP = {"imap_host": "imap.example.in", "imap_port": "993", "username": "support@bookmyinterview.ai", "password": "app-pass", "mark_seen": "no"}


def raw(sender, body, subject="Re: Hiring at your company?", mid="<r1@x.in>"):
    m = EmailMessage()
    m["From"], m["To"], m["Subject"], m["Message-ID"], m["Date"] = sender, "support@bookmyinterview.ai", subject, mid, "Sat, 12 Dec 2026 10:00:00 +0530"
    m.set_content(body)
    return m.as_bytes()


@pytest.fixture
def inbox_rig(tmp_path, monkeypatch):
    monkeypatch.setenv("OUTREACH_RELAY_KEY", KEY)
    imap = FakeIMAP({1: raw("Asha <asha@acme-retail.in>", "Yes, share details.\n\nOn Fri, 11 Dec, BookMyInterview wrote:\n> old text"),
                     2: raw("Other <other@x.in>", "not asked", mid="<r2@x.in>")})
    c = TestClient(create_app(data_file=tmp_path / "d.json", imap_factory=lambda h, p: imap, resolver=lambda h: ["93.184.216.34"]))
    config.save_provider(c.app.state.store, "inbound_email", "imap", IMAP, resolver=lambda h: ["93.184.216.34"])
    return c, imap


def inbox(c, emails, key=KEY):
    return c.post("/api/relay/inbox", json={"emails": emails, "days": 30}, headers={"X-Relay-Key": key} if key else {})


def test_inbox_returns_only_that_senders_new_words_and_changes_nothing(inbox_rig):
    c, imap = inbox_rig
    r = inbox(c, ["asha@acme-retail.in"])
    assert r.status_code == 200
    msgs = r.json()["messages"]
    assert [m["from"] for m in msgs] == ["asha@acme-retail.in"]
    assert msgs[0]["text"] == "Yes, share details." and imap.stored == [] and imap.selected[1] is True


def test_inbox_needs_the_key_and_rejects_odd_addresses(inbox_rig):
    c, imap = inbox_rig
    assert inbox(c, ["asha@acme-retail.in"], key=None).status_code == 401
    assert inbox(c, ["asha@acme-retail.in"], key="x" * 32).status_code == 401
    assert inbox(c, ['a" OR ALL "b@x.in']).status_code == 422
    assert imap.searches == []
