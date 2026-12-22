"""Jobs companies post on their own hiring pages: Workable, Greenhouse, Ashby, SmartRecruiters.

Workable has one search across every company it hosts. Greenhouse, Ashby and SmartRecruiters
have none, so companies are read by board name: the ones the catalog lists for your
countries, remote companies that use your stack, and any you add in your profile.
"""

import html
from typing import Any, Callable, Dict, List, Tuple
from urllib.parse import urlencode

from jobsieve.sieve import normalize_text
from jobsieve.sources import base, plan
from jobsieve.sources.base import STATUS_SKIPPED, Context, Job

SMARTRECRUITERS_MAX_DETAILS = 25

Parser = Callable[[Any], List[Job]]


def parse_workable(data: Dict[str, Any], ctx: Context) -> List[Job]:
    jobs: List[Job] = []
    for item in data.get("jobs") or []:
        if not base.is_recent(item.get("created", ""), ctx.cutoff):
            continue
        place = item.get("location") or {}
        location = ", ".join(part for part in (place.get("city"), place.get("countryName")) if part)
        location = base.mark_remote(location, item.get("workplace") == "remote")
        description = base.html_to_text(" ".join(item.get(key) or "" for key in ("description", "requirementsSection")))
        title = normalize_text(item.get("title", ""))
        # The search is loose: ".net" in the Gulf also returns surgeons and CEOs.
        if not ctx.worth_reading(title, location, description):
            continue
        raw_id = str(item.get("id", ""))
        jobs.append(base.job(
            "Workable", f"workable:{raw_id}", raw_id, title,
            normalize_text((item.get("company") or {}).get("title", "")) or "Company", location,
            item.get("url", ""), description=description, posted_date=item.get("created", ""),
        ))
    return jobs


def parse_greenhouse(data: Dict[str, Any], board: str, ctx: Context) -> List[Job]:
    jobs: List[Job] = []
    for item in data.get("jobs") or []:
        posted = item.get("first_published") or item.get("updated_at") or ""
        if not base.is_recent(posted, ctx.cutoff):
            continue
        title = normalize_text(item.get("title", ""))
        location = normalize_text((item.get("location") or {}).get("name", ""))
        # Greenhouse sends the description as escaped HTML.
        description = base.html_to_text(html.unescape(item.get("content") or ""))
        if not ctx.worth_reading(title, location, description):
            continue
        raw_id = str(item.get("id", ""))
        jobs.append(base.job(
            "Greenhouse", f"greenhouse:{board}:{raw_id}", raw_id, title,
            normalize_text(item.get("company_name", "")) or board.title(), location,
            item.get("absolute_url", ""), description=description, posted_date=posted,
        ))
    return jobs


def parse_ashby(data: Dict[str, Any], board: str, ctx: Context) -> List[Job]:
    jobs: List[Job] = []
    for item in data.get("jobs") or []:
        if item.get("isListed") is False or not base.is_recent(item.get("publishedAt", ""), ctx.cutoff):
            continue
        title = normalize_text(item.get("title", ""))
        # "Cairo Office" names no country: the postal address does.
        address = (item.get("address") or {}).get("postalAddress") or {}
        location = ", ".join(part for part in (address.get("addressLocality"), address.get("addressCountry")) if part)
        # Not `isRemote`: it is true for hybrid jobs as well.
        location = base.mark_remote(location or normalize_text(item.get("location", "")), item.get("workplaceType") == "Remote")
        description = normalize_text(item.get("descriptionPlain") or "") or base.html_to_text(item.get("descriptionHtml", ""))
        if not ctx.worth_reading(title, location, description):
            continue
        raw_id = str(item.get("id", ""))
        jobs.append(base.job(
            "Ashby", f"ashby:{board}:{raw_id}", raw_id, title, board.title(), location,
            item.get("jobUrl", ""), description=description, posted_date=item.get("publishedAt", ""),
        ))
    return jobs


def _read_all(ctx: Context, name: str, requests_list: List[Tuple[str, str, Parser]]) -> List[Job]:
    """Fetch each (label, url, parse) and report the lot as one source."""
    if not requests_list:
        ctx.health.record(name, STATUS_SKIPPED, note="no companies for your countries")
        return []
    jobs: List[Job] = []
    seen = set()
    errors: List[str] = []
    for label, url, parse in requests_list:
        resp, error = base.http_get(url, timeout=20)
        if resp is None:
            errors.append(f"{label}: {error}")
            continue
        try:
            found = parse(resp.json())
        except ValueError:
            errors.append(f"{label}: bad JSON")
            continue
        for item in found:
            if item["id"] not in seen:
                seen.add(item["id"])
                jobs.append(item)
        base.pause(0.5)
    unit = "searches" if name == "Workable" else "boards"
    ctx.health.record_requests(name, len(jobs), errors, len(requests_list), unit=unit)
    return jobs


