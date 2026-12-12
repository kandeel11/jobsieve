"""Jobs from the job-alert emails that job sites send to your inbox (profile key `inbox_alerts`).

Indeed, Bayt, Tanqeeb, Wuzzuf and Glassdoor refuse requests from servers such as GitHub's, but
each of them emails job alerts to the people who sign up for them. Reading those emails asks
the sites for nothing. It is off unless profile.yml says `inbox_alerts: true`.

The inbox is the Gmail account of GMAIL_USER, opened with GMAIL_APP_PASSWORD, the App Password
that also sends the email digest. It is opened read-only: nothing is marked as read, moved or
deleted, and only mail from the senders in SITES is looked at.

An alert gives a title, a company, a place and an age, and no description (Wuzzuf adds a line
of skill tags), and the job pages themselves are blocked. So a job from an alert is judged on
its title: it passes only when the title names your stack or role.
"""

import datetime
import email
import email.utils
import imaplib
import re
from dataclasses import dataclass, field
from email import policy
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import unquote

from bs4 import BeautifulSoup

from jobsieve.catalog import Catalog
from jobsieve.sieve import normalize_text
from jobsieve.sources import base
from jobsieve.sources.base import STATUS_FAILED, STATUS_OK, Context, Job

NAME = "Inbox alerts"
IMAP_HOST = "imap.gmail.com"
IMAP_TIMEOUT = 30
# The newest emails of each site that a run reads, and the oldest job an alert may name.
MAX_EMAILS_PER_SITE = 15
MAX_AGE_DAYS = 7
_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

# site -> the sender to look for, the name shown with each job, how to find a job link, and how
# many lines make up the place. A card reads title, company, place, unless `company_first`.
# `tags`: the lines after the place say something about the job (Wuzzuf's skill tags).
SITES: Dict[str, Dict[str, Any]] = {
    "indeed": {
        "sender": "indeed.com", "source": "Indeed alert", "location_parts": 1,
        "link": re.compile(r"https://([a-z]+)\.indeed\.com/(?:rc/clk/dl|viewjob|pagead/clk)\?(?:[^\"' ]*&)?jk=([0-9a-f]+)"),
    },
    "bayt": {
        "sender": "bayt.com", "source": "Bayt alert", "location_parts": 2,
        "link": re.compile(r"https://www\.bayt\.com/en/([a-z-]+)/jobs/([^/?]*?-(\d+))/"),
    },
    "tanqeeb": {
        "sender": "tanqeeb.com", "source": "Tanqeeb alert", "location_parts": 1,
        "link": re.compile(r"https://www\.tanqeeb\.com/[^?\"' ]*/jobs/(\d+)\.html"),
    },
    "wuzzuf": {
        "sender": "wuzzuf.net", "source": "Wuzzuf alert", "location_parts": 1, "tags": True,
        "link": re.compile(r"https://wuzzuf\.net/jobs/p/([a-z0-9]+)-([a-z0-9-]*)"),
    },
    "glassdoor": {
        "sender": "glassdoor.com", "source": "Glassdoor alert", "location_parts": 1, "company_first": True,
        "link": re.compile(r"^https://www\.glassdoor\.com/partner/jobListing\.htm\?(?:[^\"' ]*&)?jobListingId=(\d+)"),
    },
}

_AGE = re.compile(
    r"\b(?:today|yesterday|just posted|\d+\+?\s*(?:minute|hour|day|week|month)s?\s+ago)\b", re.IGNORECASE)
# Glassdoor writes "18h", "6d", "30d+", alone on a line.
_SHORT_AGE = re.compile(r"^(\d+)\s*([hd])\+?$", re.IGNORECASE)
# "3.7 ★" between the company and the title.
_RATING = re.compile(r"^\d(?:\.\d)?\s*★$")
# Lines of a card that are neither the company nor the place.
_BADGES = {"on-site", "onsite", "on site", "remote", "hybrid", "full time", "part time", "1-click apply",
           "easily apply", "easy apply", "new"}


