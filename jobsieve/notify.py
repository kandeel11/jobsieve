"""Where the jobs are sent: email, Telegram or Discord (`notify` in profile.yml).

The email is the full digest (digest.py, mailer.py). Telegram and Discord get the same jobs as
chat messages: a headline, then each job with its score, company, place and skills, cut into
as many messages as their size limits need.

Each chat channel is your own: a Telegram bot you made with @BotFather, or a webhook of your
own Discord channel. Their secrets never appear in the log, not even inside an error: a
request that fails is reported by its kind, never with its address.
"""

import html
import re
import time
from typing import Any, Callable, Dict, List, Sequence, Tuple
from urllib.parse import urlsplit

import requests

from jobsieve import mailer
from jobsieve.digest import Digest, groups, split_maybe
from jobsieve.profile import Profile, Secrets
from jobsieve.sources.base import SourceHealth

Job = Dict[str, Any]

EMAIL, TELEGRAM, DISCORD = "email", "telegram", "discord"
NAMES = {EMAIL: "Email", TELEGRAM: "Telegram", DISCORD: "Discord"}

# The secrets each channel needs: (name in the environment, field of Secrets).
REQUIRED = {
    EMAIL: [("GMAIL_USER", "gmail_user"), ("GMAIL_APP_PASSWORD", "gmail_app_password")],
    TELEGRAM: [("TELEGRAM_BOT_TOKEN", "telegram_bot_token"), ("TELEGRAM_CHAT_ID", "telegram_chat_id")],
    DISCORD: [("DISCORD_WEBHOOK_URL", "discord_webhook_url")],
}

# Telegram takes 4096 characters a message, counted after its HTML is read; Discord takes 2000.
# The budgets leave room, so a count that differs a little from theirs still fits.
TELEGRAM_BUDGET = 3800
DISCORD_BUDGET = 1900
# Discord message flag: draw no preview card under the links.
DISCORD_SUPPRESS_EMBEDS = 4

ATTEMPTS = 3
RETRY_SECONDS = 5
MAX_WAIT_SECONDS = 30


def pause(seconds: float) -> None:
    time.sleep(seconds)


def missing_secrets(profile: Profile, secrets: Secrets) -> List[str]:
    """The secrets the chosen channels still need, by their names in the environment."""
    return [name for channel in profile.notify for name, attribute in REQUIRED[channel]
            if not getattr(secrets, attribute)]


# --------------------------------------------------------------------------- chat text

class _TelegramText:
    """Telegram's HTML: <b>, <a href>, and three characters to escape."""

    @staticmethod
    def plain(text: Any) -> str:
        return html.escape(str(text), quote=False)

    @classmethod
    def bold(cls, text: Any) -> str:
        return f"<b>{cls.plain(text)}</b>"

    @classmethod
    def link(cls, text: Any, url: str) -> str:
        return f'<a href="{html.escape(url, quote=True)}">{cls.plain(text)}</a>'


class _DiscordText:
    """Discord's Markdown. A job title is somebody else's text: its * _ ~ ` | [ ] would be
    read as formatting anywhere, and # - > at the start of a line, so each is escaped."""

    @staticmethod
    def plain(text: Any) -> str:
        escaped = re.sub(r"([\\*_~`|\[\]])", r"\\\1", str(text))
        return re.sub(r"(?m)^(\s*)([#>-])", r"\1\\\2", escaped)

    @classmethod
    def bold(cls, text: Any) -> str:
        return f"**{cls.plain(text)}**"

    @classmethod
    def link(cls, text: Any, url: str) -> str:
        # A space or a ")" inside the address would end the link early.
        safe = url.replace(" ", "%20").replace("(", "%28").replace(")", "%29")
        return f"[{cls.plain(text)}]({safe})"


def _job_block(digest: Digest, job: Job, mark: Any) -> str:
    score = job.get("match_score", 0)
    facts = [digest.years_label(job)]
    if job.get("junior"):
        facts.append(digest.text("junior"))
    facts.append(digest.text("via", source=job.get("source", "")))
    lines = [
        f"{mark.bold(score)} {mark.plain(digest.text('badge_' + digest.score_tier(score)))}  "
        f"{mark.link(job['title'], job['url'])}",
        mark.plain(f"{job['company']}, {job.get('location') or 'Remote'}"),
        mark.plain(". ".join(facts)),
    ]
    mine = set(digest.profile.highlight_skills)
    skills = sorted(job.get("matched_skills", []), key=lambda s: s not in mine)
    if skills:
        lines.append(mark.plain(", ".join(skills)))
    if job.get("stack_not_named"):
        lines.append(mark.plain("⚠️ " + digest.text("stack_not_named")))
    return "\n".join(lines)


