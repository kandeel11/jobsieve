"""Job boards with a public feed: Remotive, RemoteOK, WeWorkRemotely, Himalayas (remote jobs
only) and Arbeitnow (mostly on-site in Germany). None needs a key."""

import datetime
import email.utils
import hashlib
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional, Set
from urllib.parse import urlencode

from jobsieve.sieve import normalize_text
from jobsieve.sources import base, plan
from jobsieve.sources.base import STATUS_FAILED, STATUS_OK, Context, Job


def _read_json(ctx: Context, name: str, url: str) -> Optional[Any]:
    resp, error = base.http_get(url, timeout=12)
    if resp is None:
        ctx.health.record(name, STATUS_FAILED, 0, error)
        return None
    try:
        return resp.json()
    except ValueError:
        ctx.health.record(name, STATUS_FAILED, 0, "bad JSON")
        return None


# ------------------------------------------------------------------ Remotive

def parse_remotive(data: Dict[str, Any], cutoff: datetime.datetime) -> List[Job]:
    jobs: List[Job] = []
    for item in data.get("jobs") or []:
        posted = item.get("publication_date", "")
        if not base.is_recent(posted, cutoff):
            continue
        raw_id = str(item.get("id", ""))
        jobs.append(base.job(
            "Remotive", f"remotive:{raw_id}", raw_id, normalize_text(item.get("title", "")),
            normalize_text(item.get("company_name", "")) or "Remote Company",
            normalize_text(item.get("candidate_required_location", "")), item.get("url", ""),
            description=base.html_to_text(item.get("description", "")), remote_hint=True, posted_date=posted,
        ))
    return jobs


def scrape_remotive(ctx: Context) -> List[Job]:
    search = ctx.profile.stack.search
    params = {"category": search.get("remotive_category", "software-development")}
    if search.get("remotive"):
        params["search"] = search["remotive"]
    query = urlencode(params)
    data = _read_json(ctx, "Remotive", f"https://remotive.com/api/remote-jobs?{query}")
    if data is None:
        return []
    jobs = parse_remotive(data, ctx.cutoff)
    ctx.health.record("Remotive", STATUS_OK, len(jobs))
    return jobs


# ------------------------------------------------------------------ RemoteOK

def parse_remoteok(items: List[Any], cutoff: datetime.datetime) -> List[Job]:
    jobs: List[Job] = []
    cutoff_ts = cutoff.timestamp()
    for item in items:
        if not isinstance(item, dict) or "id" not in item:
            continue  # the first entry is a legal notice
        epoch = float(item.get("epoch", 0) or 0)
        if epoch and epoch < cutoff_ts:
            continue
        raw_id = str(item.get("id"))
        description = base.html_to_text(item.get("description", "")) + " " + " ".join(item.get("tags") or [])
        jobs.append(base.job(
            "RemoteOK", f"remoteok:{raw_id}", raw_id, normalize_text(item.get("position", "")),
            normalize_text(item.get("company", "")) or "Remote Company",
            normalize_text(item.get("location", "") or ""), item.get("url", ""),
            description=description, remote_hint=True, posted_date=item.get("date", ""),
        ))
    return jobs


def scrape_remoteok(ctx: Context) -> List[Job]:
    data = _read_json(ctx, "RemoteOK", f"https://remoteok.com/api?tag={ctx.profile.stack.search['remoteok_tag']}")
    if data is None:
        return []
    jobs = parse_remoteok(data if isinstance(data, list) else [], ctx.cutoff)
    ctx.health.record("RemoteOK", STATUS_OK, len(jobs))
    return jobs


# ------------------------------------------------------------------ WeWorkRemotely

def parse_wwr_feed(xml_text: str, ctx: Context) -> List[Job]:
    jobs: List[Job] = []
    for item in ET.fromstring(xml_text).findall("./channel/item"):
        raw_title = normalize_text(item.findtext("title") or "")
        link = normalize_text(item.findtext("link") or "")
        posted = normalize_text(item.findtext("pubDate") or "")
        if not raw_title or not link:
            continue
        try:
            when = email.utils.parsedate_to_datetime(posted)
            if when.tzinfo is None:
                when = when.replace(tzinfo=datetime.timezone.utc)
            if when < ctx.cutoff:
                continue
        except (TypeError, ValueError):
            pass
        # Titles look like "Company: Job Title".
        company, _, title = raw_title.partition(":")
        if not title:
            company, title = "Remote Company", raw_title
        description = base.html_to_text(item.findtext("description") or "")
        if not ctx.sieve.mentions_stack(title, description):
            continue
        raw_id = hashlib.md5(link.encode("utf-8")).hexdigest()[:12]
        jobs.append(base.job(
            "WeWorkRemotely", f"wwr:{raw_id}", raw_id, normalize_text(title), normalize_text(company),
            normalize_text(item.findtext("region") or ""), link,
            description=description, remote_hint=True, posted_date=posted,
        ))
    return jobs