@dataclass
class CountryHints:
    """Where a link says the job is, when the card names only the city.

    `hosts`: Indeed's subdomain ("eg" in eg.indeed.com). `slugs`: a country written out in a
    link, as Bayt puts it in the path ("/en/saudi-arabia/jobs/") and Wuzzuf ends its addresses
    ("...-cairo-egypt"). Both come from the catalog, so every country jobsieve knows is covered.
    """

    hosts: Dict[str, str] = field(default_factory=dict)
    slugs: Dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_catalog(cls, catalog: Catalog) -> "CountryHints":
        names = {code.upper(): country.name for code, country in catalog.countries.items()}
        hosts = {code.lower(): name for code, name in names.items()}
        # Indeed's own exceptions: the UK site is uk., the US one is www.
        hosts.update({key: names[code] for key, code in (("uk", "GB"), ("www", "US")) if code in names})
        slugs = {re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-"): name for name in names.values()}
        slugs.update({key: names[code] for key, code in (("uae", "AE"), ("ksa", "SA"), ("turkey", "TR"), ("uk", "GB"))
                      if code in names})
        return cls(hosts=hosts, slugs=slugs)


class AlertMailError(Exception):
    """The inbox could not be read. The message never holds the password."""


def age_in_days(text: str) -> Optional[int]:
    """ "8 hours ago" -> 0, "Yesterday" -> 1, "Posted 4 days ago" -> 4, "1 month ago" -> 30, "6d" -> 6."""
    lowered = text.lower().strip()
    short = _SHORT_AGE.match(lowered)
    if short:
        return int(short.group(1)) if short.group(2) == "d" else 0
    if "yesterday" in lowered:
        return 1
    if "today" in lowered or "just posted" in lowered:
        return 0
    match = re.search(r"(\d+)\+?\s*(minute|hour|day|week|month)s?\s+ago", lowered)
    if not match:
        return None
    number, unit = int(match.group(1)), match.group(2)
    return {"minute": 0, "hour": 0, "day": number, "week": number * 7, "month": number * 30}[unit]


def _readable_age(age: str) -> str:
    """ "Posted 4 days ago" -> "4 days ago", "6d" -> "6 days ago", "18h" -> "today"."""
    short = _SHORT_AGE.match(age.strip())
    if not short:
        return re.sub(r"^posted\s+", "", age, flags=re.IGNORECASE)
    number = int(short.group(1))
    if short.group(2).lower() == "h" or number == 0:
        return "today"
    return "1 day ago" if number == 1 else f"{number} days ago"


def _job_link(site: str, href: str, hints: CountryHints) -> Optional[Tuple[str, str, str]]:
    """(job id, clean url, country hint) for a link to one job, or None for any other link.
    Wuzzuf wraps its links in a tracking redirect that carries the real address, encoded."""
    target = unquote(href)
    match = SITES[site]["link"].search(target)
    if not match:
        return None
    if site == "indeed":
        host, key = match.group(1), match.group(2)
        return key, f"https://{host}.indeed.com/viewjob?jk={key}", hints.hosts.get(host, "")
    if site == "bayt":
        country, slug, number = match.group(1), match.group(2), match.group(3)
        return number, f"https://www.bayt.com/en/{country}/jobs/{slug}/", hints.slugs.get(country, "")
    if site == "tanqeeb":
        return match.group(1), match.group(0), ""
    if site == "glassdoor":
        # No shorter address could be checked (the site refuses automated visits), so the
        # email's own link is kept whole. The pattern holds it to www.glassdoor.com.
        return match.group(1), href, ""
    code, slug = match.group(1), match.group(2).strip("-")
    country = next((name for end, name in hints.slugs.items() if slug.endswith("-" + end)), "")
    return code, f"https://wuzzuf.net/jobs/p/{code}-{slug}", country


def _lines(node: Any) -> List[str]:
    """The text pieces of a card, without separators such as a lone bullet."""
    lines = [normalize_text(text) for text in node.stripped_strings]
    return [line.rstrip(" -").strip() for line in lines if re.search(r"\w", line)]


def parse_alert(site: str, html: str, hints: CountryHints) -> List[Job]:
    """Jobs listed in one alert email, each with "age_days" (None when the card gives no age).
    A job's card is the largest block around its link that holds no other job: that needs no
    class names, which the sites change freely."""
    soup = BeautifulSoup(html, "html.parser")
    config = SITES[site]
    links: List[Tuple[Any, Tuple[str, str, str]]] = []
    for anchor in soup.find_all("a", href=True):
        found = _job_link(site, anchor["href"], hints)
        if found and anchor.get_text(strip=True):
            links.append((anchor, found))

    def ids_inside(node: Any) -> set:
        return {found[0] for anchor, found in links if anchor is node or node in anchor.parents}

    jobs: List[Job] = []
    seen: set = set()
    for anchor, (raw_id, url, country) in links:
        if raw_id in seen:
            continue
        card = anchor
        while card.parent is not None and len(ids_inside(card.parent)) == 1:
            card = card.parent
        lines = [line for line in _lines(card) if line.lower() not in _BADGES and not _RATING.match(line)]
        age = next((line for line in lines if _AGE.search(line) or _SHORT_AGE.match(line)), "")
        remote = any(line.lower() == "remote" for line in _lines(card))
        lines = [line for line in lines if line != age]
        parts = config["location_parts"]
        if config.get("company_first"):
            if len(lines) < 2:
                continue
            company, title, rest = lines[0], lines[1], lines[2:]
        else:
            title = _lines(anchor)[0] if _lines(anchor) else ""
            if not title or len(lines) < 2 or lines[0] != title:
                continue  # a link inside a sentence ("you applied to ..."), not a card
            company, rest = lines[1], lines[2:]
        location = ", ".join(rest[:parts])
        if country and country.lower() not in location.lower():
            location = f"{location}, {country}".strip(", ")
        seen.add(raw_id)
        job = base.job(
            config["source"], f"{site}:{raw_id}", raw_id, title, company or "Company", location, url,
            # Wuzzuf's skill tags, or nothing: an alert has no description, and having one (even
            # empty) tells the runner not to try to read the job's page.
            description=" · ".join(rest[parts:]) if config.get("tags") else "",
            remote_hint=remote, posted_ago=_readable_age(age))
        job["age_days"] = age_in_days(age)
        jobs.append(job)
    return jobs


def read_messages(user: str, password: str, since: datetime.datetime, sites: List[str],
                  max_per_site: int = MAX_EMAILS_PER_SITE) -> List[Dict[str, Any]]:
    """The HTML of recent alert emails, newest last: [{"site", "html", "date"}].
    The inbox is opened read-only, so nothing is marked as read."""
    # SINCE knows only days, and counts them in the account's time zone: ask for a day more
    # and let each message's own date decide.
    day = since - datetime.timedelta(days=1)
    since_day = f"{day.day:02d}-{_MONTHS[day.month - 1]}-{day.year}"
    messages: List[Dict[str, Any]] = []
    try:
        box = imaplib.IMAP4_SSL(IMAP_HOST, timeout=IMAP_TIMEOUT)
    except (OSError, imaplib.IMAP4.error) as error:
        raise AlertMailError(f"could not connect to {IMAP_HOST}: {type(error).__name__}") from None
    try:
        try:
            box.login(user, password)
        except imaplib.IMAP4.error:
            raise AlertMailError("the Gmail login was refused (is the App Password still valid?)") from None
        try:
            box.select("INBOX", readonly=True)
            for site in sites:
                status, data = box.search(None, "SINCE", since_day, "FROM", f'"{SITES[site]["sender"]}"')
                if status != "OK" or not data or not data[0]:
                    continue
                for number in data[0].split()[-max_per_site:]:
                    status, parts = box.fetch(number, "(BODY.PEEK[])")
                    if status != "OK" or not parts or not isinstance(parts[0], tuple):
                        continue
                    message = email.message_from_bytes(parts[0][1], policy=policy.default)
                    # The search matches the whole From line, so a display name could fake it.
                    address = email.utils.parseaddr(str(message["From"]))[1].lower()
                    domain = SITES[site]["sender"]
                    if not address.endswith(("@" + domain, "." + domain)):
                        continue
                    try:
                        date = email.utils.parsedate_to_datetime(str(message["Date"]))
                    except (TypeError, ValueError):
                        date = None
                    if date is not None:
                        if date.tzinfo is None:
                            date = date.replace(tzinfo=datetime.timezone.utc)
                        if date < since:
                            continue
                    try:
                        body = message.get_body(preferencelist=("html",))
                        html = body.get_content() if body is not None else ""
                    except (LookupError, UnicodeError, KeyError):
                        html = ""  # a charset Python cannot read
                    if html:
                        messages.append({"site": site, "html": html, "date": date})
        except (OSError, imaplib.IMAP4.error) as error:
            raise AlertMailError(f"reading the inbox failed: {type(error).__name__}") from None
    finally:
        try:
            box.logout()
        except (OSError, imaplib.IMAP4.error):
            pass
    return messages


def jobs_from_messages(messages: List[Dict[str, Any]], hints: CountryHints,
                       max_age_days: int = MAX_AGE_DAYS) -> List[Job]:
    """Every job in the messages once, without the ones an alert says are older than the limit."""
    jobs: Dict[str, Job] = {}
    for message in messages:
        for job in parse_alert(message["site"], message["html"], hints):
            age = job.pop("age_days")
            if age is not None and age > max_age_days:
                continue
            jobs[job["id"]] = job
    return list(jobs.values())


def scrape(ctx: Context) -> List[Job]:
    """Jobs from the alert emails of the last two look-back periods (ctx.cutoff)."""
    secrets = ctx.secrets
    if not (secrets.gmail_user and secrets.gmail_app_password):
        ctx.health.record(NAME, STATUS_FAILED, 0,
                          "inbox_alerts is on, but GMAIL_USER and GMAIL_APP_PASSWORD are not set")
        return []
    sites = list(SITES)
    try:
        messages = read_messages(secrets.gmail_user, secrets.gmail_app_password, ctx.cutoff, sites)
    except AlertMailError as error:
        ctx.health.record(NAME, STATUS_FAILED, 0, str(error))
        return []
    jobs = jobs_from_messages(messages, CountryHints.from_catalog(ctx.catalog))
    per_site = ", ".join(
        f"{SITES[site]['source']} {sum(job['source'] == SITES[site]['source'] for job in jobs)}" for site in sites)
    print(f"[INFO] {NAME}: {len(messages)} emails read -> {per_site}")
    ctx.health.record(NAME, STATUS_OK, len(jobs))
    return jobs