def company_blocks(digest: Digest, companies: Sequence[Dict[str, Any]], mark: Any) -> List[str]:
    """The weekly list of companies (company_list.py), one piece per company."""
    if not companies:
        return []
    blocks = [f"{mark.bold(digest.text('companies_heading'))}\n{mark.plain(digest.text('companies_note'))}"]
    for company in companies:
        links = " / ".join(mark.link(text, url) for text, url in digest.company_links(company))
        blocks.append(f"{mark.bold(company['name'])}\n{mark.link(company['title'], company['url'])}\n{links}")
    return blocks


def digest_blocks(digest: Digest, jobs: List[Job], health: SourceHealth, mark: Any,
                  companies: Sequence[Dict[str, Any]] = ()) -> List[str]:
    """The digest as pieces that must stay whole: the headline, each job (the first of a group
    carries the group's heading), the companies when there are some, and the sources in trouble."""
    blocks = [f"{'🎯' if split_maybe(jobs)[0] else '🔎'} {mark.bold(digest.headline(jobs))}\n"
              f"{mark.plain(digest.text('profile_line', level=digest.level_name()))}"]
    for group, group_jobs in groups(jobs):
        for i, job in enumerate(group_jobs):
            heading = f"{mark.bold(digest.heading(group))}\n" if i == 0 else ""
            blocks.append(heading + _job_block(digest, job, mark))
    blocks += company_blocks(digest, companies, mark)
    if health.problems:
        names = ", ".join(f'{e["name"]} ({e["note"]})' for e in health.problems)
        blocks.append(mark.plain(digest.text("problems", names=names)))
    return blocks


def _fill(parts: List[str], budget: int, joiner: str) -> List[str]:
    """Parts joined into as few strings as fit the budget, in order."""
    filled: List[str] = []
    current = ""
    for part in parts:
        joined = f"{current}{joiner}{part}" if current else part
        if len(joined) <= budget:
            current = joined
        else:
            filled.append(current)
            current = part
    if current:
        filled.append(current)
    return filled


def pack(blocks: List[str], budget: int) -> List[str]:
    """Blocks joined by a blank line into as few messages as fit the budget. A block stays
    whole. One longer than a whole message, which a job never is, is cut between its lines, so
    that no link or bold mark is cut in two."""
    pieces: List[str] = []
    for block in blocks:
        if len(block) <= budget:
            pieces.append(block)
        else:
            pieces.extend(_fill([line[:budget] for line in block.split("\n")], budget, "\n"))
    return _fill(pieces, budget, "\n\n")


def telegram_digest(digest: Digest, jobs: List[Job], health: SourceHealth,
                    companies: Sequence[Dict[str, Any]] = ()) -> List[str]:
    return pack(digest_blocks(digest, jobs, health, _TelegramText, companies), TELEGRAM_BUDGET)


def discord_digest(digest: Digest, jobs: List[Job], health: SourceHealth,
                   companies: Sequence[Dict[str, Any]] = ()) -> List[str]:
    return pack(digest_blocks(digest, jobs, health, _DiscordText, companies), DISCORD_BUDGET)


def _report(digest: Digest, subject: str, body: str, companies: Sequence[Dict[str, Any]], mark: Any,
            budget: int) -> List[str]:
    paragraphs = [mark.plain(p) for p in body.replace("\r\n", "\n").split("\n\n") if p.strip()]
    return pack([mark.bold(subject)] + paragraphs + company_blocks(digest, companies, mark), budget)


# --------------------------------------------------------------------------- sending

def _json(response: requests.Response) -> Dict[str, Any]:
    try:
        data = response.json()
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _error_text(response: requests.Response) -> str:
    """What the service said, without the address the request went to."""
    data = _json(response)
    said = data.get("description") or data.get("message") or ""  # Telegram's name, then Discord's
    return f"HTTP {response.status_code}" + (f" ({said})" if said else "")


