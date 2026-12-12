"""Mail relay for the BMI Employer Leads Apps Script: POST /api/relay/email sends ONE plain-text email through the connected
email provider, so the sheet's sequence mails come from the same sender as the rest of the app (support@bookmyinterview.ai).

Not a login route: it is open only when the request carries the shared key in X-Relay-Key and the server has
OUTREACH_RELAY_KEY set (no key set = the route does not exist for anyone). The key is compared in constant time, and
a wrong or missing key gets the same 401 as any other API path. Safety kept here: unsubscribed / bounced / erased
addresses and addresses that cannot receive mail are refused, size limits, and a daily cap (OUTREACH_RELAY_DAILY, default 100).
The relay never reads or changes leads; the sheet owns its own sequence and unsubscribe list.
"""
import hmac
import os
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from . import email_domain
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


def make_router(store, smtp_factory=None, resolver=None) -> APIRouter:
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

    return router
