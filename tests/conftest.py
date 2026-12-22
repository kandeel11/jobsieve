"""No test reaches Telegram, Discord, Gmail or GitHub: each way out is replaced by a refusal, and
a test that sends, or reads the inbox or a release, puts its own stand-in over it. A whole run
finds its secrets good; the tests of that check use the real one (tests/test_check_secrets.py).

pytest.fail and not an exception: the code under test catches exceptions, so that one broken
channel or source does not stop the others, and would hide the refusal."""

import pytest

from jobsieve import mailer, notify, update
from jobsieve.sources import inbox_alerts


@pytest.fixture(autouse=True)
def no_real_sending(monkeypatch):
    def refuse(*args, **kwargs):
        pytest.fail("a test tried to send for real")

    monkeypatch.setattr(notify.requests, "post", refuse)
    monkeypatch.setattr(notify.requests, "get", refuse)
    monkeypatch.setattr(notify, "refused", lambda profile, secrets: {})
    monkeypatch.setattr(mailer.smtplib, "SMTP_SSL", refuse)

    def refuse_inbox(*args, **kwargs):
        pytest.fail("a test tried to open a real inbox")

    monkeypatch.setattr(inbox_alerts.imaplib, "IMAP4_SSL", refuse_inbox)

    def refuse_github(*args, **kwargs):
        pytest.fail("a test tried to reach GitHub")

    monkeypatch.setattr(update.urllib.request, "urlopen", refuse_github)
    monkeypatch.setattr(update, "TEMPLATE_URL", "no-template-in-this-test")
