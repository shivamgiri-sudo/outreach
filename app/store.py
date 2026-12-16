"""Tiny JSON-file store. Swap for MongoDB later; the interface stays the same.

Saves go to a temporary file first and are swapped in with one rename, so a crash can never leave a half-written
file. `update` changes a collection while holding the lock, so two changes at once cannot overwrite each other.
Saved keys are encrypted on disk when OUTREACH_SECRET_KEY is set (app/secretbox.py); in memory they are plain.
"""
import json
import os
import shutil
import threading
import time
from pathlib import Path

from .privacy import guard_leads
from .secretbox import SecretBox

EMPTY = {"leads": [], "integrations": {}, "stories": [], "templates": [], "tasks": [], "outbox": [], "settings": {}, "suppressed": [], "jobs": [], "partners": [], "whatsapp_outbox": [], "workflows": [], "inbox": [], "delivery_events": [], "activities": [], "notifications": [], "transactional_outbox": [], "campaigns": [], "revoked_tokens": [], "consent_ledger": [], "suppressed_hashes": [], "source_cache": [], "capture_log": [], "capture_seen": [], "audit": [], "lists": [], "brand_assets": {}, "login_history": [], "ct_connections": {}, "ct_outbox": [], "ct_seen": [], "ct_unmatched": {}, "ct_backfill": {}, "ct_pending": {}, "harvest_jobs": [], "harvest_results": [], "gravatar_cache": [], "lead_hooks": {}, "lead_hook_outbox": [], "lead_hook_log": [], "client_drafts": [], "project_spend": []}
BACKUPS_KEPT = 5
BACKUP_EVERY_SECONDS = 60
# Flush every save to disk so a power cut can't lose it. Tests switch this off for speed.
FSYNC = os.environ.get("OUTREACH_FSYNC", "1") != "0"


