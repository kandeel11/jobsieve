"""What every source shares: the HTTP client, the source health report and the run context."""

import datetime
import re
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import requests
from bs4 import BeautifulSoup

from jobsieve.catalog import Catalog, Country
from jobsieve.profile import Profile, Secrets
from jobsieve.sieve import Sieve, normalize_text

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/128.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

STATUS_OK, STATUS_PARTIAL, STATUS_FAILED, STATUS_SKIPPED = "ok", "partial", "failed", "skipped"

Job = Dict[str, Any]


class SourceHealth:
    """What each source did this run, so a broken source is visible instead of silent."""

    def __init__(self) -> None:
        self.entries: List[Dict[str, Any]] = []

    def record(self, name: str, status: str, fetched: int = 0, note: str = "") -> None:
        self.entries.append({"name": name, "status": status, "fetched": fetched, "note": note})
        if status in (STATUS_PARTIAL, STATUS_FAILED):
            print(f"[WARN] {name}: {status} ({note})")

    def record_requests(self, name: str, jobs: int, errors: List[str], total: int, unit: str = "searches",
                        empty_note: str = "") -> None:
        """One entry for a source that made `total` requests, `errors` of which failed.

        `empty_note`, when given, marks a run where every request answered but none held a job:
        for a scraped page that usually means a block page or a new layout, not a quiet day.
        """
        if not errors and not jobs and empty_note:
            self.record(name, STATUS_PARTIAL, 0, empty_note)
        elif not errors:
            self.record(name, STATUS_OK, jobs)
        elif len(errors) >= total:
            self.record(name, STATUS_FAILED, 0, errors[0].rsplit(": ", 1)[-1])
        else:
            self.record(name, STATUS_PARTIAL, jobs, f"{jobs} jobs, {len(errors)} of {total} {unit} failed")

    @property
    def attempted(self) -> List[Dict[str, Any]]:
        return [e for e in self.entries if e["status"] != STATUS_SKIPPED]

    @property
    def problems(self) -> List[Dict[str, Any]]:
        return [e for e in self.entries if e["status"] in (STATUS_PARTIAL, STATUS_FAILED)]

    @property
    def failures(self) -> List[Dict[str, Any]]:
        return [e for e in self.entries if e["status"] == STATUS_FAILED]

    @property
    def all_failed(self) -> bool:
        attempted = self.attempted
        return bool(attempted) and all(e["status"] == STATUS_FAILED for e in attempted)

    def as_text(self) -> str:
        icons = {STATUS_OK: "✅", STATUS_PARTIAL: "⚠️", STATUS_FAILED: "❌", STATUS_SKIPPED: "⏭️"}
        parts = []
        for e in self.entries:
            detail = str(e["fetched"]) if e["status"] == STATUS_OK else (e["note"] or e["status"])
            parts.append(f"{icons[e['status']]} {e['name']}: {detail}")
        return " · ".join(parts)


@dataclass
class SearchLog:
    """What one source's searches did this run, for the search order and the yield report."""

    searches: int = 0  # searches in the plan
    requests: Dict[str, int] = field(default_factory=dict)  # pages read per search; blocked pages not counted
    blocked: List[str] = field(default_factory=list)  # searches refused, in the order they ran

    def page_read(self, key: str) -> None:
        self.requests[key] = self.requests.get(key, 0) + 1


