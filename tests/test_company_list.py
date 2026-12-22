"""The weekly list of companies in your country that hire for your stack or role
(jobsieve/company_list.py), alone and in whole runs. Nothing here leaves the machine
(tests/conftest.py)."""

import datetime
import json

import pytest

from jobsieve import company_list, mailer, notify, run, store
from jobsieve.digest import Digest
from jobsieve.sources import base
from tests.helpers import FIXTURES, make_profile, make_sieve

EXAMPLE = FIXTURES.parent.parent / "profile.example.yml"
TODAY = datetime.date(2026, 12, 22)
NOW = "2026-12-22T11:22:00+00:00"
SENIOR = "Seniority in title: 'senior'"
YEARS = "Asks for 5+ years of experience"
SIEVE = make_sieve()


def _ad(title, company, location="Cairo, Egypt", number=1):
    return {"id": f"remotive:{number}", "title": title, "company": company, "location": location,
            "url": f"https://example.com/jobs/{number}"}


NILE = _ad("Senior Full Stack Software Engineer (.NET & React/Next.js)", "Nile Soft", number=1)
DELTA = _ad("ETIC, Full Stack Developer ( Python, Node, React, +.NET), Senior Associate", "Delta Centre", number=2)
LOTUS = _ad(".NET Tech Lead", "Lotus", number=3)


# ------------------------------------------------------------------ which ads count

@pytest.mark.parametrize("ad, reason, expected", [
    (NILE, SENIOR, True),
    (DELTA, SENIOR, True),
    (dict(NILE, location="Riyadh, Saudi Arabia"), SENIOR, False),  # a country to move to, not home
    (dict(NILE, title="Senior Full Stack Developer"), SENIOR, False),  # names no .NET
    (dict(NILE, company="Confidential"), SENIOR, False),
    (dict(NILE, company="Bright Talent Partners"), SENIOR, False),  # hires for someone else
    (dict(NILE, company="Company"), SENIOR, False),  # written when a listing has no company name
    (dict(NILE, company="Remote Company"), SENIOR, False),
    (NILE, "Different kind of role: 'erp'", False),
    (NILE, "Nationals only: 'saudi national'", False),
])
def test_which_ads_name_a_company_that_uses_your_stack(ad, reason, expected):
    assert company_list.is_lead(SIEVE, ad, "", reason) is expected


def test_an_ad_that_asks_for_too_many_years_counts_through_its_description():
    ad = _ad("Backend Developer", "Nile Soft")
    assert company_list.is_lead(SIEVE, ad, "5+ years of experience with C# and ASP.NET Core", YEARS)
    assert not company_list.is_lead(SIEVE, ad, "5+ years of experience with Java and Spring", YEARS)


# A real ad (Himalayas, 2026-12-22), and its line that names .NET.
DYNAMICS = _ad("Senior Developer MSD (Microsoft Dynamics)", "Oasis IT", "Egypt (remote)", number=7)
DYNAMICS_TEXT = ("Minimum of 8 years of extensive work experience using MS Dynamics CRM 365. Strong and solid "
                 "hands-on Experience as a developer with C#, ASP.net, .Net core and Web APIs.")


def test_an_ad_for_another_role_does_not_count_though_its_text_names_the_stack():
    assert not company_list.is_lead(SIEVE, DYNAMICS, DYNAMICS_TEXT, SENIOR)
    assert company_list.is_lead(SIEVE, dict(DYNAMICS, title="Senior Developer"), DYNAMICS_TEXT, SENIOR)
    assert company_list.is_lead(SIEVE, dict(DYNAMICS, title="Senior .NET Developer (Sitecore)"), "", SENIOR)


def test_it_works_for_any_stack_country_and_level():
    java = make_sieve(stack="java", home_country="DE", relocate_to=[], highlight_skills=[])
    assert company_list.is_lead(java, _ad("Senior Java Developer", "Nordlicht", "Berlin, Germany"), "", SENIOR)
    assert not company_list.is_lead(java, dict(NILE, location="Berlin, Germany"), "", SENIOR)
    # To a senior, a junior ad is the wrong level that shows who has a team.
    senior = make_sieve(level="senior", max_years_experience=10)
    junior_ad = _ad("Junior .NET Developer", "Nile Soft")
    ok, reason = senior.is_title_acceptable(junior_ad["title"])
    assert not ok and company_list.is_lead(senior, junior_ad, "", reason)


def test_it_works_for_a_role_and_keeps_its_industry_check():
    pm = make_sieve(stack=None, role="project_manager", highlight_skills=[])
    assert company_list.is_lead(pm, _ad("Senior IT Project Manager", "Nile Soft"), "", SENIOR)
    building = "Agile software reports for the site. Manage the construction of villas."
    assert not company_list.is_lead(pm, _ad("Senior Construction Project Manager", "Nile Homes"), building, SENIOR)
    assert not company_list.is_lead(pm, _ad("Senior Project Manager", "Nile Homes"), "", SENIOR)  # no sign of tech


# ------------------------------------------------------------------ what is kept and when it is shown

def _kept(*ads, sieve=SIEVE):
    companies = {}
    for ad in ads:
        company_list.remember(companies, sieve.profile, ad, NOW)
    return companies


