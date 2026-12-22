"""Before a run: do the channels take your secrets? A new user's likeliest mistake is a wrong
password, and it must be seen: in seconds, on the run's page, and as a failed run."""

import json
import smtplib

import pytest
import requests

from jobsieve import mailer, notify, run
from jobsieve.notify import refused
from jobsieve.sources import base
from tests.helpers import make_profile
from tests.test_notify import DISCORD_ENV, EXAMPLE, GMAIL_ENV, SECRETS, TELEGRAM_ENV, TOKEN, WEBHOOK, _Answer


def _gmail(monkeypatch, error=None):
    """Gmail that takes the login, or raises `error` at it. Returns the logins it saw."""
    logins = []

    class Server:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def login(self, user, password):
            logins.append((user, password))
            if error:
                raise error

    monkeypatch.setattr(mailer.smtplib, "SMTP_SSL", Server)
    return logins


BAD_PASSWORD = smtplib.SMTPAuthenticationError(535, b"Username and Password not accepted")


def _web(monkeypatch, method, answer):
    calls = []

    def ask(url, json=None, timeout=None):
        calls.append({"url": url, "json": json})
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(notify.requests, method, ask)
    return calls


# ------------------------------------------------------------------ one channel at a time

def test_a_good_gmail_login_passes_and_sends_nothing(monkeypatch):
    logins = _gmail(monkeypatch)
    assert refused(make_profile(), SECRETS) == {}
    assert logins == [("me@example.com", "abcdabcdabcdabcd")]


def test_a_refused_gmail_login_names_the_secrets_to_check(monkeypatch):
    _gmail(monkeypatch, BAD_PASSWORD)
    assert refused(make_profile(), SECRETS) == {
        "email": "Gmail refused the login (SMTP 535). Check the GMAIL_USER and GMAIL_APP_PASSWORD secrets."}


@pytest.mark.parametrize("error", [smtplib.SMTPServerDisconnected("Connection unexpectedly closed"), TimeoutError()])
def test_a_dropped_connection_does_not_blame_the_password(monkeypatch, capsys, error):
    _gmail(monkeypatch, error)
    assert refused(make_profile(), SECRETS) == {}
    assert "Could not check the Gmail login" in capsys.readouterr().out


def test_telegram_is_asked_with_typing_and_not_with_a_message(monkeypatch):
    calls = _web(monkeypatch, "post", _Answer(200, {"ok": True}))
    assert refused(make_profile(notify=["telegram"]), SECRETS) == {}
    assert calls == [{"url": f"https://api.telegram.org/bot{TOKEN}/sendChatAction",
                      "json": {"chat_id": "987654321", "action": "typing"}}]


@pytest.mark.parametrize("status, said, advice", [
    (401, "Unauthorized", "Check the TELEGRAM_BOT_TOKEN secret"),
    (400, "Bad Request: chat not found", "Check the TELEGRAM_CHAT_ID secret"),
    (403, "Forbidden: bot was blocked by the user", "press Start"),
    (400, "Bad Request: something else", "Telegram refused the request: HTTP 400 (Bad Request: something else)"),
])
def test_what_telegram_refuses_comes_with_what_to_check(monkeypatch, status, said, advice):
    _web(monkeypatch, "post", _Answer(status, {"ok": False, "description": said}))
    assert advice in refused(make_profile(notify=["telegram"]), SECRETS)["telegram"]


def test_a_deleted_discord_webhook_is_noticed_without_posting(monkeypatch):
    calls = _web(monkeypatch, "get", _Answer(404, {"message": "Unknown Webhook"}))
    assert "Discord does not know this webhook" in refused(make_profile(notify=["discord"]), SECRETS)["discord"]
    assert [call["url"] for call in calls] == [WEBHOOK]


@pytest.mark.parametrize("answer", [_Answer(429), _Answer(502), requests.ConnectionError(f"no route to {WEBHOOK}")])
def test_a_service_in_trouble_does_not_blame_the_secret(monkeypatch, capsys, answer):
    _web(monkeypatch, "get", answer)
    assert refused(make_profile(notify=["discord"]), SECRETS) == {}
    assert WEBHOOK not in capsys.readouterr().out