def scrape_workable(ctx: Context) -> List[Job]:
    workable = [
        (f"{s.keywords} / {s.country.name}",
         "https://jobs.workable.com/api/v1/jobs?" + urlencode({"query": s.keywords, "location": s.country.name, "day_range": 7}),
         lambda data: parse_workable(data, ctx))
        for s in plan.workable_searches(ctx.profile)
    ]
    return _read_all(ctx, "Workable", workable)


def scrape_greenhouse(ctx: Context) -> List[Job]:
    greenhouse = [
        (board, f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true",
         lambda data, board=board: parse_greenhouse(data, board, ctx))
        for board in plan.company_boards(ctx.profile)["greenhouse"]
    ]
    return _read_all(ctx, "Greenhouse", greenhouse)


def scrape_ashby(ctx: Context) -> List[Job]:
    ashby = [
        (board, f"https://api.ashbyhq.com/posting-api/job-board/{board}",
         lambda data, board=board: parse_ashby(data, board, ctx))
        for board in plan.company_boards(ctx.profile)["ashby"]
    ]
    return _read_all(ctx, "Ashby", ashby)


# ------------------------------------------------------------------ SmartRecruiters

def smartrecruiters_location(place: Dict[str, Any], ctx: Context) -> str:
    """"Maadi, , Egypt" -> "Maadi, Egypt", with " (remote)" when the posting says so."""
    parts = [part.strip() for part in (place.get("fullLocation") or "").split(",") if part.strip()]
    deduped = [part for i, part in enumerate(parts) if i == 0 or part != parts[i - 1]]
    location = ", ".join(deduped) or (ctx.country_name(place["country"]) if place.get("country") else "")
    return base.mark_remote(location, place.get("remote"))


def parse_smartrecruiters_postings(data: Dict[str, Any], company: str, ctx: Context) -> List[Job]:
    """Recent developer postings from one list page whose title passes. The list has no
    description: each job keeps `ref`, the API address that holds it."""
    jobs: List[Job] = []
    for item in data.get("content") or []:
        if not base.is_recent(item.get("releasedDate", ""), ctx.cutoff):
            continue
        title = normalize_text(item.get("name", ""))
        if not ctx.sieve.is_title_acceptable(title)[0] or not ctx.sieve.is_developer_title(title):
            continue
        raw_id = str(item.get("id", ""))
        entry = base.job(
            "SmartRecruiters", f"smartrecruiters:{company}:{raw_id}", raw_id, title,
            normalize_text((item.get("company") or {}).get("name", "")) or company.title(),
            smartrecruiters_location(item.get("location") or {}, ctx),
            f"https://jobs.smartrecruiters.com/{company}/{raw_id}", posted_date=item.get("releasedDate", ""),
        )
        entry["ref"] = item.get("ref", "")
        jobs.append(entry)
    return jobs


def parse_smartrecruiters_detail(data: Dict[str, Any]) -> Tuple[str, str]:
    """(description, public url) from one posting."""
    sections = (data.get("jobAd") or {}).get("sections") or {}
    parts = [(sections.get(key) or {}).get("text", "") for key in ("jobDescription", "qualifications")]
    return base.html_to_text(" ".join(parts)), data.get("postingUrl", "")


def scrape_smartrecruiters(ctx: Context) -> List[Job]:
    """The list is filtered by country on the server. Descriptions cost one request per job,
    so they are read only for recent jobs whose title passes, up to SMARTRECRUITERS_MAX_DETAILS."""
    boards = plan.smartrecruiters_boards(ctx.profile)
    if not boards:
        ctx.health.record("SmartRecruiters", STATUS_SKIPPED, note="no companies for your countries")
        return []
    jobs: List[Job] = []
    errors: List[str] = []
    total = details = 0
    for company, countries in boards.items():
        for country in countries:
            total += 1
            url = f"https://api.smartrecruiters.com/v1/companies/{company}/postings?" + urlencode({"country": country, "limit": 100})
            resp, error = base.http_get(url, timeout=20)
            if resp is None:
                errors.append(f"{company}/{country}: {error}")
                continue
            try:
                found = parse_smartrecruiters_postings(resp.json(), company, ctx)
            except ValueError:
                errors.append(f"{company}/{country}: bad JSON")
                continue
            for item in found:
                ref = item.pop("ref")
                if details >= SMARTRECRUITERS_MAX_DETAILS:
                    break
                details += 1
                detail, _ = base.http_get(ref, timeout=20)
                try:
                    description, public_url = parse_smartrecruiters_detail(detail.json()) if detail is not None else ("", "")
                except ValueError:
                    description, public_url = "", ""
                item["description"] = description
                item["url"] = public_url or item["url"]
                if ctx.worth_reading(item["title"], item["location"], description):
                    jobs.append(item)
                base.pause(0.5)
            base.pause(0.5)
    ctx.health.record_requests("SmartRecruiters", len(jobs), errors, total, unit="pages")
    return jobs


BOARDS = [("Workable", scrape_workable), ("Greenhouse", scrape_greenhouse), ("Ashby", scrape_ashby),
          ("SmartRecruiters", scrape_smartrecruiters)]