class Store:
    def __init__(self, path: Path, box: SecretBox = None):
        self._path = Path(path)
        self._lock = threading.RLock()
        self._box = box or SecretBox()
        self._data = self._load()
        self.versions = {}                    # collection -> number of writes since start (a cheap "did it change" stamp)
        self.lead_observer = None             # (store, leads before, leads after) after each leads save (app/lead_webhook_events.py)
        if self._box.enabled and self._box.plain_secrets(self._data) and self._path.exists():
            with self._lock:
                self._save()                  # migrate: encrypt keys that were saved in plain text
            self._seal_backups()

    @property
    def secrets_encrypted(self) -> bool:
        return self._box.enabled

    @property
    def secret_errors(self) -> int:
        """Encrypted keys that could not be opened (OUTREACH_SECRET_KEY missing or wrong)."""
        return self._box.failures

    def _load(self) -> dict:
        if not self._path.exists():
            return json.loads(json.dumps(EMPTY))
        try:
            return self._box.unseal({**EMPTY, **json.loads(self._path.read_text(encoding="utf-8"))})
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Data file {self._path} is corrupt ({exc}). Restore it from a backup; it was not overwritten.") from exc

    def _seal_backups(self) -> None:
        """Re-write older backups with their keys encrypted too, so no plain copy is left behind."""
        for n in range(1, BACKUPS_KEPT + 1):
            backup = self._path.with_name(f"{self._path.name}.{n}")
            try:
                data = json.loads(backup.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            temp = backup.with_name(backup.name + ".tmp")
            fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(json.dumps(self._box.seal(self._box.unseal(data)), ensure_ascii=False, indent=1))
            os.replace(temp, backup)

    def _save(self) -> None:
        """Write to a private temp file, flush it to disk, keep the previous version as a backup, then swap in."""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temp = self._path.with_name(self._path.name + ".tmp")
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(self._box.seal(self._data), ensure_ascii=False, indent=1))
            handle.flush()
            if FSYNC:
                os.fsync(handle.fileno())
        self._rotate_backup()
        os.replace(temp, self._path)

    def _rotate_backup(self) -> None:
        """Keep the last few saved versions (store.json.1 is the newest) at most once a minute, for a quick restore."""
        if not self._path.exists():
            return
        newest = self._path.with_name(self._path.name + ".1")
        if newest.exists() and time.time() - newest.stat().st_mtime < BACKUP_EVERY_SECONDS:
            return
        for n in range(BACKUPS_KEPT - 1, 0, -1):
            older = self._path.with_name(f"{self._path.name}.{n}")
            if older.exists():
                os.replace(older, self._path.with_name(f"{self._path.name}.{n + 1}"))
        shutil.copy2(self._path, newest)
        os.chmod(newest, 0o600)

    @property
    def path(self) -> Path:
        return self._path

    def snapshot(self) -> dict:
        """A copy of every collection at one moment (for a full backup)."""
        with self._lock:
            return json.loads(json.dumps(self._data))

    def replace_all(self, build, keep_copy_as: Path = None) -> dict:
        """Swap in a whole new data set (a restore), atomically and under the lock.

        `build(current)` returns the new data; it must not call the store. When `keep_copy_as` is given, the file as it
        is now is copied there first, so the previous state can always be put back by hand.
        """
        with self._lock:
            current = json.loads(json.dumps(self._data))
            new = build(current)
            if keep_copy_as is not None:
                if self._path.exists():
                    shutil.copy2(self._path, keep_copy_as)
                else:
                    Path(keep_copy_as).write_text(json.dumps(current, ensure_ascii=False, indent=1), encoding="utf-8")
                os.chmod(keep_copy_as, 0o600)
            self._data = {**json.loads(json.dumps(EMPTY)), **json.loads(json.dumps(new))}
            self.versions["*"] = self.versions.get("*", 0) + 1
            self._save()
            return json.loads(json.dumps(self._data))

    def read(self, key: str):
        with self._lock:
            return json.loads(json.dumps(self._data[key]))

    def peek(self, key: str):
        """The live collection WITHOUT a copy: for read-only reports over many rows (the sales funnel). Never change it."""
        with self._lock:
            return self._data[key]

    def stamp(self, *keys: str) -> tuple:
        """Changes if any of these collections was written (or the whole store restored) since the last call."""
        return tuple(self.versions.get(k, 0) for k in (*keys, "*"))

    def _guard(self, key: str, value):
        """Leads of people whose data was erased can never come back (app/privacy.py), whatever path saves them."""
        if key == "leads" and self._data.get("suppressed_hashes"):
            return guard_leads(self._data["leads"], value, set(self._data["suppressed_hashes"]))
        if key == "audit":                  # every new change-log row is hash-chained here, under the lock (app/audit_chain.py)
            from .audit_chain import seal
            return seal(self._data.get("audit") or [], value)
        return value

    def write(self, key: str, value) -> None:
        with self._lock:
            before = self._data.get(key)
            self._data[key] = self._guard(key, value)
            self.versions[key] = self.versions.get(key, 0) + 1
            self._save()
            after = self._data[key]
        self._observe(key, before, after)

    def update(self, key: str, change):
        """Replace a collection with change(current) atomically; `change` must not call the store."""
        with self._lock:
            before = self._data[key]
            current = json.loads(json.dumps(before))
            self._data[key] = self._guard(key, change(current))
            self.versions[key] = self.versions.get(key, 0) + 1
            self._save()
            after = self._data[key]
            out = json.loads(json.dumps(after))
        self._observe(key, before, after)
        return out

    def _observe(self, key: str, before, after) -> None:
        """Outside the lock: tell the lead webhook what changed (it only reads both lists and queues events)."""
        if key == "leads" and self.lead_observer is not None and before is not after:
            try:
                self.lead_observer(self, before, after)
            except Exception as exc:          # noqa: BLE001 - a webhook problem must never fail the save that caused it
                print(f"lead observer failed: {type(exc).__name__}")

    def update_lead(self, lead_id: str, change):
        """Change one lead on its latest saved copy, atomically. `change(lead)` returns the new lead (or None to keep it).

        Returns the saved lead, or None when no lead has that id. Use this instead of reading every lead, editing one
        and writing them all back, which would undo changes the sending engine made in the meantime.
        """
        result = {}

        def apply(leads: list) -> list:
            out = []
            for lead in leads:
                if lead["id"] == lead_id:
                    changed = change(json.loads(json.dumps(lead)))
                    if changed is not None:
                        from .first_touch import stamp      # owner's first touch stops the speed-to-lead clock
                        changed = stamp(lead, changed)
                    lead = changed if changed is not None else lead
                    result["lead"] = lead
                out.append(lead)
            return out
        saved = self.update("leads", apply)
        if "lead" not in result:
            return None
        return next((lead for lead in saved if lead["id"] == lead_id), result["lead"])

    def add_leads(self, new_leads: list) -> list:
        """Append leads whose dedupe key is not already taken, atomically. Returns the leads actually added."""
        added = []

        from .accounts import account_of_lead, ws_account_map
        amap = ws_account_map(self._data.get("settings") or {})       # dedupe keys are unique within one account

        def apply(leads: list) -> list:
            seen = {(account_of_lead(amap, lead), lead.get("dedupe_key")) for lead in leads}
            for lead in new_leads:
                key = (account_of_lead(amap, lead), lead.get("dedupe_key"))
                if key not in seen:
                    seen.add(key)
                    added.append(lead)
            return [*leads, *added]
        saved = {lead["id"] for lead in self.update("leads", apply)}
        return [lead for lead in added if lead["id"] in saved]        # an erased person is never added back

    def patch_leads(self, patches: dict) -> None:
        """Apply small changes to leads by id on top of their latest saved state.

        patches = {lead_id: {"set": {...}, "events": [...]}}. Used after slow work (sending, website lookups) so
        a reply or unsubscribe saved in the meantime is not overwritten. Email and phone are only filled if empty.
        """
        def apply(leads: list) -> list:
            out = []
            for lead in leads:
                patch = patches.get(lead["id"])
                if not patch:
                    out.append(lead)
                    continue
                changes = {k: v for k, v in patch.get("set", {}).items() if k not in ("email", "phone", "dedupe_key") or not lead.get(k if k != "dedupe_key" else "email")}
                out.append({**lead, **changes, "timeline": [*lead["timeline"], *patch.get("events", [])]})
            return out
        self.update("leads", apply)
