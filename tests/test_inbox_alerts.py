"""Job-alert emails read from the inbox (jobsieve/sources/inbox_alerts.py).

The alert fixtures are made up: each copies the card layout of one site's alert email, with
invented jobs, companies and ids. The parser was checked against real alert emails of all
five sites before these were written.
"""

import datetime
import imaplib
from email.message import EmailMessage

import pytest

from jobsieve import run, store
from jobsieve.profile import Secrets
from jobsieve.sources import base, collect, company_boards, google_jobs, inbox_alerts, linkedin, remote_boards, talent
from jobsieve.sources.base import STATUS_FAILED, STATUS_OK, STATUS_SKIPPED
from tests.helpers import CATALOG, fixture_text, make_context, make_profile, make_sieve

UTC = datetime.timezone.utc
HINTS = inbox_alerts.CountryHints.from_catalog(CATALOG)
SIEVE = make_sieve()


def _jobs(site):
    return inbox_alerts.parse_alert(site, fixture_text(f"alert_{site}.html"), HINTS)


def _by_title(jobs, title):
    return next(job for job in jobs if job["title"] == title)


def _judge(job, sieve=SIEVE):
    return sieve.evaluate(job["title"], job["company"], job["location"], job["description"],
                          remote_hint=job["remote_hint"])


# ------------------------------------------------------------------ the five layouts

def test_the_fixtures_are_made_up_and_hold_no_address():
    for site in inbox_alerts.SITES:
        html = fixture_text(f"alert_{site}.html")
        assert "Made up for the tests" in html
        assert "@" not in html


def test_indeed_gives_each_job_with_the_country_of_its_site():
    jobs = _jobs("indeed")
    assert [job["title"] for job in jobs] == [
        "Junior .NET Developer", "Senior .NET Engineer", "Account Manager", "Software Engineer I - Data Platform"]
    job = jobs[0]
    assert job["company"] == "Nile Ledger"
    # The card says "Cairo"; the link is on eg.indeed.com.
    assert job["location"] == "Cairo, Egypt"
    assert job["source"] == "Indeed alert"
    assert job["id"] == "indeed:1a2b3c4d5e6f7a80"
    assert job["url"] == "https://eg.indeed.com/viewjob?jk=1a2b3c4d5e6f7a80"
    assert job["age_days"] == 2 and job["posted_ago"] == "2 days ago"
    assert jobs[1]["age_days"] == 0  # "Just posted"
    assert jobs[2]["url"] == "https://eg.indeed.com/viewjob?jk=3c4d5e6f7a8091a2"  # a "pagead" link


def test_bayt_gives_city_and_country_and_skips_the_view_all_link():
    jobs = _jobs("bayt")
    assert len(jobs) == 4
    job = _by_title(jobs, ".Net Developer")
    assert job["company"] == "Indus Code Works"
    assert job["location"] == "Pune, India"
    assert job["url"] == "https://www.bayt.com/en/india/jobs/net-developer-70000002/"
    assert job["id"] == "bayt:70000002"
    assert _by_title(jobs, ".NET Full Stack Engineer")["age_days"] == 1  # "Yesterday"
    # The card names only the city; the link says /en/uae/.
    assert _by_title(jobs, "Junior C# Developer")["location"] == "Dubai, United Arab Emirates"
    assert "View all" not in [job["title"] for job in jobs]


def test_tanqeeb_reads_the_company_past_the_work_type():
    jobs = _jobs("tanqeeb")
    assert len(jobs) == 2
    # The card reads: title, "Hybrid", a bullet, "2 days ago", company, place.
    job = _by_title(jobs, "Full-Stack Developer")
    assert job["company"] == "Delta Freight Systems"
    assert job["location"] == "Alexandria, Egypt"
    assert job["age_days"] == 2
    assert job["url"] == "https://www.tanqeeb.com/jobs-in-middle-east/all/jobs/030000002.html"


