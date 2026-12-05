"""What to search for, built from the profile.

Each source asks this module for its searches, so the profile decides everything: the
stack's search terms, your country first, then remote searches, then the countries you
would move to. The lists are capped, because each search is a request and the sites
block a client that sends too many.
"""

from dataclasses import dataclass
from typing import Dict, List

from jobsieve.catalog import Country
from jobsieve.profile import Profile

MAX_LINKEDIN_SEARCHES = 14
MAX_TALENT_SEARCHES = 10
MAX_WORKABLE_SEARCHES = 10
MAX_GOOGLE_QUERIES = 3


@dataclass(frozen=True)
class LinkedInSearch:
    keywords: str
    location: str
    remote_only: bool = False
    pages: int = 1

    @property
    def key(self) -> str:
        """The name the search order and the yield report keep its numbers under."""
        key = f"{self.keywords} / {self.location}"
        return f"{key} (remote)" if self.remote_only else key


@dataclass(frozen=True)
class CountrySearch:
    keywords: str
    country: Country

    @property
    def key(self) -> str:
        return f"{self.keywords} / {self.country.name}"


@dataclass(frozen=True)
class GoogleQuery:
    query: str
    country: str  # two-letter code, lower case
    assume_country: str = ""  # used when a result names no country of its own


def _unique(items: List[str]) -> List[str]:
    seen, out = set(), []
    for item in items:
        key = item.lower()
        if key not in seen:
            seen.add(key)
            out.append(item)
    return out


def _search_terms(profile: Profile, kind: str) -> List[str]:
    return _unique(list(profile.stack.search[kind]) + profile.extra_search_terms)


def _junior(profile: Profile) -> bool:
    return profile.level == "junior"


def _junior_developer(profile: Profile) -> bool:
    """Juniors also get a plain "software engineer" search: entry-level ads often name no stack.
    A role has no such catch-all."""
    return _junior(profile) and not profile.stack.is_role


def linkedin_searches(profile: Profile) -> List[LinkedInSearch]:
    terms = _search_terms(profile, "linkedin")
    first = terms[0]
    home = profile.home
    searches = [LinkedInSearch(term, home.name, pages=2 if i < 2 else 1) for i, term in enumerate(terms)]
    if _junior_developer(profile):
        searches.append(LinkedInSearch("Junior Software Engineer", home.name))
    if profile.remote:
        if home.linkedin_remote_region:
            searches.append(LinkedInSearch(first, home.linkedin_remote_region, remote_only=True))
        searches.append(LinkedInSearch(f"Junior {first}" if _junior(profile) else first, "Worldwide", remote_only=True))
    searches += [LinkedInSearch(first, country.name) for country in profile.relocate_to]
    return searches[:MAX_LINKEDIN_SEARCHES]


def talent_searches(profile: Profile) -> List[CountrySearch]:
    terms = _search_terms(profile, "talent")
    searches: List[CountrySearch] = []
    if profile.home.talent_site:
        searches += [CountrySearch(term, profile.home) for term in terms]
    searches += [CountrySearch(terms[0], c) for c in profile.relocate_to if c.talent_site]
    return searches[:MAX_TALENT_SEARCHES]


def workable_searches(profile: Profile) -> List[CountrySearch]:
    terms = _search_terms(profile, "short")
    searches = [CountrySearch(term, profile.home) for term in terms]
    if _junior_developer(profile):
        searches.append(CountrySearch("software engineer", profile.home))
    searches += [CountrySearch(terms[0], country) for country in profile.relocate_to]
    return searches[:MAX_WORKABLE_SEARCHES]


def himalayas_queries(profile: Profile) -> List[str]:
    return _search_terms(profile, "short")


def company_boards(profile: Profile) -> Dict[str, List[str]]:
    """Greenhouse and Ashby boards to read: companies in your country and the countries you
    would move to, remote companies that use your stack, and the ones in your profile."""
    countries = [profile.home, *profile.relocate_to]
    boards: Dict[str, List[str]] = {}
    for kind in ("greenhouse", "ashby"):
        names = [name for c in countries for name in c.companies.get(kind, [])]
        if profile.remote:
            names += profile.stack.remote_companies.get(kind, [])
        names += profile.companies.get(kind, [])
        boards[kind] = _unique(names)
    return boards


def smartrecruiters_boards(profile: Profile) -> Dict[str, List[str]]:
    """Company -> country codes to read. The server filters by country, so a company is read
    only for the countries where it is known to hire, or for all of yours when you added it."""
    countries = [profile.home, *profile.relocate_to]
    boards: Dict[str, List[str]] = {}
    for country in countries:
        for company in country.companies.get("smartrecruiters", []):
            boards.setdefault(company, []).append(country.code.lower())
    for company in profile.companies.get("smartrecruiters", []):
        codes = boards.setdefault(company, [])
        codes += [c.code.lower() for c in countries if c.code.lower() not in codes]
    return boards


def google_queries(profile: Profile) -> List[GoogleQuery]:
    terms = _search_terms(profile, "linkedin")
    home = profile.home
    code = home.code.lower()
    queries = [GoogleQuery(f"{term} in {home.name}", code, home.name) for term in terms[:2]]
    if profile.remote:
        queries.append(GoogleQuery(f"{'Junior ' if _junior(profile) else ''}{terms[0]} Remote", code))
    return queries[:MAX_GOOGLE_QUERIES]


def describe(profile: Profile) -> str:
    """A short summary of the plan for the run log."""
    boards = company_boards(profile)
    return (f"{len(linkedin_searches(profile))} LinkedIn searches, {len(talent_searches(profile))} Talent.com, "
            f"{len(workable_searches(profile))} Workable, {len(boards['greenhouse'])} Greenhouse, "
            f"{len(boards['ashby'])} Ashby, {len(smartrecruiters_boards(profile))} SmartRecruiters companies")
