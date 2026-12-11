"""No test reaches Telegram, Discord or Gmail: each way out is replaced by a refusal, and a
test that sends puts its own stand-in over it."""

import pytest

from jobsieve import mailer, notify


@pytest.fixture(autouse=True)
def no_real_sending(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("a test tried to send for real")

    monkeypatch.setattr(notify.requests, "post", refuse)
    monkeypatch.setattr(mailer.smtplib, "SMTP_SSL", refuse)