def _retry_after(response: requests.Response) -> float:
    """Seconds the service asked for: Discord says it at the top, Telegram under "parameters"."""
    data = _json(response)
    parameters = data.get("parameters") if isinstance(data.get("parameters"), dict) else {}
    wait = data.get("retry_after") or parameters.get("retry_after") or response.headers.get("Retry-After") \
        or RETRY_SECONDS
    try:
        return min(float(wait), MAX_WAIT_SECONDS)
    except (TypeError, ValueError):
        return RETRY_SECONDS


def post(url: str, payload: Dict[str, Any]) -> Tuple[bool, str]:
    """POST one message. (sent, why not). A dropped connection or "slow down" is tried again;
    a refusal is not, because the same request would be refused again."""
    error = ""
    for attempt in range(1, ATTEMPTS + 1):
        try:
            response = requests.post(url, json=payload, timeout=30)
        except requests.RequestException as exc:
            # Only its kind: the text of the error holds the address, and the address the secret.
            error = type(exc).__name__
            if attempt < ATTEMPTS:
                pause(RETRY_SECONDS * attempt)
            continue
        if response.status_code == 429:
            error = "HTTP 429 (asked to slow down)"
            if attempt < ATTEMPTS:
                pause(_retry_after(response))
            continue
        if response.ok:
            return True, ""
        error = _error_text(response)
        if response.status_code < 500:
            break
        if attempt < ATTEMPTS:
            pause(RETRY_SECONDS * attempt)
    return False, error


DISCORD_NOT_A_WEBHOOK = ("DISCORD_WEBHOOK_URL is not a Discord webhook address. Copy it again from the channel's "
                         "settings: Integrations, Webhooks, Copy Webhook URL.")
DISCORD_UNKNOWN_WEBHOOK = ("Discord does not know this webhook. It may have been deleted: make a new one and update "
                           "the DISCORD_WEBHOOK_URL secret.")


def _telegram_hint(error: str) -> str:
    lowered = error.lower()
    if "401" in error or "404" in error:
        return "Telegram does not know this bot token. Check the TELEGRAM_BOT_TOKEN secret."
    if "chat not found" in lowered:
        return ("Telegram cannot find the chat. Check the TELEGRAM_CHAT_ID secret, and open your bot "
                "in Telegram and press Start: a bot cannot write to you first.")
    if "blocked" in lowered or "403" in error:
        return "The bot may not write to you. Open it in Telegram and press Start (or unblock it)."
    return ""


def send_telegram(secrets: Secrets, messages: List[str]) -> bool:
    url = f"https://api.telegram.org/bot{secrets.telegram_bot_token}/sendMessage"
    for number, text in enumerate(messages, 1):
        sent, error = post(url, {"chat_id": secrets.telegram_chat_id, "text": text, "parse_mode": "HTML",
                                 "link_preview_options": {"is_disabled": True}})
        if not sent:
            print(f"[ERROR] Telegram: message {number} of {len(messages)} was not sent: {error}")
            hint = _telegram_hint(error)
            if hint:
                print(f"[HINT] {hint}")
            return False
    print(f"[OK] Sent on Telegram ({len(messages)} message{'s' if len(messages) != 1 else ''}).")
    return True


def is_discord_webhook(url: str) -> bool:
    """https://discord.com/api/webhooks/<id>/<token>, as Discord's "Copy Webhook URL" gives it."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    return (parts.scheme == "https" and host in ("discord.com", "discordapp.com", "ptb.discord.com", "canary.discord.com")
            and re.fullmatch(r"/api(?:/v\d+)?/webhooks/\d+/[\w-]+/?", parts.path) is not None)


def send_discord(secrets: Secrets, messages: List[str]) -> bool:
    address = secrets.discord_webhook_url
    if not is_discord_webhook(address):
        print(f"[ERROR] Discord: {DISCORD_NOT_A_WEBHOOK}")
        return False
    # wait=true: Discord answers only once the message is saved, and says so if it was not.
    url = address.split("?")[0].rstrip("/") + "?wait=true"
    for number, text in enumerate(messages, 1):
        # Job text must never ping anyone: no @everyone, no roles, no users.
        sent, error = post(url, {"content": text, "allowed_mentions": {"parse": []},
                                 "flags": DISCORD_SUPPRESS_EMBEDS})
        if not sent:
            print(f"[ERROR] Discord: message {number} of {len(messages)} was not sent: {error}")
            if "404" in error or "401" in error:
                print(f"[HINT] {DISCORD_UNKNOWN_WEBHOOK}")
            return False
    print(f"[OK] Sent on Discord ({len(messages)} message{'s' if len(messages) != 1 else ''}).")
    return True


# --------------------------------------------------------------------------- before a run

def _check_telegram(secrets: Secrets) -> str:
    """"typing..." for a few seconds: the only question that also tells whether the bot may write
    to you. Nothing is left in the chat."""
    url = f"https://api.telegram.org/bot{secrets.telegram_bot_token}/sendChatAction"
    return _refusal(lambda: requests.post(url, json={"chat_id": secrets.telegram_chat_id, "action": "typing"}, timeout=30),
                    "Telegram", _telegram_hint)


def _check_discord(secrets: Secrets) -> str:
    """Reads the webhook's name and channel. It posts nothing."""
    address = secrets.discord_webhook_url
    if not is_discord_webhook(address):
        return DISCORD_NOT_A_WEBHOOK
    return _refusal(lambda: requests.get(address.split("?")[0].rstrip("/"), timeout=30),
                    "Discord", lambda error: DISCORD_UNKNOWN_WEBHOOK if "404" in error or "401" in error else "")


