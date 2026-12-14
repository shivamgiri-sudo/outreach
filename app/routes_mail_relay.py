"""Mail relay for the BMI Employer Leads Apps Script: POST /api/relay/email sends ONE plain-text email through the connected
email provider, so the sheet's sequence mails come from the same sender as the rest of the app (support@bookmyinterview.ai).

Not a login route: it is open only when the request carries the shared key in X-Relay-Key and the server has
OUTREACH_RELAY_KEY set (no key set = the route does not exist for anyone). The key is compared in constant time, and
a wrong or missing key gets the same 401 as any other API path. Safety kept here: unsubscribed / bounced / erased
addresses and addresses that cannot receive mail are refused, size limits, and a daily cap (OUTREACH_RELAY_DAILY, default 100).
The relay never reads or changes leads; the sheet owns its own sequence and unsubscribe list.
"""
import hmac
import imaplib
import os
import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from typing import List

from . import email_domain
from .channels.imap_poll import _logout, _raw, open_mailbox
from .channels.inbound_parse import email_from_mime
from .channels.email_send import deliver
from .hygiene import normalise_email
from .privacy import is_blocked
from .channels.config import config_for

PATH = "/api/relay/email"
IST = timezone(timedelta(hours=5, minutes=30))
MAX_LOG = 500


def key_ok(request: Request) -> bool:
    want = os.environ.get("OUTREACH_RELAY_KEY", "")
    got = request.headers.get("x-relay-key", "")
    return bool(want) and len(want) >= 24 and hmac.compare_digest(got.encode("utf-8", "replace"), want.encode("utf-8"))


class RelayMail(BaseModel):
    to: str = Field(max_length=254)
    subject: str = Field(min_length=1, max_length=300)
    body: str = Field(min_length=1, max_length=8000)


INBOX_PATH = "/api/relay/inbox"
MAX_ADDRESSES, MAX_PER_ADDRESS, MAX_TEXT = 50, 20, 4000
SAFE_ADDR = re.compile(r"^[A-Za-z0-9._%+\-]{1,64}@[A-Za-z0-9.\-]{1,190}\.[A-Za-z]{2,}$")
QUOTE = re.compile(r"^(On .{5,200} wrote:|-{2,} ?Original Message ?-{2,}|From: .+@.+)", re.I)


def reply_text(text: str) -> str:
    """The new words of a reply: stops at the quoted earlier message."""
    out = []
    for line in str(text or "").replace("\r", "").split("\n"):
        if QUOTE.match(line.strip()) or line.lstrip().startswith(">"):
            break
        out.append(line)
    return "\n".join(out).strip()[:MAX_TEXT]


class InboxQuery(BaseModel):
    emails: List[str] = Field(min_length=1, max_length=MAX_ADDRESSES)
    days: int = Field(default=30, ge=1, le=90)


def make_router(store, smtp_factory=None, resolver=None, imap_factory=None) -> APIRouter:
    router = APIRouter()

    @router.post(PATH)
    def relay_email(mail: RelayMail, request: Request):
        if not key_ok(request):
            raise HTTPException(401, "Login required")
        to = normalise_email(mail.to)
        if not to:
            raise HTTPException(422, "Not a valid email address.")
        if is_blocked(store, to):
            raise HTTPException(409, "This address may not be emailed (unsubscribed, bounced or erased).")
        if (bad := email_domain.problem(to)):
            raise HTTPException(422, f"Not sent: {bad}.")
        now = datetime.now(IST)
        today = now.date().isoformat()
        cap = max(1, int(os.environ.get("OUTREACH_RELAY_DAILY", "100") or 100))
        if sum(1 for r in store.read("settings").get("relay_log") or [] if r.get("day") == today and r.get("ok")) >= cap:
            raise HTTPException(429, "Daily relay limit reached.")
        cfg = config_for(store, "email_send")
        if not cfg:
            raise HTTPException(503, "No email provider is connected.")
        headers = {"List-Unsubscribe": f"<mailto:{cfg['values'].get('from_email', '')}?subject=unsubscribe>"}
        result = deliver(cfg, to, mail.subject.strip(), mail.body, headers, smtp_factory=smtp_factory, resolver=resolver)
        ok = result.get("status") == "sent"
        row = {"at": now.isoformat(timespec="seconds"), "day": today, "ok": ok, "to_domain": to.rsplit("@", 1)[-1]}
        store.update("settings", lambda s: {**s, "relay_log": [*(s.get("relay_log") or []), row][-MAX_LOG:]})
        if not ok:
            raise HTTPException(502, str(result.get("error") or "The email provider did not take it.")[:300])
        return {"status": "sent", "provider_id": result.get("provider_id", "")}

    @router.post(INBOX_PATH)
    def relay_inbox(q: InboxQuery, request: Request):
        """Read-only: the messages these addresses have sent to the connected mailbox (nothing is marked read or changed)."""
        if not key_ok(request):
            raise HTTPException(401, "Login required")
        wanted = sorted({a.strip().lower() for a in q.emails if SAFE_ADDR.match(a.strip())})
        if not wanted:
            raise HTTPException(422, "No valid email addresses.")
        cfg = config_for(store, "inbound_email", "imap")
        if not cfg:
            raise HTTPException(503, "No mailbox is connected.")
        since = (datetime.now(timezone.utc) - timedelta(days=q.days)).strftime("%d-%b-%Y")
        found, seen = [], set()
        try:
            client = open_mailbox({**cfg["values"], "mark_seen": "no"}, imap_factory)
        except (PermissionError, OSError, ValueError, imaplib.IMAP4.error) as exc:
            raise HTTPException(502, f"Mailbox: {exc}"[:200])
        try:
            for addr in wanted:
                typ, data = client.uid("search", None, "FROM", f'"{addr}"', "SINCE", since)
                uids = sorted((int(u) for u in (data[0].split() if typ == "OK" and data and data[0] else [])), reverse=True)[:MAX_PER_ADDRESS]
                for uid in uids:
                    typ, parts = client.uid("fetch", str(uid), "(BODY.PEEK[])")
                    raw = _raw(parts) if typ == "OK" else b""
                    if not raw:
                        continue
                    m = email_from_mime(raw, "imap", str(uid))
                    sender = (m.get("from_email") or "").lower()
                    key = m.get("message_id") or f"{addr}:{uid}"
                    if sender != addr or key in seen:
                        continue
                    seen.add(key)
                    found.append({"from": sender, "subject": str(m.get("subject") or "")[:300], "text": reply_text(m.get("text") or ""),
                                  "at": m.get("received_at") or "", "id": key[:200]})
        except (imaplib.IMAP4.error, OSError) as exc:
            raise HTTPException(502, f"Mailbox error: {exc}"[:200])
        finally:
            _logout(client)
        return {"messages": found}

    return router