def scrape_weworkremotely(ctx: Context) -> List[Job]:
    feeds = list(ctx.profile.stack.search["wwr"])
    jobs: List[Job] = []
    seen: Set[str] = set()
    errors: List[str] = []
    for category in feeds:
        resp, error = base.http_get(f"https://weworkremotely.com/categories/{category}.rss", timeout=12)
        if resp is None:
            errors.append(f"{category}: {error}")
            continue
        try:
            found = parse_wwr_feed(resp.text, ctx)
        except ET.ParseError:
            errors.append(f"{category}: bad RSS")
            continue
        for item in found:
            if item["id"] not in seen:
                seen.add(item["id"])
                jobs.append(item)
    ctx.health.record_requests("WeWorkRemotely", len(jobs), errors, len(feeds), unit="feeds")
    return jobs


# ------------------------------------------------------------------ Arbeitnow

def parse_arbeitnow(data: Dict[str, Any], ctx: Context) -> List[Job]:
    jobs: List[Job] = []
    cutoff_ts = ctx.cutoff.timestamp()
    for item in data.get("data") or []:
        created = item.get("created_at") or 0
        if created and created < cutoff_ts:
            continue
        slug = item.get("slug", "")
        title = normalize_text(item.get("title", ""))
        description = base.html_to_text(item.get("description", "")) + " " + " ".join(item.get("tags") or [])
        # The feed has every kind of job, warehouse work included.
        if not ctx.sieve.mentions_stack(title, description):
            continue
        location = normalize_text(item.get("location", ""))
        if item.get("remote") and location:
            location += " (remote)"
        jobs.append(base.job(
            "Arbeitnow", f"arbeitnow:{slug}", slug, title, normalize_text(item.get("company_name", "")) or "Company",
            location, item.get("url", ""), description=description,
        ))
    return jobs


def scrape_arbeitnow(ctx: Context) -> List[Job]:
    data = _read_json(ctx, "Arbeitnow", "https://www.arbeitnow.com/api/job-board-api")
    if data is None:
        return []
    jobs = parse_arbeitnow(data, ctx)
    ctx.health.record("Arbeitnow", STATUS_OK, len(jobs))
    return jobs


# ------------------------------------------------------------------ Himalayas

HIMALAYAS_MAX_PAGES = 2


def himalayas_location(countries: List[str], home_name: str) -> Optional[str]:
    """Where a Himalayas job can be done from, worded for the location rules, or None.

    Himalayas lists remote jobs with the countries a candidate may live in. Joining that
    list would put a job open to 148 countries into your home group (or the relocation
    group), so it is reduced to what matters for someone living at home.
    """
    if not countries:
        return "Worldwide"
    if home_name not in countries:
        return None
    if len(countries) == 1:
        return f"{home_name} (remote)"
    return "Remote"


def parse_himalayas(data: Dict[str, Any], cutoff: datetime.datetime, home_name: str) -> List[Job]:
    jobs: List[Job] = []
    cutoff_ts = cutoff.timestamp()
    for item in data.get("jobs") or []:
        if (item.get("pubDate") or 0) < cutoff_ts:
            continue
        location = himalayas_location(item.get("locationRestrictions") or [], home_name)
        if location is None:
            continue
        guid = item.get("guid") or ""
        # ".../companies/<company>/jobs/<job>": the job slug alone repeats across companies.
        key = guid.rstrip("/").split("/companies/", 1)[-1].replace("/jobs/", "/")
        jobs.append(base.job(
            "Himalayas", f"himalayas:{key}", guid, normalize_text(item.get("title", "")),
            normalize_text(item.get("companyName", "")) or "Remote Company", location,
            item.get("applicationLink") or guid, description=base.html_to_text(item.get("description", "")),
            remote_hint=True,
            posted_date=datetime.datetime.fromtimestamp(item["pubDate"], datetime.timezone.utc).isoformat(),
        ))
    return jobs


def scrape_himalayas(ctx: Context) -> List[Job]:
    """The search takes one country and also returns jobs open worldwide. Its "recent" order
    is loose, so every page is filtered by date instead of stopping at the first old job."""
    queries = plan.himalayas_queries(ctx.profile)
    home = ctx.profile.home.name
    jobs: List[Job] = []
    seen: Set[str] = set()
    errors: List[str] = []
    for query in queries:
        for page in range(1, HIMALAYAS_MAX_PAGES + 1):
            params = {"q": query, "country": home, "sort": "recent", "page": page}
            resp, error = base.http_get(f"https://himalayas.app/jobs/api/search?{urlencode(params)}")
            if resp is None:
                errors.append(f"{query}: {error}")
                break
            try:
                data = resp.json()
            except ValueError:
                errors.append(f"{query}: bad JSON")
                break
            for item in parse_himalayas(data, ctx.cutoff, home):
                if item["id"] not in seen:
                    seen.add(item["id"])
                    jobs.append(item)
            base.pause(1.0)
            if len(data.get("jobs") or []) < (data.get("limit") or 20):
                break
    ctx.health.record_requests("Himalayas", len(jobs), errors, len(queries))
    return jobs


REMOTE_ONLY = [
    ("Remotive", scrape_remotive), ("RemoteOK", scrape_remoteok),
    ("WeWorkRemotely", scrape_weworkremotely), ("Himalayas", scrape_himalayas),
]