def test_wuzzuf_unwraps_the_tracking_link_and_keeps_the_skill_tags():
    jobs = _jobs("wuzzuf")
    assert len(jobs) == 4
    job = _by_title(jobs, ".NET Developer")
    assert job["company"] == "Sphinx Systems"
    assert job["location"] == "Cairo, Egypt"
    assert job["url"] == "https://wuzzuf.net/jobs/p/qx1nl2mk3a-net-developer-sphinx-systems-cairo-egypt"
    assert "awstrack" not in job["url"] and "utm_" not in job["url"]
    assert job["posted_ago"] == "2 days ago"
    assert "0-2 Yrs of Exp" in job["description"] and ".Net" in job["description"]


def test_wuzzuf_link_inside_a_sentence_is_not_a_job():
    # "You recently applied to Junior Software Engineer at Example Corp."
    assert "Junior Software Engineer" not in [job["title"] for job in _jobs("wuzzuf")]


def test_wuzzuf_country_comes_from_the_link_when_the_card_names_only_the_city():
    # The weekly recommendations email writes "Maadi, Cairo".
    html = ('<table><tr><td><a href="https://x.awstrack.me/L0/https:%2F%2Fwuzzuf.net%2Fjobs%2Fp%2F'
            'nw6fyadpavi9-software-integration-engineer-acme-cairo-egypt%3Futm_source=wuzzuf/1/abc">'
            "Software Integration Engineer</a></td></tr><tr><td>Acme -</td><td>Maadi, Cairo</td></tr>"
            "<tr><td>1 month ago</td><td>Full Time</td><td>1-Click Apply</td></tr>"
            "<tr><td>Entry Level · -2 Yrs of Exp</td></tr></table>")
    (job,) = inbox_alerts.parse_alert("wuzzuf", html, HINTS)
    assert job["company"] == "Acme"
    assert job["location"] == "Maadi, Cairo, Egypt"
    assert job["age_days"] == 30
    assert job["description"] == "Entry Level · -2 Yrs of Exp"


def test_glassdoor_reads_the_company_before_the_title():
    jobs = _jobs("glassdoor")
    assert len(jobs) == 3
    # The card reads: company, "4.1 ★", title, place, salary, "3d".
    job = _by_title(jobs, ".NET Developer")
    assert job["company"] == "Nile Ledger"
    assert job["location"] == "New Cairo"
    assert job["age_days"] == 3 and job["posted_ago"] == "3 days ago"
    assert job["description"] == ""
    assert job["source"] == "Glassdoor alert"
    assert job["id"] == "glassdoor:1000000000001"
    # The email's own link, whole: no shorter address could be checked.
    assert job["url"].startswith("https://www.glassdoor.com/partner/jobListing.htm?")
    assert job["url"].endswith("jobListingId=1000000000001&jrtk=removed")
    # No rating, and "Easy Apply" before the age.
    job = _by_title(jobs, "Senior Software Engineer")
    assert job["company"] == "Delta Freight Systems"
    assert job["location"] == "Heliopolis"
    assert job["posted_ago"] == "today"


@pytest.mark.parametrize("href", [
    "https://www.glassdoor.com.example.net/partner/jobListing.htm?jobListingId=1",
    "https://example.net/r?to=https://www.glassdoor.com/partner/jobListing.htm?jobListingId=1",
])
def test_glassdoor_link_that_does_not_start_on_the_site_is_not_a_job(href):
    html = f'<table><tr><td><a href="{href}"><b>Acme</b><b>.NET Developer</b><b>Cairo</b><b>2d</b></a></td></tr></table>'
    assert inbox_alerts.parse_alert("glassdoor", html, HINTS) == []


def test_job_links_always_lead_to_the_job_site():
    # Whatever the email's link wraps the address in, the saved link is rebuilt on the site.
    html = ('<table><tr><td><a href="https://example.net/r?to=https://wuzzuf.net/jobs/p/abc123-net-developer-acme-cairo-egypt">'
            ".NET Developer</a></td></tr><tr><td>Acme -</td><td>Cairo</td></tr><tr><td>2 days ago</td></tr></table>")
    (job,) = inbox_alerts.parse_alert("wuzzuf", html, HINTS)
    assert job["url"] == "https://wuzzuf.net/jobs/p/abc123-net-developer-acme-cairo-egypt"


