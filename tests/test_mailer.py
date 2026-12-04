import smtplib

from jobsieve import mailer
from jobsieve.profile import Secrets

SECRETS = Secrets(gmail_user="me@example.com", gmail_app_password="abcdabcdabcdabcd")


class _FakeSMTP:
    """Stands in for smtplib.SMTP_SSL. `script` lists what each connection does at login."""

    script = []
    sent = []

    def __init__(self, *args, **kwargs):
        self.action = _FakeSMTP.script.pop(0)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def login(self, user, password):
        if self.action == "drop":
            raise smtplib.SMTPServerDisconnected("Connection unexpectedly closed")
        if self.action == "refuse":
            raise smtplib.SMTPAuthenticationError(535, b"Username and Password not accepted")

    def send_message(self, msg):
        _FakeSMTP.sent.append(msg)


def _send_with(monkeypatch, script):
    _FakeSMTP.script = list(script)
    _FakeSMTP.sent = []
    monkeypatch.setattr(mailer.smtplib, "SMTP_SSL", _FakeSMTP)
    monkeypatch.setattr(mailer, "pause", lambda seconds: None)
    return mailer.send(SECRETS, "subject", "body", "<p>body</p>")


def test_email_goes_to_yourself_when_no_recipient_is_set(monkeypatch):
    assert _send_with(monkeypatch, ["ok"]) is True
    msg = _FakeSMTP.sent[0]
    assert msg["To"] == "me@example.com"
    assert msg.get_body(preferencelist=("html",)).get_content().strip() == "<p>body</p>"


def test_email_is_retried_after_gmail_drops_the_connection(monkeypatch, capsys):
    # A real failure: "Connection unexpectedly closed", twice in a row.
    assert _send_with(monkeypatch, ["drop", "ok"]) is True
    assert len(_FakeSMTP.sent) == 1
    assert "SMTPServerDisconnected during login" in capsys.readouterr().out


def test_email_gives_up_after_the_last_attempt(monkeypatch, capsys):
    assert _send_with(monkeypatch, ["drop"] * mailer.SMTP_ATTEMPTS) is False
    assert _FakeSMTP.sent == []
    out = capsys.readouterr().out
    assert "Could not send the email" in out
    # The real cause: the Google password was changed, which revokes App Passwords.
    assert "create a new App Password" in out


def test_refused_login_is_not_retried(monkeypatch, capsys):
    assert _send_with(monkeypatch, ["refuse", "ok"]) is False
    assert _FakeSMTP.script == ["ok"]  # the second connection was never opened
    assert "Gmail refused the login (SMTP 535)" in capsys.readouterr().out