# ------------------------------------------------------------------ the whole run

def _run(monkeypatch, tmp_path, channels, env, on_github=True, send_ok=True):
    """One run with no matching job. Returns its exit code and how many times jobs were fetched."""
    fetched = []

    def fake_collect(ctx, session, google_skip_reason=None):
        fetched.append(1)
        ctx.health.record("Remotive", base.STATUS_OK, 0)
        return []

    profile = tmp_path / "profile.yml"
    profile.write_text(EXAMPLE.read_text(encoding="utf-8").replace("notify: [email]", f"notify: [{', '.join(channels)}]"),
                       encoding="utf-8")
    monkeypatch.setattr(notify, "refused", refused)
    monkeypatch.setattr(run, "collect", fake_collect)
    monkeypatch.setattr(notify, "send_report", lambda *a, **k: {channel: send_ok for channel in channels})
    for name in (*GMAIL_ENV, *TELEGRAM_ENV, *DISCORD_ENV, "JSEARCH_RAPIDAPI_KEY", "GITHUB_STEP_SUMMARY"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("GITHUB_ACTIONS", "true" if on_github else "")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    monkeypatch.chdir(tmp_path)
    return run.main(["--profile", str(profile), "--data-dir", str(tmp_path / "data")]), len(fetched)


def test_a_wrong_password_fails_the_run_before_any_job_is_fetched(monkeypatch, tmp_path, capsys):
    # It used to end as a green run when no job matched: the refusal was only in the log.
    _gmail(monkeypatch, BAD_PASSWORD)
    assert _run(monkeypatch, tmp_path, ["email"], GMAIL_ENV) == (1, 0)
    out = capsys.readouterr().out
    assert "::error::Email: Gmail refused the login (SMTP 535)" in out
    assert GMAIL_ENV["GMAIL_APP_PASSWORD"] not in out
    assert not (tmp_path / "data").exists()  # still a first run, with Google Jobs unread


def test_on_your_own_computer_the_message_is_plain(monkeypatch, tmp_path, capsys):
    _gmail(monkeypatch, BAD_PASSWORD)
    assert _run(monkeypatch, tmp_path, ["email"], GMAIL_ENV, on_github=False) == (1, 0)
    out = capsys.readouterr().out
    assert "[ERROR] Email: Gmail refused the login" in out and "::" not in out


def test_one_channel_that_works_is_enough_to_go_on(monkeypatch, tmp_path, capsys):
    _gmail(monkeypatch)
    _web(monkeypatch, "post", _Answer(401, {"ok": False, "description": "Unauthorized"}))
    assert _run(monkeypatch, tmp_path, ["email", "telegram"], {**GMAIL_ENV, **TELEGRAM_ENV}) == (0, 1)
    assert "::warning::Telegram: Telegram does not know this bot token" in capsys.readouterr().out


def test_a_missing_secret_is_named_on_the_run_page(monkeypatch, tmp_path, capsys):
    assert _run(monkeypatch, tmp_path, ["email"], {}) == (1, 0)
    assert "::error::GMAIL_USER and GMAIL_APP_PASSWORD must be set" in capsys.readouterr().out


def test_a_nothing_new_message_that_could_not_be_sent_fails_the_run(monkeypatch, tmp_path, capsys):
    # The login was fine a minute before, and then Gmail dropped the connection every time.
    _gmail(monkeypatch)
    assert _run(monkeypatch, tmp_path, ["email"], GMAIL_ENV, send_ok=False) == (1, 1)
    assert "::error::No new job this run, and the message that says so could not be sent" in capsys.readouterr().out
    seen = json.loads((tmp_path / "data" / "seen_jobs.json").read_text(encoding="utf-8"))
    assert "last_email_date" not in seen["meta"]  # the next run says it
