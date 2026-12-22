"""Telegram and Discord: what is written, how it is cut into messages, how a failure is
handled, and a whole run on each choice of channels. Nothing here leaves the machine
(tests/conftest.py)."""

import json

import pytest
import requests

from jobsieve import mailer, notify, run
from jobsieve.digest import Digest
from jobsieve.profile import ProfileError, Secrets
from jobsieve.sources import base, talent
from jobsieve.sources.base import SourceHealth
from tests.helpers import FIXTURES, make_profile

EXAMPLE = FIXTURES.parent.parent / "profile.example.yml"
# Made up, in the shape of the real ones, and put together here so that no secret scanner
# takes them for real ones.
TOKEN = "1234567890:" + "FAKE-token_" * 3 + "xy"
WEBHOOK = "https://discord.com/api/webhooks/" + "1" * 18 + "/" + "fake-webhook_" * 4
SECRETS = Secrets(gmail_user="me@example.com", gmail_app_password="abcdabcdabcdabcd",
                  telegram_bot_token=TOKEN, telegram_chat_id="987654321", discord_webhook_url=WEBHOOK)


def _job(n=1, title="Junior .NET Developer", region="home", **extra):
    job = {"id": f"talent:{n}", "title": title, "company": "Acme Software", "location": "Cairo, Egypt",
           "url": f"https://eg.talent.com/view?id={n}", "source": "Talent.com", "match_score": 87, "region": region,
           "min_years": 1, "junior": True, "matched_skills": ["SQL Server", "Angular"], "stack_not_named": False}
    job.update(extra)
    return job


def _health(problem=False):
    health = SourceHealth()
    health.record("Talent.com", base.STATUS_OK, 12)
    if problem:
        health.entries.append({"name": "Workable", "status": base.STATUS_FAILED, "fetched": 0, "note": "HTTP 503"})
    return health


class _Answer:
    def __init__(self, status=200, data=None, headers=None):
        self.status_code, self._data, self.headers = status, data, headers or {}
        self.ok = status < 400

    def json(self):
        if self._data is None:
            raise ValueError("no JSON")
        return self._data


def _posts(monkeypatch, answers):
    """Stand in for requests.post: gives `answers` in turn (the last one repeats) and records calls."""
    calls, waits = [], []

    def post(url, json=None, timeout=None):
        calls.append({"url": url, "json": json})
        answer = answers[min(len(calls), len(answers)) - 1]
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(notify.requests, "post", post)
    monkeypatch.setattr(notify, "pause", waits.append)
    return calls, waits


# ------------------------------------------------------------------ the profile

def test_email_is_the_channel_unless_the_profile_says_otherwise():
    assert make_profile().notify == ["email"]
    assert make_profile(notify=[]).notify == ["email"]
    assert make_profile(notify="telegram").notify == ["telegram"]
    assert make_profile(notify=["Discord", "email", "discord"]).notify == ["discord", "email"]


def test_an_unknown_channel_is_refused_with_the_choices():
    with pytest.raises(ProfileError, match="email, telegram, discord"):
        make_profile(notify=["whatsapp"])


def test_only_the_chosen_channels_need_their_secrets():
    nothing = Secrets()
    assert notify.missing_secrets(make_profile(), nothing) == ["GMAIL_USER", "GMAIL_APP_PASSWORD"]
    assert notify.missing_secrets(make_profile(notify=["telegram"]), nothing) == ["TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"]
    assert notify.missing_secrets(make_profile(notify=["discord"]), nothing) == ["DISCORD_WEBHOOK_URL"]
    assert notify.missing_secrets(make_profile(notify=["telegram", "discord", "email"]), SECRETS) == []
    half = Secrets(telegram_bot_token=TOKEN)
    assert notify.missing_secrets(make_profile(notify=["telegram"]), half) == ["TELEGRAM_CHAT_ID"]


# ------------------------------------------------------------------ what is written

def test_a_telegram_digest_has_the_same_facts_as_the_email():
    digest = Digest(make_profile())
    [message] = notify.telegram_digest(digest, [_job()], _health())
    assert "<b>1 job got through for you</b>" in message
    assert "Junior .NET, living in Egypt" in message
    assert '<b>87</b> Strong  <a href="https://eg.talent.com/view?id=1">Junior .NET Developer</a>' in message
    assert "Acme Software, Cairo, Egypt" in message
    assert "Asks for 1 year of experience. Entry level. via Talent.com" in message
    assert "Angular, SQL Server" in message  # the highlighted skill first
    assert "Sources with a problem" not in message


