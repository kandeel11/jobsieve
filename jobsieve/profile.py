"""profile.yml: the one file a user edits. Read, checked, and turned into a Profile.

Secrets (Gmail, a Telegram bot token, a Discord webhook, API keys) never live in the profile:
they come from the environment, set as GitHub Actions secrets or in a local .env file.
"""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from jobsieve.catalog import Catalog, Country, Stack

LEVELS = ("junior", "mid", "senior")
# Below these, the years gate drops most jobs at the level: a senior job rarely asks for
# under 5 years. The setup page warns with the same numbers (LEVEL_MIN_YEARS in site/app.js).
LEVEL_MIN_YEARS = {"junior": 0, "mid": 3, "senior": 5}
LANGUAGES = ("en", "ar")
# Where the jobs are sent (notify.py). One or more.
CHANNELS = ("email", "telegram", "discord")


class ProfileError(ValueError):
    """profile.yml is missing a field or has a value jobsieve does not understand."""


@dataclass
class Profile:
    stack: Stack
    level: str
    max_years_experience: int
    home: Country
    relocate_to: List[Country]
    remote: bool
    highlight_skills: List[str] = field(default_factory=list)
    email_language: str = "en"
    # Where the jobs are sent: any of "email", "telegram", "discord".
    notify: List[str] = field(default_factory=lambda: ["email"])
    # Send a short "nothing new" message on a day with no match (at most one a day).
    daily_report: bool = True
    # A scheduled run that starts between 00:00 and 07:00 in your home country sends nothing;
    # the first morning run sends what it found. Runs started by hand always send.
    quiet_hours: bool = True
    # LinkedIn's public job search is off unless turned on: automated access to LinkedIn is
    # against its User Agreement (see the README warning).
    linkedin: bool = False
    # Read the job-alert emails that blocked sites (Indeed, Bayt, ...) send to the Gmail of
    # GMAIL_USER, read-only (jobsieve/sources/inbox_alerts.py). Off unless turned on.
    inbox_alerts: bool = False
    # About once a week, end a message with companies in your country that hire for your stack
    # or role at another level (jobsieve/company_list.py).
    company_list: bool = True
    extra_search_terms: List[str] = field(default_factory=list)
    exclude_companies: List[str] = field(default_factory=list)
    also_accept_stacks: List[str] = field(default_factory=list)
    companies: Dict[str, List[str]] = field(default_factory=dict)


@dataclass
class Secrets:
    gmail_user: str = ""
    gmail_app_password: str = ""
    recipient_email: str = ""
    jsearch_key: str = ""
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    discord_webhook_url: str = ""

    @classmethod
    def from_environment(cls) -> "Secrets":
        load_dotenv(Path.cwd() / ".env")
        user = os.getenv("GMAIL_USER", "").strip()
        return cls(
            gmail_user=user,
            # Google shows App Passwords in groups of four; the spaces are not part of it. Copied
            # from a page they can be non-breaking spaces, which Gmail's login cannot even send.
            gmail_app_password="".join(os.getenv("GMAIL_APP_PASSWORD", "").split()),
            recipient_email=os.getenv("RECIPIENT_EMAIL", "").strip() or user,
            jsearch_key=os.getenv("JSEARCH_RAPIDAPI_KEY", "").strip(),
            telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
            telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", "").strip(),
            discord_webhook_url=os.getenv("DISCORD_WEBHOOK_URL", "").strip(),
        )


