"""Companies in your country that hire for your stack or role, learned from the ads turned down.

An ad at another level ("Senior .NET Developer", for a junior) is no use as a job, but it says
who has a team that does your work. Those companies are kept in seen_jobs.json ("companies")
and listed about once a week at the end of a message that goes out anyway, so you can send them
your CV without waiting for an ad that fits you. `company_list: false` in the profile turns it off.

No request is made for this: the ads were already read, and the links under a company are plain
searches (its careers page, its recruiters) that you open yourself.
"""

import datetime
import re
from typing import Any, Dict, List
from urllib.parse import quote_plus

from jobsieve.profile import Profile
from jobsieve.sieve import Sieve, company_words

Entry = Dict[str, Any]

# At most one list in this many days, and only with this many companies you were not shown yet.
EVERY_DAYS = 7
MIN_NEW = 3
MAX_LISTED = 10
_ADS_KEPT = 10

# Turned down for the level only: the company itself fits.
_WRONG_LEVEL = ("Seniority in title", "Asks for ")
# Names that are not the employer: staffing agencies, hidden companies, job sites.
_NOT_AN_EMPLOYER = re.compile(r"recruit|staffing|talent|manpower|headhunt|outsourc|confidential|undisclosed|"
                              r"unknown company|nomads|\bhr\b|\bhcm\b|\bjobs?\b|employment|careers|hiring")


def company_key(name: str) -> str:
    return "".join(company_words(name))


def names_a_real_employer(sieve: Sieve, name: str) -> bool:
    """Not "Confidential", not an agency hiring for someone it does not name, and not the
    "Company" or "Remote Company" the sources write when a listing has no name."""
    return (name.lower() not in ("company", "remote company") and company_key(name) != "" and sieve.is_company_acceptable(name)[0]
            and not _NOT_AN_EMPLOYER.search(name.lower()))


def is_team_title(sieve: Sieve, title: str) -> bool:
    """Not another kind of role, such as "Senior Developer MSD (Microsoft Dynamics)", whose
    description asks for C# and ASP.NET too. A developer title that names your stack counts
    whatever stands beside it (".NET Developer (Sitecore)")."""
    return sieve.is_role_acceptable(title)[0] or (not sieve.stack.is_role and sieve.title_names_stack(title))


def is_lead(sieve: Sieve, job: Dict[str, Any], description: str, reason: str) -> bool:
    """A job for your stack or role, in your country, turned down for its level only."""
    return (reason.startswith(_WRONG_LEVEL)
            and sieve.is_home(job["location"])
            and is_team_title(sieve, job["title"])
            and sieve.is_stack_role(job["title"], description)[0]
            and names_a_real_employer(sieve, job["company"]))


def _searched_for(profile: Profile) -> str:
    """A company is listed only while the profile still asks for what its ad was about."""
    return f"{profile.stack.key}/{profile.home.code}"


def remember(companies: Dict[str, Entry], profile: Profile, job: Dict[str, Any], now_iso: str) -> None:
    """Add the ad to its company. The same ad comes back every run until it is a day old."""
    key, searched_for = company_key(job["company"]), _searched_for(profile)
    if companies.get(key, {}).get("for") != searched_for:
        companies[key] = {"name": job["company"], "for": searched_for, "ads": []}
    entry = companies[key]
    entry.update(title=job["title"], url=job["url"], seen_at=now_iso)
    if job["id"] not in entry["ads"]:
        entry["ads"] = (entry["ads"] + [job["id"]])[-_ADS_KEPT:]


def waiting(companies: Dict[str, Entry], sieve: Sieve) -> List[Entry]:
    """The companies you were not shown yet, most ads first, then the latest."""
    searched_for = _searched_for(sieve.profile)
    fresh = [entry for entry in companies.values()
             if entry.get("for") == searched_for and not entry.get("shown_at")
             and names_a_real_employer(sieve, entry["name"])]  # exclude_companies may have changed
    fresh.sort(key=lambda entry: entry["seen_at"], reverse=True)
    fresh.sort(key=lambda entry: -len(entry["ads"]))
    return fresh


def due(companies: Dict[str, Entry], meta: Dict[str, Any], sieve: Sieve, today: datetime.date) -> List[Entry]:
    """The companies this message should list, or [] when it is not time or they are too few:
    fewer than MIN_NEW wait for a later message."""
    if not sieve.profile.company_list:
        return []
    try:
        last = datetime.date.fromisoformat(meta.get("last_companies_date", ""))
    except ValueError:
        last = None
    if last and (today - last).days < EVERY_DAYS:
        return []
    fresh = waiting(companies, sieve)
    return fresh[:MAX_LISTED] if len(fresh) >= MIN_NEW else []


def mark_shown(listed: List[Entry], meta: Dict[str, Any], today: datetime.date) -> None:
    """After a message that carried the list went out."""
    if listed:
        meta["last_companies_date"] = today.isoformat()
        for entry in listed:
            entry["shown_at"] = today.isoformat()


def careers_search_url(name: str, country: str) -> str:
    return "https://www.google.com/search?q=" + quote_plus(f'"{name}" careers {country}')


def recruiter_search_url(name: str, country: str) -> str:
    return "https://www.linkedin.com/search/results/people/?keywords=" + quote_plus(f"{name} recruiter {country}")
