"""The stacks, roles and countries jobsieve knows about, read from catalog/*.json.

The same files feed the setup page, so a stack, a role or a country added there is offered
in the page and understood by the hunter at once.

A "stack" is a developer job (.NET, Java, ...). A "role" is a tech job that is not
programming (project manager, QA, designer, ...). Both are read into `Catalog.stacks`, and
`Stack.kind` tells them apart: a role is recognised by its title alone.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

CATALOG_DIR = Path(__file__).resolve().parent.parent / "catalog"

KIND_DEVELOPER = "developer"
KIND_ROLE = "role"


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
    kind: str = KIND_DEVELOPER
    # Words taken off the seniority and "different kind of role" lists for this entry:
    # "manager" for a project manager, "qa" for a tester.
    unblock: List[str] = field(default_factory=list)
    # Title words that make it another industry's job ("Construction Project Manager").
    excluded_title_words: List[str] = field(default_factory=list)
    # A description, when there is one, must match one of these to be a tech job.
    context_patterns: List[str] = field(default_factory=list)

    @property
    def is_role(self) -> bool:
        return self.kind == KIND_ROLE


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


def _read(directory: Path, name: str) -> Dict[str, Dict]:
    return json.loads((directory / name).read_text(encoding="utf-8"))


def load_catalog(directory: Path = CATALOG_DIR) -> Catalog:
    entries = [(key, raw, KIND_DEVELOPER) for key, raw in _read(directory, "stacks.json").items()]
    entries += [(key, raw, KIND_ROLE) for key, raw in _read(directory, "roles.json").items()]
    countries_raw = _read(directory, "countries.json")
    stacks = {
        key: Stack(
            key=key,
            label=raw["label"],
            families=raw["families"],
            min_families=raw.get("min_families", 1),
            title_words=raw.get("title_words", []),
            description_words=raw.get("description_words", []),
            skills=[(name, pattern) for name, pattern in raw.get("skills", [])],
            search=raw["search"],
            remote_companies=raw.get("remote_companies", {}),
            kind=kind,
            unblock=raw.get("unblock", []),
            excluded_title_words=raw.get("excluded_title_words", []),
            context_patterns=raw.get("context_patterns", []),
        )
        for key, raw, kind in entries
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