@dataclass
class Context:
    """Everything a source needs for one run.

    `search_stats` (source name -> numbers per search, from seen_jobs.json) goes in; each
    source that keeps such numbers fills its `search_log` on the way out.
    """

    sieve: Sieve
    catalog: Catalog
    health: SourceHealth
    lookback_hours: int = 24
    secrets: Secrets = field(default_factory=Secrets)
    now: datetime.datetime = field(default_factory=lambda: datetime.datetime.now(datetime.timezone.utc))
    search_stats: Dict[str, Dict[str, Dict[str, float]]] = field(default_factory=dict)
    search_logs: Dict[str, SearchLog] = field(default_factory=dict)

    def search_log(self, source: str) -> SearchLog:
        return self.search_logs.setdefault(source, SearchLog())

    @property
    def profile(self) -> Profile:
        return self.sieve.profile

    @property
    def cutoff(self) -> datetime.datetime:
        """Oldest posting date the boards keep: up to a day more than the look-back. Boards often
        list a job hours after it was posted, and seen_jobs.json drops the repeats."""
        return self.now - datetime.timedelta(hours=self.lookback_hours + min(self.lookback_hours, 24))

    def country_name(self, code: str) -> str:
        """"eg" -> "Egypt"; a code the catalog does not know stays as it is, upper-cased."""
        country: Optional[Country] = self.catalog.countries.get((code or "").upper())
        return country.name if country else (code or "").upper()

    def worth_reading(self, title: str, location: str, description: str) -> bool:
        """Boards that list every department: keep jobs naming your stack, and anything at home."""
        return self.sieve.mentions_stack(title, description) or self.sieve.is_home(location)


def http_get(url: str, *, session: Optional[requests.Session] = None, retries: int = 3,
             backoff: float = 3.0, timeout: int = 15, **kwargs: Any) -> Tuple[Optional[requests.Response], str]:
    """GET with retries on 429 and 5xx. Returns (response, "") or (None, why it failed)."""
    client = session or requests
    kwargs.setdefault("headers", HEADERS)
    error = "no response"
    for attempt in range(retries):
        try:
            resp = client.get(url, timeout=timeout, **kwargs)
        except requests.RequestException as exc:
            error = type(exc).__name__
        else:
            if resp.status_code == 200:
                return resp, ""
            error = f"HTTP {resp.status_code}"
            if resp.status_code != 429 and resp.status_code < 500:
                return None, error
        if attempt < retries - 1:
            pause(backoff * (attempt + 1))
    return None, error


def pause(seconds: float) -> None:
    """Wait between requests (replaced by a no-op in tests)."""
    time.sleep(seconds)


def html_to_text(fragment: str) -> str:
    text = BeautifulSoup(fragment or "", "html.parser").get_text(" ")
    # Some boards escape the markup once more ("&lt;strong&gt;5+&lt;/strong&gt; years"), so the
    # first reading gives markup again: 122 of 900 Arbeitnow jobs, 2026-12-22.
    if re.search(r"</\w+>", text):
        text = BeautifulSoup(text, "html.parser").get_text(" ")
    return normalize_text(text)


def parse_time(stamp: str) -> Optional[datetime.datetime]:
    """An ISO timestamp as an aware datetime, or None when it cannot be read."""
    try:
        when = datetime.datetime.fromisoformat((stamp or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=datetime.timezone.utc)


def is_recent(stamp: str, cutoff: datetime.datetime) -> bool:
    """True when an ISO timestamp is at or after `cutoff`, or cannot be read."""
    when = parse_time(stamp)
    return when is None or when >= cutoff


def mark_remote(location: str, is_remote: Any) -> str:
    """"Berlin" -> "Berlin (remote)" when the source says the job is remote. The text of the job
    often does not repeat it, and the sieve reads it here."""
    return f"{location} (remote)" if is_remote and location and "remote" not in location.lower() else location


def job(source: str, job_id: str, raw_id: str, title: str, company: str, location: str, url: str,
        description: Optional[str] = None, remote_hint: bool = False, posted_date: str = "",
        posted_ago: str = "") -> Job:
    """One candidate job, the same shape from every source. A job without `description`
    has its description read later, and only if its title passes."""
    item: Job = {
        "id": job_id, "raw_id": raw_id, "source": source, "title": title, "company": company,
        "location": location, "remote_hint": remote_hint, "posted_ago": posted_ago,
        "posted_date": posted_date, "url": url,
    }
    if description is not None:
        item["description"] = description
    return item
