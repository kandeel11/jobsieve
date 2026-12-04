"""data/seen_jobs.json: the jobs already sent, the ones already turned down, and a few dates.

The workflow commits this file after every run, so a job is never emailed twice and a job
that cost a request to judge is not fetched again for a while.
"""

import datetime
import json
from pathlib import Path
from typing import Any, Dict

SENT_RETENTION_DAYS = 90
REJECTED_RETENTION_DAYS = 14

Seen = Dict[str, Any]


def load(path: Path) -> Seen:
    data: Seen = {}
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(f"[WARN] Could not read {path.name} ({exc}), starting fresh.")
            data = {}
    for key in ("ids", "signatures", "rejected", "meta"):
        if not isinstance(data.get(key), dict):
            data[key] = {}
    return data


def prune(seen: Seen, now: datetime.datetime) -> Seen:
    """Forget sent jobs after SENT_RETENTION_DAYS and rejections after REJECTED_RETENTION_DAYS
    (a rejected job is judged again then, in case the rules changed)."""
    def keep(entries: Dict[str, Any], days: int) -> Dict[str, Any]:
        cutoff = (now - datetime.timedelta(days=days)).isoformat()
        return {k: v for k, v in entries.items() if v.get("seen_at", "9999") >= cutoff}

    seen["ids"] = keep(seen["ids"], SENT_RETENTION_DAYS)
    seen["signatures"] = keep(seen["signatures"], SENT_RETENTION_DAYS)
    seen["rejected"] = keep(seen["rejected"], REJECTED_RETENTION_DAYS)
    return seen


def save(seen: Seen, path: Path, now: datetime.datetime) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(prune(seen, now), f, ensure_ascii=False, indent=2)
        f.write("\n")


def remember_sent(seen: Seen, job: Dict[str, Any], now_iso: str) -> None:
    seen["ids"][job["id"]] = {"title": job["title"], "company": job["company"], "source": job.get("source", ""),
                              "url": job["url"], "seen_at": now_iso}
    seen["signatures"][job["signature"]] = {"title": job["title"], "company": job["company"], "seen_at": now_iso}


def remember_rejected(seen: Seen, job: Dict[str, Any], reason: str, now_iso: str) -> None:
    seen["rejected"][job["id"]] = {"title": job["title"], "company": job["company"], "reason": reason, "seen_at": now_iso}