def test_one_company_under_two_names_is_one_entry_and_one_ad_counts_once():
    companies = _kept(NILE, NILE, LOTUS, _ad("Senior .NET Developer", "Lotus Group", number=6))
    assert len(companies) == 2
    assert companies["lotus"]["ads"] == ["remotive:3", "remotive:6"]
    assert companies["lotus"]["title"] == "Senior .NET Developer"
    assert companies["nilesoft"]["ads"] == ["remotive:1"]


def _three():
    return _kept(NILE, DELTA, LOTUS, _ad("Senior .NET Developer", "Lotus", number=6))


def test_the_list_goes_out_once_a_week_and_shows_a_company_once():
    companies, meta = _three(), {}
    listed = company_list.due(companies, meta, SIEVE, TODAY)
    assert [entry["name"] for entry in listed][0] == "Lotus"  # two ads
    assert len(listed) == 3
    company_list.mark_shown(listed, meta, TODAY)

    for number in range(10, 13):
        company_list.remember(companies, SIEVE.profile, _ad("Senior .NET Developer", f"Firm{number}", number=number), NOW)
    assert company_list.due(companies, meta, SIEVE, TODAY + datetime.timedelta(days=6)) == []
    later = company_list.due(companies, meta, SIEVE, TODAY + datetime.timedelta(days=7))
    assert sorted(entry["name"] for entry in later) == ["Firm10", "Firm11", "Firm12"]


def test_too_few_companies_wait_and_a_long_list_is_cut():
    assert company_list.due(_kept(NILE, DELTA), {}, SIEVE, TODAY) == []
    many = _kept(*[_ad("Senior .NET Developer", f"Firm{n}", number=n) for n in range(30)])
    assert len(company_list.due(many, {}, SIEVE, TODAY)) == company_list.MAX_LISTED


def test_it_is_on_unless_the_profile_turns_it_off():
    assert make_profile().company_list is True
    assert company_list.due(_three(), {}, make_sieve(company_list=False), TODAY) == []


def test_a_changed_profile_does_not_list_what_the_old_one_found():
    companies = _three()
    java = make_sieve(stack="java", highlight_skills=[])
    assert company_list.due(companies, {}, java, TODAY) == []
    # The same company, now with an ad for the new stack, starts again.
    company_list.remember(companies, java.profile, _ad("Senior Java Developer", "Lotus", number=20), NOW)
    assert companies["lotus"]["ads"] == ["remotive:20"]
    # A company skipped since then leaves the list: two are left, too few to send.
    assert company_list.due(_three(), {}, make_sieve(exclude_companies=["Nile Soft"]), TODAY) == []


def test_the_store_forgets_old_companies_and_keeps_the_file_small(tmp_path, monkeypatch):
    now = datetime.datetime(2026, 12, 22, tzinfo=datetime.timezone.utc)
    seen = store.load(tmp_path / "none.json")
    assert seen["companies"] == {}
    seen["companies"] = {name: {"name": name, "seen_at": (now - datetime.timedelta(days=days)).isoformat()}
                         for name, days in (("old", 130), ("a", 3), ("b", 2), ("c", 1))}
    monkeypatch.setattr(store, "MAX_COMPANIES", 2)
    assert set(store.prune(seen, now)["companies"]) == {"b", "c"}


# ------------------------------------------------------------------ what is written

AWKWARD = [{"name": "A <b> & Sons", "title": "Senior .NET_Dev & C#", "url": "https://example.com/?a=1&b_c=2"}]


def test_the_links_are_searches_with_the_name_escaped():
    assert company_list.careers_search_url("A&B Soft", "Egypt") == "https://www.google.com/search?q=%22A%26B+Soft%22+careers+Egypt"
    assert "keywords=A%26B+Soft+recruiter+Egypt" in company_list.recruiter_search_url("A&B Soft", "Egypt")


@pytest.mark.parametrize("language, heading", [
    ("en", "🏢 Companies in Egypt with .NET jobs"),
    ("ar", '🏢 شركات في مصر لديها وظائف <span dir="ltr" style="unicode-bidi:isolate;">.NET</span>'),
])
def test_the_list_in_the_email_is_escaped_and_absent_when_empty(language, heading):
    digest = Digest(make_profile(email_language=language))
    page = digest.companies_html(AWKWARD)
    assert heading in page and "A &lt;b&gt; &amp; Sons" in page and "?a=1&amp;b_c=2" in page
    assert digest.companies_html([]) == "" and digest.companies_text([]) == []


def test_the_list_in_a_chat_has_links_that_work():
    digest = Digest(make_profile())
    [telegram] = notify.telegram_digest(digest, [], base.SourceHealth(), AWKWARD)
    assert "<b>A &lt;b&gt; &amp; Sons</b>" in telegram
    assert '<a href="https://example.com/?a=1&amp;b_c=2">Senior .NET_Dev &amp; C#</a>' in telegram
    [discord] = notify.discord_digest(digest, [], base.SourceHealth(), AWKWARD)
    # An address with a "_" must not be escaped like the text beside it.
    assert "[Senior .NET\\_Dev & C#](https://example.com/?a=1&b_c=2)" in discord