def load_dotenv(path: Path) -> None:
    """Fill the environment from a local .env file, for runs on your own machine."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _country(catalog: Catalog, code: Any, field_name: str) -> Country:
    code = str(code or "").strip().upper()
    if code not in catalog.countries:
        known = ", ".join(sorted(catalog.countries))
        raise ProfileError(f"{field_name}: '{code}' is not a country jobsieve knows. Use one of: {known}")
    return catalog.countries[code]


def _string_list(raw: Dict[str, Any], key: str) -> List[str]:
    value = raw.get(key) or []
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        raise ProfileError(f"{key}: expected a list, for example [a, b]")
    return [str(item).strip() for item in value if str(item).strip()]


def _stack_or_role(raw: Dict[str, Any], catalog: Catalog) -> Stack:
    """`stack: dotnet` for a developer, `role: qa` for any other tech job. One of the two."""
    stacks = [key for key, s in catalog.stacks.items() if not s.is_role]
    roles = [key for key, s in catalog.stacks.items() if s.is_role]
    help_text = f"Use stack: one of {', '.join(stacks)}; or role: one of {', '.join(roles)}"
    stack_key = str(raw.get("stack") or "").strip().lower()
    role_key = str(raw.get("role") or "").strip().lower()
    if stack_key and role_key:
        raise ProfileError(f"stack: and role: are both set. Keep one. {help_text}")
    if role_key:
        if role_key in roles:
            return catalog.stacks[role_key]
        hint = f" ('{role_key}' is a stack: write stack: {role_key})" if role_key in stacks else ""
        raise ProfileError(f"role: '{role_key}' is not supported{hint}. {help_text}")
    if stack_key in stacks:
        return catalog.stacks[stack_key]
    hint = f" ('{stack_key}' is a role: write role: {stack_key})" if stack_key in roles else ""
    raise ProfileError(f"stack: '{stack_key}' is not supported{hint}. {help_text}")


def parse_profile(raw: Dict[str, Any], catalog: Catalog) -> Profile:
    if not isinstance(raw, dict):
        raise ProfileError("profile.yml is empty or is not a list of 'key: value' lines")

    stack = _stack_or_role(raw, catalog)

    level = str(raw.get("level", "junior")).strip().lower()
    if level not in LEVELS:
        raise ProfileError(f"level: use one of {', '.join(LEVELS)}")

    try:
        max_years = int(raw.get("max_years_experience", 3))
    except (TypeError, ValueError):
        raise ProfileError("max_years_experience: expected a whole number, for example 3") from None
    if not 0 <= max_years <= 30:
        raise ProfileError("max_years_experience: expected a number from 0 to 30")

    language = str(raw.get("email_language", "en")).strip().lower()
    if language not in LANGUAGES:
        raise ProfileError(f"email_language: use one of {', '.join(LANGUAGES)}")

    notify = []
    for name in _string_list(raw, "notify") or ["email"]:
        channel = name.lower()
        if channel not in CHANNELS:
            raise ProfileError(f"notify: '{name}' is not a way jobsieve can reach you. Use any of: {', '.join(CHANNELS)}")
        if channel not in notify:
            notify.append(channel)

    home = _country(catalog, raw.get("home_country"), "home_country")
    relocate_to = [_country(catalog, code, "relocate_to") for code in _string_list(raw, "relocate_to")]
    relocate_to = [c for c in relocate_to if c.code != home.code]

    skill_names = {name.lower(): name for name, _ in stack.skills}
    highlight = []
    for name in _string_list(raw, "highlight_skills"):
        if name.lower() not in skill_names:
            raise ProfileError(f"highlight_skills: '{name}' is not a {stack.label} skill jobsieve knows. "
                               f"Use names from: {', '.join(skill_names.values())}")
        highlight.append(skill_names[name.lower()])

    also_accept = [s.lower() for s in _string_list(raw, "also_accept_stacks")]
    for key in also_accept:
        if key not in catalog.stacks:
            raise ProfileError(f"also_accept_stacks: '{key}' is not a stack or role jobsieve knows. "
                               f"Use one of: {', '.join(catalog.stacks)}")

    companies_raw = raw.get("companies") or {}
    if not isinstance(companies_raw, dict):
        raise ProfileError("companies: expected greenhouse / ashby / smartrecruiters lists")
    companies = {kind: _string_list(companies_raw, kind) for kind in ("greenhouse", "ashby", "smartrecruiters")}

    return Profile(
        stack=stack,
        level=level,
        max_years_experience=max_years,
        home=home,
        relocate_to=relocate_to,
        remote=bool(raw.get("remote", True)),
        highlight_skills=highlight,
        email_language=language,
        notify=notify,
        daily_report=bool(raw.get("daily_report", True)),
        quiet_hours=bool(raw.get("quiet_hours", True)),
        linkedin=bool(raw.get("linkedin", False)),
        inbox_alerts=bool(raw.get("inbox_alerts", False)),
        company_list=bool(raw.get("company_list", True)),
        extra_search_terms=_string_list(raw, "extra_search_terms"),
        exclude_companies=[c.lower() for c in _string_list(raw, "exclude_companies")],
        also_accept_stacks=also_accept,
        companies=companies,
    )


def load_profile(path: Path, catalog: Catalog) -> Profile:
    if not path.exists():
        raise ProfileError(f"{path.name} not found. Copy profile.example.yml to profile.yml and fill it in, "
                           "or make one with the setup page.")
    try:
        raw: Optional[Dict[str, Any]] = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ProfileError(f"{path.name} is not valid YAML: {exc}") from None
    return parse_profile(raw or {}, catalog)


def years_warning(profile: Profile) -> Optional[str]:
    """A hint when max_years_experience is too low for the level, or None. Not an error:
    the profile still runs, it just lets few jobs through."""
    least = LEVEL_MIN_YEARS[profile.level]
    if profile.max_years_experience >= least:
        return None
    return (f"level is {profile.level} but max_years_experience is {profile.max_years_experience}: "
            f"{profile.level} jobs usually ask for {least} years or more, so most will be skipped. "
            f"Raise max_years_experience in profile.yml, or lower the level.")