@pytest.mark.parametrize("host, location", [
    ("eg", "Cairo, Egypt"), ("uk", "Cairo, United Kingdom"), ("www", "Cairo, United States"),
    ("de", "Cairo, Germany"), ("xx", "Cairo"),
])
def test_indeed_country_comes_from_the_catalog(host, location):
    html = (f'<table><tr><td><h2><a href="https://{host}.indeed.com/viewjob?jk=abc123">.NET Developer</a></h2></td></tr>'
            "<tr><td><p>Acme</p></td></tr><tr><td><p>Cairo</p></td></tr><tr><td><p>Today</p></td></tr></table>")
    (job,) = inbox_alerts.parse_alert("indeed", html, HINTS)
    assert job["location"] == location


@pytest.mark.parametrize("text, days", [
    ("8 hours ago", 0), ("Just posted", 0), ("Today", 0), ("Yesterday", 1), ("Posted 4 days ago", 4),
    ("30+ days ago", 30), ("2 weeks ago", 14), ("1 month ago", 30), ("Cairo, Egypt", None),
    ("6d", 6), ("18h", 0), ("30d+", 30), ("3D Artist", None),
])
def test_age_in_days(text, days):
    assert inbox_alerts.age_in_days(text) == days


# ------------------------------------------------------------------ judged on the title

def test_a_job_from_an_alert_passes_only_when_its_title_names_the_stack():
    passed, refused = [], []
    for site in inbox_alerts.SITES:
        for job in _jobs(site):
            result = _judge(job)
            (passed if result.accepted else refused).append((job["title"], result))
    assert [title for title, _ in passed] == [
        "Junior .NET Developer", ".NET Full Stack Engineer", "Junior C# Developer", ".NET Developer", ".NET Developer"]
    # Nothing more will ever be known about these jobs, so a refusal is final.
    assert all(result.definitive for _, result in refused)
    reasons = {title: result.reason for title, result in refused}
    assert "senior" in reasons["Senior .NET Engineer"].lower()
    assert ".NET" in reasons["Software Engineer I - Data Platform"]  # no .NET in the title
    assert ".NET" in reasons["Full-Stack Developer"]


def test_a_dotnet_job_in_another_country_is_refused_for_its_place():
    assert "Pune, India" in _judge(_by_title(_jobs("bayt"), ".Net Developer")).reason
    assert "Austin, TX" in _judge(_by_title(_jobs("glassdoor"), ".NET Developer (Mid-Level)")).reason


def test_a_cairo_district_without_a_country_is_at_home():
    # Glassdoor's Cairo alerts write "New Cairo", "Heliopolis" or "Cairo Governorate".
    result = _judge(_by_title(_jobs("glassdoor"), ".NET Developer"))
    assert result.accepted and result.region == "home"


def test_the_seniority_in_the_title_decides_without_a_description():
    html = fixture_text("alert_tanqeeb.html").replace("Senior Full Stack Developer", "Full Stack Developer")
    job = _by_title(inbox_alerts.parse_alert("tanqeeb", html, HINTS), "Full Stack Developer (Angular & .NET)")
    assert _judge(job).accepted
    assert not _judge(_by_title(_jobs("tanqeeb"), "Senior Full Stack Developer (Angular & .NET)")).accepted


def test_alert_jobs_never_ask_for_a_description_fetch():
    for site in inbox_alerts.SITES.values():
        assert site["source"] not in run.MAX_DESCRIPTION_FETCHES
    for site in inbox_alerts.SITES:
        assert all("description" in job for job in _jobs(site))


def test_the_runner_judges_alert_jobs_without_reading_their_pages():
    class NoRequests:
        def get(self, *args, **kwargs):
            raise AssertionError("an alert job's page was requested")

    candidates = inbox_alerts.jobs_from_messages(
        [{"site": "bayt", "html": fixture_text("alert_bayt.html"), "date": None}], HINTS)
    outcome = run.judge(candidates, SIEVE, store.load(__import__("pathlib").Path("does-not-exist.json")),
                        NoRequests(), "2026-12-12T09:00:00+00:00")
    assert [job["title"] for job in outcome.matched] == [".NET Full Stack Engineer", "Junior C# Developer"]
    assert outcome.matched[0]["source"] == "Bayt alert"