def test_telegram_text_from_a_listing_cannot_break_the_html():
    digest = Digest(make_profile())
    job = _job(title="C# <Backend> Developer & Tester", company="R&D <Labs>",
               url='https://example.com/job?a=1&b="2"')
    [message] = notify.telegram_digest(digest, [job], _health())
    assert "C# &lt;Backend&gt; Developer &amp; Tester" in message
    assert "R&amp;D &lt;Labs&gt;" in message
    assert 'href="https://example.com/job?a=1&amp;b=&quot;2&quot;"' in message
    assert "<Backend>" not in message


def test_discord_text_from_a_listing_is_not_read_as_formatting():
    digest = Digest(make_profile())
    job = _job(title="Full-Stack *Lead* [C#] @everyone", company="- Acme_Soft | Labs",
               url="https://example.com/jobs/view (1)")
    [message] = notify.discord_digest(digest, [job], _health())
    assert "[Full-Stack \\*Lead\\* \\[C#\\] @everyone](https://example.com/jobs/view%20%281%29)" in message
    assert "\n\\- Acme\\_Soft \\| Labs, Cairo, Egypt" in message  # a leading "-" would start a list
    assert "**87** Strong" in message


def test_the_digest_names_each_group_once_and_the_sources_in_trouble():
    digest = Digest(make_profile())
    jobs = [_job(1), _job(2, title=".NET Developer"), _job(3, region="relocation", location="Dubai, United Arab Emirates")]
    [message] = notify.telegram_digest(digest, jobs, _health(problem=True))
    assert message.count("Egypt</b>") == 1 and message.count("Relocation</b>") == 1
    assert message.index("Egypt</b>") < message.index("id=1") < message.index("id=2") < message.index("Relocation</b>")
    assert "Sources with a problem this run: Workable (HTTP 503)" in message


def test_a_job_that_names_no_stack_comes_after_the_others_and_is_not_counted_with_them():
    digest = Digest(make_profile())
    jobs = [_job(1, stack_not_named=True, match_score=50), _job(2), _job(3, region="remote")]
    [message] = notify.telegram_digest(digest, jobs, _health())
    assert message.startswith("🎯 <b>2 jobs got through for you</b>")
    assert message.index("id=2") < message.index("id=3") < message.index("Worth a look (the ad does not name .NET)</b>") < message.index("id=1")


def test_a_job_that_names_no_stack_carries_the_warning_and_arabic_reads_as_arabic():
    digest = Digest(make_profile(email_language="ar"))
    [message] = notify.telegram_digest(digest, [_job(stack_not_named=True, match_score=41)], _health())
    assert "وظيفة واحدة قد تناسبك" in message
    assert "<b>41</b> محتملة" in message
    assert "الإعلان لا يذكر .NET بالاسم" in message


@pytest.mark.parametrize("build, budget, limit", [
    (notify.telegram_digest, notify.TELEGRAM_BUDGET, 4096),
    (notify.discord_digest, notify.DISCORD_BUDGET, 2000),
])
def test_a_long_digest_is_cut_between_jobs_into_messages_that_fit(build, budget, limit):
    digest = Digest(make_profile())
    jobs = [_job(n, title=f"Junior .NET Developer number {n} with a rather long title to fill the line") for n in range(1, 41)]
    messages = build(digest, jobs, _health())
    assert len(messages) > 1 and all(len(m) <= budget < limit for m in messages)
    text = "\n\n".join(messages)
    assert all(f"view?id={n}" in text for n in range(1, 41))
    # No job is cut in two: every message ends with a whole job (its skills line).
    assert all(m.rstrip().endswith("Angular, SQL Server") for m in messages)


def test_pack_keeps_blocks_whole_and_cuts_only_one_that_cannot_fit():
    assert notify.pack(["aaaa", "bbbb", "cc"], 10) == ["aaaa\n\nbbbb", "cc"]
    assert notify.pack(["x" * 30], 10) == ["x" * 10]
    # A block too long for one message is cut between its lines, never inside one.
    assert notify.pack(["head", "aaaa\nbbbb\ncccc"], 9) == ["head", "aaaa\nbbbb", "cccc"]
    assert notify.pack([], 10) == []


# ------------------------------------------------------------------ sending

