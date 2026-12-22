"""LinkedIn's public guest job search (no account).

Scraping LinkedIn is against its User Agreement: read the warning in the README before you
turn this on. Searches come from sources/plan.py and run best first (see search_order.py);
descriptions are read one job at a time, later, only for jobs whose title passes.
"""

from typing import Dict, List
from urllib.parse import urlencode

import requests
from bs4 import BeautifulSoup

from jobsieve import search_order
from jobsieve.sieve import normalize_text
from jobsieve.sources import base, plan
from jobsieve.sources.base import Context, Job

NAME = "LinkedIn"
SEARCH_URL = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
POSTING_URL = "https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{job_id}"
# Seconds between search pages, after a blocked page too. At 1.2 s LinkedIn refused 1 to 6 of
# 10 searches a run, at scattered positions: a rate limit, not a block of the later searches.
# seen_jobs.json meta "linkedin_blocks" keeps the count per run with the delay it used.
PAGE_DELAY = 3.0


def parse_search_page(page_html: str) -> List[Job]:
    """Job cards from one page of guest search results (ten per page)."""
    jobs: List[Job] = []
    for card in BeautifulSoup(page_html, "html.parser").find_all("li"):
        base_card = card.find("div", attrs={"data-entity-urn": True})
        if not base_card:
            continue
        raw_id = base_card["data-entity-urn"].rsplit(":", 1)[-1]
        title_el = card.find("h3", class_=lambda c: c and "base-search-card__title" in c)
        title = normalize_text(title_el.get_text()) if title_el else ""
        if not raw_id.isdigit() or not title:
            continue
        company_el = card.find("h4", class_=lambda c: c and "base-search-card__subtitle" in c)
        loc_el = card.find("span", class_=lambda c: c and "job-search-card__location" in c)
        time_el = card.find("time")
        jobs.append(base.job(
            NAME, f"linkedin:{raw_id}", raw_id, title,
            normalize_text(company_el.get_text()) if company_el else "Unknown Company",
            normalize_text(loc_el.get_text()) if loc_el else "",
            f"https://www.linkedin.com/jobs/view/{raw_id}/",
            posted_ago=normalize_text(time_el.get_text()) if time_el else "",
            posted_date=time_el.get("datetime", "") if time_el else "",
        ))
    return jobs


def parse_posting(page_html: str) -> str:
    soup = BeautifulSoup(page_html, "html.parser")
    desc = soup.find("div", class_=lambda c: c and ("show-more-less-html__markup" in c or "description__text" in c))
    return normalize_text(desc.get_text(" ")) if desc else ""


def fetch_description(session: requests.Session, raw_id: str) -> str:
    """The job's public description, or "" when it could not be read."""
    resp, _ = base.http_get(POSTING_URL.format(job_id=raw_id), session=session, retries=2, backoff=2.5, timeout=10)
    return parse_posting(resp.text) if resp is not None else ""


def scrape(ctx: Context, session: requests.Session) -> List[Job]:
    """Recent jobs for each search, best first. Each job lists in "searches" the searches that
    found it; `ctx.search_log(NAME)` gets the pages each search read and the ones refused."""
    searches = search_order.order_searches(plan.linkedin_searches(ctx.profile), ctx.search_stats.get(NAME, {}))
    print("[INFO] LinkedIn search order (best first): " + "; ".join(search.key for search in searches))
    log = ctx.search_log(NAME)
    log.searches = len(searches)
    jobs: List[Job] = []
    by_id: Dict[str, Job] = {}
    failed: List[str] = []
    seconds = max(3600, ctx.lookback_hours * 3600)

    for position, search in enumerate(searches, 1):
        key = search.key
        for page in range(search.pages):
            params = {"keywords": search.keywords, "location": search.location, "f_TPR": f"r{seconds}",
                      "sortBy": "DD", "start": page * 10}
            if search.remote_only:
                params["f_WT"] = "2"
            resp, error = base.http_get(f"{SEARCH_URL}?{urlencode(params)}", session=session)
            if resp is None:
                failed.append(f"{key}: {error}")
                log.blocked.append(key)
                print(f"[WARN] LinkedIn search {position} of {len(searches)} blocked: {key} ({error})")
                base.pause(PAGE_DELAY)
                break
            log.page_read(key)
            found = parse_search_page(resp.text)
            for item in found:
                known = by_id.get(item["id"], item)
                known["location"] = base.mark_remote(known["location"], search.remote_only)
                if known is not item:
                    if key not in known["searches"]:
                        known["searches"].append(key)
                    continue
                item["searches"] = [key]
                by_id[item["id"]] = item
                jobs.append(item)
            base.pause(PAGE_DELAY)
            if len(found) < 10:  # the last page
                break

    # A block page also answers 200, so nothing at all across every search is a warning sign.
    ctx.health.record_requests(NAME, len(jobs), failed, len(searches), empty_note="returned no jobs, possibly blocked")
    return jobs
