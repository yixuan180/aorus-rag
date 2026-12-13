"""Stage 5 - Audit & explainability: one JSON line per request."""
from __future__ import annotations

import hashlib
import json
import time
import uuid
from pathlib import Path


class AuditLog:
    def __init__(self, path: str | Path | None = "logs/audit.jsonl", redact: bool = False):
        self.path = Path(path) if path else None
        self.redact = redact
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    def new_record(self, query: str) -> dict:
        return {
            "request_id": uuid.uuid4().hex[:12],
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "query": hashlib.sha256(query.encode()).hexdigest()[:16] if self.redact else query,
            "stages": [],
        }

    @staticmethod
    def stage(rec: dict, name: str, decision: str, category: str = "", reason: str = "",
              latency_ms: float = 0.0, **extra) -> None:
        rec["stages"].append({"stage": name, "decision": decision, "category": category,
                              "reason": reason, "latency_ms": round(latency_ms, 3), **extra})

    def write(self, rec: dict) -> None:
        if self.path:
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
