"""Google for Jobs through JSearch (RapidAPI). Optional: needs JSEARCH_RAPIDAPI_KEY.

Google's index holds boards that block servers when read directly (Indeed, Glassdoor,
Wuzzuf, Bayt, ...). The free plan is small, so this source is read once a day only.
"""

import hashlib
from typing import Any, Dict, List

from jobsieve.sieve import normalize_text
from jobsieve.sources import base, plan
from jobsieve.sources.base import STATUS_SKIPPED, Context, Job

NAME = "Google Jobs"


def due(meta: Dict[str, Any], today: str) -> bool:
    """True on the first run of the day (in your own time zone)."""
    return meta.get("last_google_jobs_date") != today


def location(item: Dict[str, Any], ctx: Context, assume_country: str = "") -> str:
    """One readable location from a result.

    Google often gives only a city in the local language plus the site it came from
    ("مدينة ٦ أكتوبر • عبر Wuzzuf") and no country. `assume_country` is the country the query
    asked for, added when the result names no place the location rules recognise.
    """
    text = normalize_text((item.get("job_location") or "").split("•")[0])
    city = normalize_text(item.get("job_city") or "")
    code = normalize_text(item.get("job_country") or "")
    country = ctx.country_name(code) if code else ""

    parts = [text or city]
    if country and country.lower() not in text.lower():
        parts.append(country)
    text = ", ".join(p for p in parts if p)

    if assume_country and ctx.sieve.classify_location(text)[0] is None:
        text = ", ".join(p for p in [text, assume_country] if p)
    return text


def parse(items: List[Dict[str, Any]], ctx: Context, assume_country: str = "") -> List[Job]:
    jobs: List[Job] = []
    for item in items:
        title = normalize_text(item.get("job_title", ""))
        if not title:
            continue
        place = location(item, ctx, assume_country)
        raw_id = str(item.get("job_id") or "") or hashlib.md5(title.encode()).hexdigest()[:12]
        jobs.append(base.job(
            normalize_text(item.get("job_publisher") or NAME), f"gjobs:{hashlib.md5(raw_id.encode()).hexdigest()[:14]}",
            raw_id, title, normalize_text(item.get("employer_name") or "") or "Company",
            base.mark_remote(place, item.get("job_is_remote")),
            item.get("job_apply_link") or item.get("job_google_link") or "",
            description=normalize_text(item.get("job_description") or ""),
            remote_hint=bool(item.get("job_is_remote")) and not place,
            posted_ago=normalize_text(item.get("job_posted_at") or ""),
            posted_date=item.get("job_posted_at_datetime_utc") or "",
        ))
    return jobs


def scrape(ctx: Context) -> List[Job]:
    key = ctx.secrets.jsearch_key
    if not key:
        ctx.health.record(NAME, STATUS_SKIPPED, note="no API key")
        return []
    headers = {"X-RapidAPI-Key": key, "X-RapidAPI-Host": "jsearch.p.rapidapi.com"}
    queries = plan.google_queries(ctx.profile)
    posted = "3days" if ctx.lookback_hours <= 72 else "week"
    jobs: List[Job] = []
    errors: List[str] = []
    for query in queries:
        params = {"query": query.query, "page": "1", "num_pages": "1", "country": query.country, "date_posted": posted}
        # No retries: every attempt spends a request of a small monthly quota.
        resp, error = base.http_get("https://jsearch.p.rapidapi.com/search-v2", retries=1, headers=headers, params=params)
        if resp is None:
            errors.append("monthly quota used up (HTTP 429)" if error == "HTTP 429" else error)
            continue
        try:
            payload = resp.json().get("data", {})
        except ValueError:
            errors.append("bad JSON")
            continue
        items = payload.get("jobs", []) if isinstance(payload, dict) else (payload or [])
        jobs += parse(items, ctx, query.assume_country)
    ctx.health.record_requests(NAME, len(jobs), errors, len(queries), unit="queries")
    return jobs