def _refusal(ask: Callable[[], requests.Response], name: str, hint: Callable[[str], str]) -> str:
    """Why a service refuses the secret, or "". Only a clear refusal counts: no answer, "slow
    down" and a fault on its side say nothing about the secret."""
    try:
        response = ask()
    except requests.RequestException as exc:
        # Only its kind: the text of the error holds the address, and the address the secret.
        print(f"[WARN] Could not check {name}: {type(exc).__name__}")
        return ""
    if response.ok or response.status_code == 429 or response.status_code >= 500:
        return ""
    error = _error_text(response)
    return hint(error) or f"{name} refused the request: {error}"


def refused(profile: Profile, secrets: Secrets) -> Dict[str, str]:
    """The chosen channels that will not take your secrets, each with what to check. Asked before
    a run: a wrong password is then known in seconds, and costs no job page and none of the
    Google Jobs quota."""
    checks = {EMAIL: mailer.check_login, TELEGRAM: _check_telegram, DISCORD: _check_discord}
    found = {channel: checks[channel](secrets) for channel in profile.notify}
    return {channel: reason for channel, reason in found.items() if reason}


def _send_each(profile: Profile, senders: Dict[str, Callable[[], bool]]) -> Dict[str, bool]:
    results: Dict[str, bool] = {}
    for channel in profile.notify:
        try:
            results[channel] = bool(senders[channel]())
        except Exception as exc:  # one channel's bug must not stop the others
            print(f"[ERROR] {NAMES[channel]}: {type(exc).__name__} while sending")
            results[channel] = False
    return results


def send_digest(profile: Profile, secrets: Secrets, digest: Digest, jobs: List[Job], health: SourceHealth,
                run_time: str, subject: str, companies: Sequence[Dict[str, Any]] = ()) -> Dict[str, bool]:
    """The new jobs on every chosen channel. Channel -> whether all of it went out."""
    return _send_each(profile, {
        EMAIL: lambda: mailer.send(secrets, subject, digest.plain_text(subject, jobs, health, companies),
                                   digest.html(jobs, run_time, health, companies)),
        TELEGRAM: lambda: send_telegram(secrets, telegram_digest(digest, jobs, health, companies)),
        DISCORD: lambda: send_discord(secrets, discord_digest(digest, jobs, health, companies)),
    })


def send_report(profile: Profile, secrets: Secrets, digest: Digest, subject: str, body: str,
                companies: Sequence[Dict[str, Any]] = ()) -> Dict[str, bool]:
    """A short plain-text message (the "nothing new" note, a source alert) on every chosen channel."""
    text = "\r\n".join([body, "", *digest.companies_text(companies)]) if companies else body
    return _send_each(profile, {
        EMAIL: lambda: mailer.send(secrets, subject, text),
        TELEGRAM: lambda: send_telegram(secrets, _report(digest, subject, body, companies, _TelegramText, TELEGRAM_BUDGET)),
        DISCORD: lambda: send_discord(secrets, _report(digest, subject, body, companies, _DiscordText, DISCORD_BUDGET)),
    })


def summary(results: Dict[str, bool]) -> str:
    """For the log and the run page: "Email ✅ · Telegram ❌"."""
    return " · ".join(f"{NAMES[channel]} {'✅' if sent else '❌'}" for channel, sent in results.items())


def failed(results: Dict[str, bool]) -> List[str]:
    return [NAMES[channel] for channel, sent in results.items() if not sent]

