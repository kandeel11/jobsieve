"""Talent.com, one search page per country site (eg.talent.com, de.talent.com, ...).

Talent.com gathers jobs from many boards, including some that block servers when read
directly. The search page has only a snippet; the full description comes from the
schema.org JobPosting on each job page, read later and only for jobs whose title passes.
Each job lists in "searches" the searches that found it, for the yield report.
"""

import datetime
import json
from typing import Dict, List
from urllib.parse import urlencode

import requests
from bs4 import BeautifulSoup

from jobsieve.sieve import normalize_text
from jobsieve.sources import base, plan
from jobsieve.sources.base import Context, Job

NAME = "Talent.com"


def location(raw: str, ctx: Context) -> str:
    """Talent.com ends a location with a country code in either case ("Cairo, C, eg").
    Codes the catalog knows are spelled out so the location rules recognise them; the rest
    stay as they are, so a "US" job never reads as somewhere else."""
    text = normalize_text(raw)
    head, _, last = text.rpartition(",")
    code = last.strip()
    if len(code) == 2 and code.isalpha():
        name = ctx.country_name(code)
        text = f"{head.strip()}, {name}" if head.strip() else name
    return text


def _class_starts(prefix: str):
    """Match a CSS-module class such as "JobCard_title__X32Qk" without its build hash."""
    return lambda c: bool(c) and any(part.startswith(prefix) for part in c.split())


def parse_search(page_html: str, site: str, ctx: Context) -> List[Job]:
    jobs: List[Job] = []
    soup = BeautifulSoup(page_html, "html.parser")
    for card in soup.find_all("div", attrs={"data-new-id": True}):
        raw_id = str(card["data-new-id"]).strip()
        title_el = card.find(class_=_class_starts("JobCard_title__"))
        if not raw_id.isdigit() or not title_el:
            continue
        company_el = card.find(class_=_class_starts("JobCard_company__"))
        location_el = card.find(class_=_class_starts("JobCard_location__"))
        time_el = card.find("time")
        jobs.append(base.job(
            NAME, f"talent:{raw_id}", raw_id, normalize_text(title_el.get_text()),
            (normalize_text(company_el.get_text()) if company_el else "") or "Company",
            location(location_el.get_text(), ctx) if location_el else "",
            f"https://{site}.talent.com/view?id={raw_id}",
            posted_date=time_el.get("datetime", "") if time_el else "",
        ))
    return jobs


def parse_job_page(page_html: str) -> str:
    """The full description from the page's schema.org JobPosting, or from the description
    block on sites that have no JobPosting (ae.talent.com), or ""."""
    soup = BeautifulSoup(page_html, "html.parser")
    posting = _job_posting_description(soup)
    if posting:
        return posting
    # The text sits under a "Job description" label written in the site's language.
    box = soup.find(class_=_class_starts("styles_jobInfoContent"))
    return base.html_to_text(str(box)) if box is not None else ""


def _job_posting_description(soup: BeautifulSoup) -> str:
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "")
        except ValueError:
            continue
        stack = [data]
        while stack:
            node = stack.pop()
            if isinstance(node, dict):
                if node.get("@type") == "JobPosting":
                    return base.html_to_text(node.get("description", ""))
                stack.extend(node.values())
            elif isinstance(node, list):
                stack.extend(node)
    return ""


def fetch_description(session: requests.Session, url: str) -> str:
    resp, _ = base.http_get(url, session=session, retries=2, backoff=2.5, timeout=15)
    return parse_job_page(resp.text) if resp is not None else ""


def scrape(ctx: Context) -> List[Job]:
    searches = plan.talent_searches(ctx.profile)
    # The site's date filter takes 1, 3 or 7 days. Three is the least: jobs are indexed late.
    days = 3 if ctx.lookback_hours <= 72 else 7
    cutoff = ctx.now - datetime.timedelta(days=days)
    log = ctx.search_log(NAME)
    log.searches = len(searches)
    jobs: List[Job] = []
    by_id: Dict[str, Job] = {}
    errors: List[str] = []

    for search in searches:
        site = search.country.talent_site
        params = {"k": search.keywords, "l": search.country.name, "date": str(days)}
        resp, error = base.http_get(f"https://{site}.talent.com/jobs?{urlencode(params)}", timeout=20)
        if resp is None:
            errors.append(f"{site}: {error}")
            log.blocked.append(search.key)
            continue
        log.page_read(search.key)
        for item in parse_search(resp.text, site, ctx):
            if not base.is_recent(item["posted_date"], cutoff):
                continue
            if item["id"] in by_id:
                if search.key not in by_id[item["id"]]["searches"]:
                    by_id[item["id"]]["searches"].append(search.key)
                continue
            item["searches"] = [search.key]
            by_id[item["id"]] = item
            jobs.append(item)
        base.pause(1.0)

    if searches:
        ctx.health.record_requests(NAME, len(jobs), errors, len(searches),
                                   empty_note="returned no jobs, page layout may have changed")
    else:
        ctx.health.record(NAME, base.STATUS_SKIPPED, note="no Talent.com site for your countries")
    return jobs
