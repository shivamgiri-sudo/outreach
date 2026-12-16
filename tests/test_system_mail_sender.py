"""System mail (resets, login links, reminders) can go from its own SMTP sender, separate from the cold-outreach mailbox."""
from app.senders import make_transactional_sender, system_mail_config
from app.store import Store


class FakeSmtp:
    sent = []

    def __init__(self, host, port, ssl, timeout):
        self.host, self.port = host, port

    def ehlo(self): pass
    def starttls(self, context=None): pass
    def login(self, u, p): self.user = u
    def send_message(self, msg): FakeSmtp.sent.append((self.host, self.user, msg["From"], msg["To"], msg["Subject"]))
    def quit(self): pass


def test_unset_env_means_no_system_sender(monkeypatch):
    for k in ("HOST", "USER", "PASS", "FROM"):
        monkeypatch.delenv(f"OUTREACH_SYSTEM_SMTP_{k}", raising=False)
    assert system_mail_config() is None


def test_system_mail_goes_through_its_own_smtp(monkeypatch, tmp_path):
    for k, v in (("HOST", "smtp.sys.example"), ("USER", "noreply@sys.example"), ("PASS", "pw"),
                 ("FROM", "noreply@sys.example"), ("PORT", "587")):
        monkeypatch.setenv(f"OUTREACH_SYSTEM_SMTP_{k}", v)
    FakeSmtp.sent.clear()
    send = make_transactional_sender(Store(tmp_path / "d.json"), smtp_factory=FakeSmtp)
    out = send({"to": "a@b.in", "subject": "Reset", "body": "hi", "kind": "password_reset"})
    assert out["status"] == "sent"
    assert FakeSmtp.sent == [("smtp.sys.example", "noreply@sys.example", "MCN Outreach <noreply@sys.example>", "a@b.in", "Reset")]
