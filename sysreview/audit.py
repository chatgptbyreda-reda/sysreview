"""Append-only audit log.

Every decision the tool or the author makes is written as one JSON line with a
UTC timestamp, who made it, what was decided, and what it applied to. Journals
and reviewers ask for this trail; it is cheap to keep and impossible to
reconstruct later.
"""

import json
import os
import uuid
from datetime import datetime, timezone


class AuditLog:
    def __init__(self, path):
        self.path = path

    def _entry(self, actor, action, subject, detail):
        return {
            "id": str(uuid.uuid4()),
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "actor": actor,
            "action": action,
            "subject": subject,
            "detail": detail or {},
        }

    def record(self, actor, action, subject="", detail=None):
        entry = self._entry(actor, action, subject, detail)
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
        return entry

    def entries(self):
        if not os.path.exists(self.path):
            return []
        with open(self.path, encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]

    def decisions(self, subject=""):
        found = [e for e in self.entries() if e["action"].startswith("decision")]
        if subject:
            found = [e for e in found if e["subject"] == subject]
        return found
