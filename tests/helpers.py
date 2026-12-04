"""Shared builders for the tests."""

import json
from pathlib import Path
from typing import Any, Dict

from jobsieve.catalog import load_catalog
from jobsieve.profile import Profile, parse_profile
from jobsieve.sieve import Sieve

CATALOG = load_catalog()
FIXTURES = Path(__file__).resolve().parent / "fixtures"

# The profile most real-world regression tests were written against: a junior .NET
# developer in Egypt who would move to the Gulf.
EGYPT_DOTNET: Dict[str, Any] = {
    "stack": "dotnet", "level": "junior", "max_years_experience": 3, "home_country": "EG",
    "relocate_to": ["SA", "AE", "QA", "KW", "BH", "OM"], "remote": True, "highlight_skills": ["Angular"],
}


def make_profile(**overrides: Any) -> Profile:
    return parse_profile({**EGYPT_DOTNET, **overrides}, CATALOG)


def make_sieve(**overrides: Any) -> Sieve:
    return Sieve(make_profile(**overrides), CATALOG)


def fixture_json(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def fixture_text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def make_context(lookback_hours: int = 24 * 365 * 10, **overrides: Any):
    """A run context for the source parsers. The default look-back keeps every fixture job."""
    from jobsieve.sources.base import Context, SourceHealth
    return Context(sieve=make_sieve(**overrides), catalog=CATALOG, health=SourceHealth(), lookback_hours=lookback_hours)