# ------------------------------------------------------------------ several emails

def test_the_same_job_in_two_emails_is_kept_once_and_old_jobs_are_dropped():
    messages = [{"site": "wuzzuf", "html": fixture_text("alert_wuzzuf.html"), "date": None},
                {"site": "wuzzuf", "html": fixture_text("alert_wuzzuf.html"), "date": None},
                {"site": "glassdoor", "html": fixture_text("alert_glassdoor.html"), "date": None}]
    jobs = inbox_alerts.jobs_from_messages(messages, HINTS, max_age_days=7)
    titles = [job["title"] for job in jobs]
    assert len(titles) == len({job["id"] for job in jobs})
    # "Posted 8 days ago" and "30d+" are past the limit; "Posted 7 days ago" is not.
    assert "Data Modeler Lead" not in titles and ".NET Developer (Mid-Level)" not in titles
    assert "IT Specialist" in titles
    assert len(jobs) == 3 + 2
    assert all("age_days" not in job for job in jobs)


# ------------------------------------------------------------------ the inbox

def _message(sender, html, when, plain_only=False):
    message = EmailMessage()
    message["From"] = sender
    message["To"] = "someone@example.com"
    message["Subject"] = "jobs"
    message["Date"] = when.strftime("%a, %d %b %Y %H:%M:%S +0000")
    message.set_content("plain text")
    if not plain_only:
        message.add_alternative(html, subtype="html")
    return message.as_bytes()


class FakeInbox:
    """Stands in for imaplib.IMAP4_SSL: mail by sender, and a record of what was asked."""

    def __init__(self, mail, refuse_login=False):
        self.mail = mail  # sender domain -> list of raw messages
        self.refuse_login = refuse_login
        self.calls = []
        self.numbered = {}

    def login(self, user, password):
        self.calls.append(("login", user))
        if self.refuse_login:
            raise imaplib.IMAP4.error(f"[AUTHENTICATIONFAILED] {password}")
        return "OK", [b""]

    def select(self, mailbox, readonly=False):
        self.calls.append(("select", mailbox, readonly))
        return "OK", [b"1"]

    def search(self, charset, *criteria):
        self.calls.append(("search",) + criteria)
        sender = criteria[-1].strip('"')
        numbers = []
        for raw in self.mail.get(sender, []):
            number = str(len(self.numbered) + 1).encode()
            self.numbered[number] = raw
            numbers.append(number)
        return "OK", [b" ".join(numbers)]

    def fetch(self, number, what):
        self.calls.append(("fetch", what))
        return "OK", [(b"1 (BODY[] {10}", self.numbered[number]), b")"]

    def logout(self):
        self.calls.append(("logout",))
        return "BYE", [b""]


def _use(monkeypatch, inbox):
    monkeypatch.setattr(inbox_alerts.imaplib, "IMAP4_SSL", lambda host, timeout=None: inbox)


def test_the_inbox_is_read_without_marking_anything_as_read(monkeypatch):
    now = datetime.datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
    inbox = FakeInbox({
        "tanqeeb.com": [_message("Tanqeeb <support@tanqeeb.com>", fixture_text("alert_tanqeeb.html"),
                                 now - datetime.timedelta(hours=5))],
        "indeed.com": [
            # Same calendar day as the cut-off, but before it: IMAP's SINCE only knows days.
            _message("Indeed <alert@jobalert.indeed.com>", "<p>old</p>", now - datetime.timedelta(hours=40)),
            _message("Indeed <alert@jobalert.indeed.com>", fixture_text("alert_indeed.html"),
                     now - datetime.timedelta(hours=2)),
            _message("Indeed <alert@jobalert.indeed.com>", "", now, plain_only=True),
        ],
    })
    _use(monkeypatch, inbox)
    messages = inbox_alerts.read_messages("me@example.com", "secret", now - datetime.timedelta(hours=24),
                                          ["indeed", "tanqeeb"])
    assert [message["site"] for message in messages] == ["indeed", "tanqeeb"]
    assert "Nile Ledger" in messages[0]["html"]
    assert ("select", "INBOX", True) in inbox.calls
    # A day more than the cut-off: Gmail counts SINCE days in the account's time zone.
    assert ("search", "SINCE", "09-Dec-2026", "FROM", '"indeed.com"') in inbox.calls
    assert all(call[1] == "(BODY.PEEK[])" for call in inbox.calls if call[0] == "fetch")
    assert inbox.calls[-1] == ("logout",)