# ------------------------------------------------------------------ in a whole run

DOTNET_DESC = "We use C# and ASP.NET Core with SQL Server. 1 year of experience."
ADS = [NILE, DELTA, LOTUS, _ad("Senior .NET Developer", "WorkNomads", number=5)]
JUNIOR = _ad("Junior .NET Developer", "Kestrel Labs", number=9)


def _run(monkeypatch, tmp_path, ads, send_ok=True, channel="email", profile="", expect=0):
    """One run in tmp_path in which one source lists `ads`. Returns the messages, as (subject,
    text, html) or the posted chat texts, and seen_jobs.json."""
    def fake_collect(ctx, session, google_skip_reason=None):
        ctx.health.record("Remotive", base.STATUS_OK, len(ads))
        return [dict(ad, raw_id=ad["id"].split(":")[1], source="Remotive", remote_hint=False, description=DOTNET_DESC)
                for ad in ads]

    messages = []
    monkeypatch.setattr(run, "collect", fake_collect)
    monkeypatch.setattr(base, "pause", lambda seconds: None)
    monkeypatch.setattr(mailer, "send", lambda secrets, subject, text, html=None: messages.append((subject, text, html)) or send_ok)
    monkeypatch.setattr(notify, "send_discord", lambda secrets, texts: messages.append("\n\n".join(texts)) or send_ok)
    for name in ("GMAIL_USER", "GMAIL_APP_PASSWORD", "DISCORD_WEBHOOK_URL"):
        monkeypatch.setenv(name, "not-a-real-one")
    for name in ("JSEARCH_RAPIDAPI_KEY", "GITHUB_STEP_SUMMARY", "GITHUB_EVENT_NAME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(run, "local_now", lambda timezone: datetime.datetime(
        2026, 12, 22, 13, 0, tzinfo=datetime.timezone(datetime.timedelta(hours=2))))
    path = tmp_path / "profile.yml"
    path.write_text(EXAMPLE.read_text(encoding="utf-8").replace("notify: [email]", f"notify: [{channel}]") + profile,
                    encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert run.main(["--profile", str(path), "--data-dir", str(tmp_path)]) == expect
    return messages, json.loads((tmp_path / "seen_jobs.json").read_text(encoding="utf-8"))


HEADING = "🏢 Companies in Egypt with .NET jobs"


def test_a_quiet_day_carries_the_list_and_the_next_message_does_not_repeat_it(monkeypatch, tmp_path):
    [(subject, text, _)], seen = _run(monkeypatch, tmp_path, ADS)
    assert subject.startswith("📭")
    assert HEADING in text and "Nile Soft" in text and "Lotus" in text and "WorkNomads" not in text
    assert seen["meta"]["last_companies_date"] == "2026-12-22"

    [(subject, text, _)], seen = _run(monkeypatch, tmp_path, ADS + [JUNIOR])
    assert subject.startswith("🎯") and HEADING not in text


def test_a_digest_carries_the_list_after_its_jobs(monkeypatch, tmp_path):
    [(subject, text, html)], _ = _run(monkeypatch, tmp_path, ADS + [JUNIOR])
    assert subject == "🎯 1 new .NET job (22/12)"  # the companies are not counted as jobs
    assert text.index("Kestrel Labs") < text.index("Nile Soft")
    assert html.index("Kestrel Labs") < html.index("Nile Soft")


@pytest.mark.parametrize("ads", [ADS, ADS + [JUNIOR]])
def test_a_chat_carries_the_list_too(monkeypatch, tmp_path, ads):
    [message], _ = _run(monkeypatch, tmp_path, ads, channel="discord")
    assert f"**{HEADING}**" in message and "[.NET Tech Lead](https://example.com/jobs/3)" in message


def test_the_list_waits_for_the_next_message_when_this_one_fails(monkeypatch, tmp_path):
    _, seen = _run(monkeypatch, tmp_path, ADS + [JUNIOR], send_ok=False, expect=1)
    assert "last_companies_date" not in seen["meta"]
    assert len(seen["companies"]) == 3 and not any(entry.get("shown_at") for entry in seen["companies"].values())


def test_no_extra_message_for_the_list_alone(monkeypatch, tmp_path):
    (tmp_path / "seen_jobs.json").write_text(json.dumps({"meta": {"last_email_date": "2026-12-22"}}), encoding="utf-8")
    messages, seen = _run(monkeypatch, tmp_path, ADS)
    assert messages == [] and len(seen["companies"]) == 3


def test_turned_off_it_keeps_nothing(monkeypatch, tmp_path):
    profile = EXAMPLE.read_text(encoding="utf-8")
    assert "\ncompany_list: true\n" in profile
    monkeypatch.setattr("tests.test_company_list.EXAMPLE", tmp_path / "example.yml")
    (tmp_path / "example.yml").write_text(profile.replace("company_list: true", "company_list: false"), encoding="utf-8")
    [(_, text, _)], seen = _run(monkeypatch, tmp_path, ADS)
    assert HEADING not in text and seen["companies"] == {}
