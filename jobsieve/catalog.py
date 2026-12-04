"""The stacks and countries jobsieve knows about, read from catalog/*.json.

The same two files feed the setup page, so a stack or a country added there is offered in
the page and understood by the hunter at once.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

CATALOG_DIR = Path(__file__).resolve().parent.parent / "catalog"


@dataclass(frozen=True)
class Stack:
    key: str
    label: str
    # name -> regex, run on lower-cased text. A job "names the stack" when one of them matches.
    families: Dict[str, str]
    # How many families a description must name before a job without the stack in its
    # title counts as a job for this stack. ".NET" needs two (C# alone is often Unity).
    min_families: int
    title_words: List[str]
    description_words: List[str]
    skills: List[Tuple[str, str]]
    search: Dict[str, object]
    remote_companies: Dict[str, List[str]] = field(default_factory=dict)


@dataclass(frozen=True)
class Country:
    code: str
    name: str
    flag: str
    timezone: str
    terms: List[str]
    regions: List[str]
    name_ar: str = ""  # for the Arabic email and the setup page
    location_patterns: List[str] = field(default_factory=list)
    linkedin_remote_region: Optional[str] = None
    talent_site: Optional[str] = None
    companies: Dict[str, List[str]] = field(default_factory=dict)


@dataclass(frozen=True)
class Catalog:
    stacks: Dict[str, Stack]
    countries: Dict[str, Country]


def load_catalog(directory: Path = CATALOG_DIR) -> Catalog:
    stacks_raw = json.loads((directory / "stacks.json").read_text(encoding="utf-8"))
    countries_raw = json.loads((directory / "countries.json").read_text(encoding="utf-8"))
    stacks = {
        key: Stack(
            key=key,
            label=raw["label"],
            families=raw["families"],
            min_families=raw.get("min_families", 1),
            title_words=raw["title_words"],
            description_words=raw.get("description_words", []),
            skills=[(name, pattern) for name, pattern in raw.get("skills", [])],
            search=raw["search"],
            remote_companies=raw.get("remote_companies", {}),
        )
        for key, raw in stacks_raw.items()
    }
    countries = {
        code: Country(
            code=code,
            name=raw["name"],
            flag=raw.get("flag", ""),
            name_ar=raw.get("name_ar", raw["name"]),
            timezone=raw.get("timezone", "UTC"),
            terms=raw["terms"],
            regions=raw.get("regions", []),
            location_patterns=raw.get("location_patterns", []),
            linkedin_remote_region=raw.get("linkedin_remote_region"),
            talent_site=raw.get("talent_site"),
            companies=raw.get("companies", {}),
        )
        for code, raw in countries_raw.items()
    }
    return Catalog(stacks=stacks, countries=countries)