def test_mail_that_only_names_the_site_in_its_display_name_is_ignored(monkeypatch):
    now = datetime.datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
    inbox = FakeInbox({"indeed.com": [
        _message('"jobalert.indeed.com" <someone@example.net>', fixture_text("alert_indeed.html"), now),
        _message("Indeed <alert@notindeed.com>", fixture_text("alert_indeed.html"), now),
    ]})
    _use(monkeypatch, inbox)
    assert inbox_alerts.read_messages("me@example.com", "secret", now - datetime.timedelta(hours=24), ["indeed"]) == []


def test_only_the_newest_emails_of_a_site_are_read(monkeypatch):
    now = datetime.datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
    mail = [_message("Bayt <notify@bayt.com>", f"<p>{n}</p>", now - datetime.timedelta(hours=12 - n)) for n in range(6)]
    _use(monkeypatch, FakeInbox({"bayt.com": mail}))
    messages = inbox_alerts.read_messages("me@example.com", "secret", now - datetime.timedelta(hours=48),
                                          ["bayt"], max_per_site=2)
    assert [message["html"].strip() for message in messages] == ["<p>4</p>", "<p>5</p>"]


def test_a_refused_login_is_reported_without_the_password(monkeypatch):
    inbox = FakeInbox({}, refuse_login=True)
    _use(monkeypatch, inbox)
    with pytest.raises(inbox_alerts.AlertMailError) as caught:
        inbox_alerts.read_messages("me@example.com", "secret-app-password",
                                   datetime.datetime(2026, 12, 10, tzinfo=UTC), ["indeed"])
    assert "secret-app-password" not in str(caught.value)
    assert "App Password" in str(caught.value)
    assert inbox.calls[-1] == ("logout",)


def test_a_connection_failure_is_reported(monkeypatch):
    def refuse(host, timeout=None):
        raise OSError("network is unreachable")
    monkeypatch.setattr(inbox_alerts.imaplib, "IMAP4_SSL", refuse)
    with pytest.raises(inbox_alerts.AlertMailError, match="could not connect"):
        inbox_alerts.read_messages("me@example.com", "secret", datetime.datetime(2026, 12, 10, tzinfo=UTC), ["indeed"])


# ------------------------------------------------------------------ the source

def _context(secrets=None, **profile):
    ctx = make_context(lookback_hours=24, inbox_alerts=True, **profile)
    ctx.secrets = secrets or Secrets()
    return ctx


def test_the_profile_turns_it_on_and_leaves_it_off_by_default():
    assert make_profile().inbox_alerts is False
    assert make_profile(inbox_alerts=True).inbox_alerts is True


def test_it_is_skipped_unless_the_profile_turns_it_on(monkeypatch):
    for module, name in ((linkedin, "scrape"), (talent, "scrape"), (remote_boards, "scrape_arbeitnow"),
                         (google_jobs, "scrape")):
        monkeypatch.setattr(module, name, lambda *args, **kwargs: [])
    monkeypatch.setattr(remote_boards, "REMOTE_ONLY", [])
    monkeypatch.setattr(company_boards, "BOARDS", [])

    def read(*args, **kwargs):
        pytest.fail("the inbox was opened")
    monkeypatch.setattr(inbox_alerts, "read_messages", read)
    ctx = make_context()
    assert collect(ctx, session=None) == []
    entry = next(e for e in ctx.health.entries if e["name"] == inbox_alerts.NAME)
    assert entry["status"] == STATUS_SKIPPED and entry["note"] == "off in your profile"