def test_telegram_is_sent_to_your_bot_and_chat_as_html_without_link_previews(monkeypatch, capsys):
    calls, _ = _posts(monkeypatch, [_Answer(200, {"ok": True})])
    assert notify.send_telegram(SECRETS, ["one", "two"])
    assert [c["url"] for c in calls] == [f"https://api.telegram.org/bot{TOKEN}/sendMessage"] * 2
    assert calls[0]["json"] == {"chat_id": "987654321", "text": "one", "parse_mode": "HTML",
                                "link_preview_options": {"is_disabled": True}}
    assert "Sent on Telegram (2 messages)" in capsys.readouterr().out


def test_discord_is_sent_to_your_webhook_and_can_ping_nobody(monkeypatch, capsys):
    calls, _ = _posts(monkeypatch, [_Answer(200, {"id": "1"})])
    assert notify.send_discord(SECRETS, ["one"])
    assert calls[0]["url"] == WEBHOOK + "?wait=true"
    assert calls[0]["json"] == {"content": "one", "allowed_mentions": {"parse": []}, "flags": 4}
    assert "Sent on Discord (1 message)" in capsys.readouterr().out


@pytest.mark.parametrize("address", [
    "http://discord.com/api/webhooks/123/abc",           # not https
    "https://example.com/api/webhooks/123/abc",          # another site
    "https://discord.com.example.com/api/webhooks/123/abc",
    "https://discord.com/channels/123/456",              # a channel link, not a webhook
    "abc",
])
def test_an_address_that_is_not_a_discord_webhook_is_never_posted_to(monkeypatch, capsys, address):
    calls, _ = _posts(monkeypatch, [_Answer(200)])
    assert not notify.send_discord(Secrets(discord_webhook_url=address), ["one"])
    assert calls == [] and "not a Discord webhook address" in capsys.readouterr().out


def test_other_forms_of_a_discord_webhook_address_are_accepted():
    for address in (WEBHOOK, WEBHOOK + "/", WEBHOOK.replace("discord.com", "discordapp.com"),
                    WEBHOOK.replace("/api/", "/api/v10/"), WEBHOOK.replace("discord.com", "canary.discord.com")):
        assert notify.is_discord_webhook(address)


def test_slow_down_is_obeyed_and_the_message_sent_again(monkeypatch):
    slow_telegram = _Answer(429, {"ok": False, "description": "Too Many Requests", "parameters": {"retry_after": 7}})
    calls, waits = _posts(monkeypatch, [slow_telegram, _Answer(200, {"ok": True})])
    assert notify.send_telegram(SECRETS, ["one"]) and len(calls) == 2 and waits == [7.0]
    slow_discord = _Answer(429, {"message": "You are being rate limited.", "retry_after": 1.5})
    calls, waits = _posts(monkeypatch, [slow_discord, _Answer(200, {"id": "1"})])
    assert notify.send_discord(SECRETS, ["one"]) and waits == [1.5]
    # Never longer than MAX_WAIT_SECONDS: a run must not hang on one message.
    calls, waits = _posts(monkeypatch, [_Answer(429, {"retry_after": 900}), _Answer(200, {})])
    assert notify.post("https://example.com/x", {})[0] and waits == [notify.MAX_WAIT_SECONDS]


def test_a_refusal_is_not_tried_again_and_says_what_to_check(monkeypatch, capsys):
    calls, _ = _posts(monkeypatch, [_Answer(400, {"ok": False, "description": "Bad Request: chat not found"})])
    assert not notify.send_telegram(SECRETS, ["one", "two"])
    assert len(calls) == 1
    out = capsys.readouterr().out
    assert "message 1 of 2 was not sent: HTTP 400 (Bad Request: chat not found)" in out
    assert "TELEGRAM_CHAT_ID" in out and "press Start" in out

    calls, _ = _posts(monkeypatch, [_Answer(401, {"ok": False, "description": "Unauthorized"})])
    assert not notify.send_telegram(SECRETS, ["one"])
    assert "TELEGRAM_BOT_TOKEN" in capsys.readouterr().out

    calls, _ = _posts(monkeypatch, [_Answer(404, {"message": "Unknown Webhook", "code": 10015})])
    assert not notify.send_discord(SECRETS, ["one"]) and len(calls) == 1
    out = capsys.readouterr().out
    assert "HTTP 404 (Unknown Webhook)" in out and "DISCORD_WEBHOOK_URL" in out


def test_a_server_error_or_a_dropped_connection_is_tried_again(monkeypatch):
    calls, waits = _posts(monkeypatch, [_Answer(502), requests.ConnectionError("boom"), _Answer(200, {"ok": True})])
    assert notify.send_telegram(SECRETS, ["one"]) and len(calls) == 3 and len(waits) == 2
    calls, _ = _posts(monkeypatch, [_Answer(503)])
    assert not notify.send_telegram(SECRETS, ["one"]) and len(calls) == notify.ATTEMPTS


