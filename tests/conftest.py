"""No test reaches Telegram, Discord or Gmail: each way out is replaced by a refusal, and a
test that sends, or reads the inbox, puts its own stand-in over it."""

import pytest

from jobsieve import mailer, notify
from jobsieve.sources import inbox_alerts


@pytest.fixture(autouse=True)
def no_real_sending(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("a test tried to send for real")

    monkeypatch.setattr(notify.requests, "post", refuse)
    monkeypatch.setattr(mailer.smtplib, "SMTP_SSL", refuse)

    def refuse_inbox(*args, **kwargs):
        raise AssertionError("a test tried to open a real inbox")

    monkeypatch.setattr(inbox_alerts.imaplib, "IMAP4_SSL", refuse_inbox)