def test_without_the_gmail_secrets_it_says_which_ones_are_missing(monkeypatch):
    def read(*args, **kwargs):
        pytest.fail("the inbox was opened")
    monkeypatch.setattr(inbox_alerts, "read_messages", read)
    ctx = _context()
    assert inbox_alerts.scrape(ctx) == []
    (entry,) = ctx.health.failures
    assert entry["name"] == inbox_alerts.NAME
    assert "GMAIL_USER and GMAIL_APP_PASSWORD" in entry["note"]


def test_a_mailbox_that_cannot_be_read_is_a_failed_source(monkeypatch):
    def refuse(*args, **kwargs):
        raise inbox_alerts.AlertMailError("the Gmail login was refused (is the App Password still valid?)")
    monkeypatch.setattr(inbox_alerts, "read_messages", refuse)
    ctx = _context(Secrets(gmail_user="me@example.com", gmail_app_password="secret"))
    assert inbox_alerts.scrape(ctx) == []
    (entry,) = ctx.health.failures
    assert "App Password" in entry["note"] and "secret" not in entry["note"]


def test_the_emails_become_candidates(monkeypatch, capsys):
    asked = {}

    def read(user, password, since, sites, max_per_site=inbox_alerts.MAX_EMAILS_PER_SITE):
        asked.update(user=user, since=since, sites=sites, max_per_site=max_per_site)
        return [{"site": "indeed", "html": fixture_text("alert_indeed.html"), "date": None},
                {"site": "tanqeeb", "html": fixture_text("alert_tanqeeb.html"), "date": None}]
    monkeypatch.setattr(inbox_alerts, "read_messages", read)
    ctx = _context(Secrets(gmail_user="me@example.com", gmail_app_password="secret"))
    jobs = inbox_alerts.scrape(ctx)

    # The Indeed job "30+ days ago" is past the age limit.
    assert len(jobs) == 3 + 2
    assert {job["source"] for job in jobs} == {"Indeed alert", "Tanqeeb alert"}
    # Every key the rest of the run reads from a candidate.
    for key in ("id", "raw_id", "title", "company", "location", "remote_hint", "posted_ago", "posted_date",
                "url", "description"):
        assert all(key in job for job in jobs)
    assert ctx.health.entries == [{"name": inbox_alerts.NAME, "status": STATUS_OK, "fetched": 5, "note": ""}]
    assert asked["user"] == "me@example.com"
    assert asked["sites"] == list(inbox_alerts.SITES)
    assert asked["since"] == ctx.cutoff
    log = capsys.readouterr().out
    assert "2 emails read" in log and "Indeed alert 3" in log and "Bayt alert 0" in log
    assert "secret" not in log


def test_a_dry_run_with_inbox_alerts_shows_the_alert_job(tmp_path, monkeypatch):
    profile = tmp_path / "profile.yml"
    profile.write_text("stack: dotnet\nlevel: junior\nmax_years_experience: 3\nhome_country: EG\n"
                       "inbox_alerts: true\n", encoding="utf-8")

    def only_the_inbox(ctx, session, google_skip_reason=None):
        return inbox_alerts.scrape(ctx)
    monkeypatch.setattr(run, "collect", only_the_inbox)
    monkeypatch.setattr(inbox_alerts, "read_messages", lambda *args, **kwargs: [
        {"site": "wuzzuf", "html": fixture_text("alert_wuzzuf.html"), "date": None}])
    monkeypatch.setattr(base, "pause", lambda seconds: None)
    monkeypatch.setenv("GMAIL_USER", "me@example.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "secret")
    monkeypatch.chdir(tmp_path)
    assert run.main(["--profile", str(profile), "--dry-run", "--data-dir", str(tmp_path / "data")]) == 0
    preview = (tmp_path / "data" / "latest_digest.html").read_text(encoding="utf-8")
    assert "Sphinx Systems" in preview and "Wuzzuf alert" in preview
    assert "Senior Oracle Developer" not in preview