def test_the_secret_never_reaches_the_log(monkeypatch, capsys):
    # requests puts the address in its errors, and the address holds the bot token or the webhook.
    error = requests.ConnectionError(f"HTTPSConnectionPool(host='api.telegram.org'): Max retries exceeded with url: "
                                     f"/bot{TOKEN}/sendMessage")
    _posts(monkeypatch, [error])
    assert not notify.send_telegram(SECRETS, ["one"])
    _posts(monkeypatch, [requests.ConnectionError(f"Max retries exceeded with url: {WEBHOOK}")])
    assert not notify.send_discord(SECRETS, ["one"])
    _posts(monkeypatch, [_Answer(404, {"message": "Unknown Webhook"})])
    assert not notify.send_discord(SECRETS, ["one"])
    out = capsys.readouterr().out
    assert "ConnectionError" in out
    assert TOKEN not in out and TOKEN.split(":")[1] not in out
    assert WEBHOOK not in out and WEBHOOK.rsplit("/", 1)[1] not in out


def test_one_channel_failing_does_not_stop_the_others(monkeypatch):
    profile = make_profile(notify=["email", "telegram", "discord"])
    monkeypatch.setattr(mailer, "send", lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("bug")))
    calls, _ = _posts(monkeypatch, [_Answer(200, {"ok": True})])
    sent = notify.send_report(profile, SECRETS, Digest(profile), "📭 No new .NET jobs today", "jobsieve ran.\r\n\r\nFetched 10 jobs.")
    assert sent == {"email": False, "telegram": True, "discord": True}
    assert notify.summary(sent) == "Email ❌ · Telegram ✅ · Discord ✅" and notify.failed(sent) == ["Email"]
    assert calls[0]["json"]["text"] == "<b>📭 No new .NET jobs today</b>\n\njobsieve ran.\n\nFetched 10 jobs."
    assert calls[1]["json"]["content"] == "**📭 No new .NET jobs today**\n\njobsieve ran.\n\nFetched 10 jobs."


# ------------------------------------------------------------------ the whole run

DOTNET_DESC = ("We build web APIs with C#, ASP.NET Core, Entity Framework Core and SQL Server. "
               "1 year of experience.")


def _run(monkeypatch, tmp_path, channels, env, answers=None, match=True, email_ok=True, expect=0):
    """One run of the example profile sending by `channels`, with one matching job (or none).
    Returns what was emailed, what was posted, and seen_jobs.json."""
    emails = []
    profile_path = tmp_path / "profile.yml"
    profile_path.write_text(EXAMPLE.read_text(encoding="utf-8").replace("notify: [email]", f"notify: [{', '.join(channels)}]"),
                            encoding="utf-8")
    assert f"notify: [{', '.join(channels)}]" in profile_path.read_text(encoding="utf-8")

    def fake_collect(ctx, session, google_skip_reason=None):
        ctx.health.record(talent.NAME, base.STATUS_OK, 1)
        if not match:
            return []
        return [{"id": "talent:1", "raw_id": "1", "source": talent.NAME, "title": "Junior .NET Developer",
                 "company": "Acme Software", "location": "Cairo, Egypt", "remote_hint": False,
                 "url": "https://eg.talent.com/view?id=1", "description": DOTNET_DESC}]

    monkeypatch.setattr(run, "collect", fake_collect)
    monkeypatch.setattr(base, "pause", lambda seconds: None)
    monkeypatch.setattr(mailer, "send", lambda secrets, subject, text, html=None: emails.append(subject) or email_ok)
    calls, _ = _posts(monkeypatch, answers or [_Answer(200, {"ok": True})])
    for name in ("GMAIL_USER", "GMAIL_APP_PASSWORD", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "DISCORD_WEBHOOK_URL",
                 "JSEARCH_RAPIDAPI_KEY"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary.md"))
    monkeypatch.chdir(tmp_path)
    data = tmp_path / "data"
    assert run.main(["--profile", str(profile_path), "--data-dir", str(data)]) == expect
    seen_file = data / "seen_jobs.json"
    return emails, calls, json.loads(seen_file.read_text(encoding="utf-8")) if seen_file.exists() else None


TELEGRAM_ENV = {"TELEGRAM_BOT_TOKEN": TOKEN, "TELEGRAM_CHAT_ID": "987654321"}
DISCORD_ENV = {"DISCORD_WEBHOOK_URL": WEBHOOK}
GMAIL_ENV = {"GMAIL_USER": "someone@example.com", "GMAIL_APP_PASSWORD": "not-a-real-password"}


def test_a_telegram_only_profile_needs_no_gmail_and_sends_the_job(monkeypatch, tmp_path):
    emails, calls, seen = _run(monkeypatch, tmp_path, ["telegram"], TELEGRAM_ENV)
    assert emails == [] and len(calls) == 1
    assert "Junior .NET Developer</a>" in calls[0]["json"]["text"]
    assert "talent:1" in seen["ids"]
    assert "- Sent by: Telegram ✅" in (tmp_path / "summary.md").read_text(encoding="utf-8")


def test_a_discord_only_profile_sends_the_job(monkeypatch, tmp_path):
    emails, calls, seen = _run(monkeypatch, tmp_path, ["discord"], DISCORD_ENV)
    assert emails == [] and len(calls) == 1
    assert "[Junior .NET Developer](https://eg.talent.com/view?id=1)" in calls[0]["json"]["content"]
    assert "talent:1" in seen["ids"]


def test_a_run_stops_before_fetching_when_a_chosen_channel_has_no_secret(monkeypatch, tmp_path, capsys):
    emails, calls, seen = _run(monkeypatch, tmp_path, ["email", "telegram"], GMAIL_ENV, expect=1)
    assert emails == [] and calls == [] and seen is None
    out = capsys.readouterr().out
    assert "TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID must be set" in out and "email, telegram" in out


def test_every_chosen_channel_gets_the_job(monkeypatch, tmp_path):
    emails, calls, seen = _run(monkeypatch, tmp_path, ["email", "telegram", "discord"],
                               {**GMAIL_ENV, **TELEGRAM_ENV, **DISCORD_ENV})
    assert len(emails) == 1 and [c["url"].split("/")[2] for c in calls] == ["api.telegram.org", "discord.com"]
    assert "- Sent by: Email ✅ · Telegram ✅ · Discord ✅" in (tmp_path / "summary.md").read_text(encoding="utf-8")


def test_a_job_that_arrived_one_way_is_not_sent_again_when_another_way_failed(monkeypatch, tmp_path, capsys):
    refused = [_Answer(403, {"ok": False, "description": "Forbidden: bot was blocked by the user"})]
    emails, calls, seen = _run(monkeypatch, tmp_path, ["email", "telegram"], {**GMAIL_ENV, **TELEGRAM_ENV}, refused)
    assert len(emails) == 1 and "talent:1" in seen["ids"]
    out = capsys.readouterr().out
    assert "Not sent on Telegram" in out and "press Start" in out
    assert "- Sent by: Email ✅ · Telegram ❌" in (tmp_path / "summary.md").read_text(encoding="utf-8")


def test_a_job_that_arrived_nowhere_is_tried_again_next_run(monkeypatch, tmp_path, capsys):
    refused = [_Answer(401, {"ok": False, "description": "Unauthorized"})]
    emails, calls, seen = _run(monkeypatch, tmp_path, ["email", "telegram"], {**GMAIL_ENV, **TELEGRAM_ENV}, refused,
                               email_ok=False, expect=1)
    assert seen["ids"] == {} and seen["signatures"] == {}
    assert "Nothing was sent" in capsys.readouterr().out


def test_the_nothing_new_note_goes_to_the_chosen_channel_once_a_day(monkeypatch, tmp_path):
    emails, calls, seen = _run(monkeypatch, tmp_path, ["discord"], DISCORD_ENV, [_Answer(200, {"id": "1"})], match=False)
    assert emails == [] and len(calls) == 1
    assert calls[0]["json"]["content"].startswith("**📭 No new .NET jobs today")
    assert seen["meta"]["last_email_date"]
    emails, calls, seen = _run(monkeypatch, tmp_path, ["discord"], DISCORD_ENV, [_Answer(200, {"id": "1"})], match=False)
    assert calls == []  # already told today


def test_a_dry_run_sends_nothing_and_needs_no_secret(monkeypatch, tmp_path):
    monkeypatch.setattr(run, "collect", lambda ctx, session, google_skip_reason=None: [])
    profile_path = tmp_path / "profile.yml"
    profile_path.write_text(EXAMPLE.read_text(encoding="utf-8").replace("notify: [email]", "notify: [telegram, discord]"),
                            encoding="utf-8")
    for name in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "DISCORD_WEBHOOK_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
    assert run.main(["--profile", str(profile_path), "--dry-run", "--data-dir", str(tmp_path / "data")]) == 0
