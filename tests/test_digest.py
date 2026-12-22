import datetime

import pytest

from jobsieve.digest import MAX_HTML_BYTES, MAYBE, Digest, quiet_report_kind
from jobsieve.sieve import REGION_HOME, REGION_RELOCATION, REGION_REMOTE
from jobsieve.sources.base import STATUS_FAILED, STATUS_OK, SourceHealth
from jobsieve.texts import TEXTS, rejection_group
from tests.helpers import make_profile

NOW = datetime.datetime(2026, 11, 13, 7, 20, tzinfo=datetime.timezone.utc)
TODAY = "2026-11-13"

JOBS = [
    {"title": "Junior .NET Developer", "company": "Acme", "location": "Cairo, Egypt", "url": "https://example.com/1",
     "source": "LinkedIn", "posted_ago": "2 days ago", "region": REGION_HOME, "match_score": 87, "min_years": 1,
     "junior": True, "matched_skills": ["Angular", "EF Core"]},
    {"title": "Backend Engineer, New Grad", "company": "Beta <Labs>", "location": "Egypt (remote)",
     "url": "https://example.com/2?a=1&b=2", "source": "Workable", "region": REGION_HOME, "match_score": 54,
     "min_years": None, "stack_not_named": True, "matched_skills": []},
    {"title": "C# Developer", "company": "Gamma", "location": "Worldwide", "url": "https://example.com/3",
     "source": "Himalayas", "region": REGION_REMOTE, "match_score": 60, "min_years": 3, "matched_skills": []},
    {"title": ".NET Developer", "company": "Delta", "location": "Dubai, United Arab Emirates",
     "url": "https://example.com/4", "source": "Talent.com", "region": REGION_RELOCATION, "match_score": 70,
     "min_years": 2, "matched_skills": []},
]


def _health():
    health = SourceHealth()
    health.record("LinkedIn", STATUS_OK, 51)
    return health


# ------------------------------------------------------------------ the digest

@pytest.mark.parametrize("language", ["en", "ar"])
def test_digest_html_has_every_job_in_its_group(language):
    digest = Digest(make_profile(email_language=language))
    page = digest.html(JOBS, "2026-11-13 09:20", _health())
    assert f'lang="{language}"' in page
    positions = [page.index(digest.html_text("heading_" + g) + "</td>")
                 for g in (REGION_HOME, REGION_REMOTE, REGION_RELOCATION, MAYBE)]
    assert positions == sorted(positions)
    for job in JOBS:
        assert job["url"].replace("&", "&amp;") in page
    assert "Beta &lt;Labs&gt;" in page  # escaped
    assert ">LinkedIn</strong> 51" in page
    assert digest.headline(JOBS) in page


def _many(count):
    """Jobs with a full card's worth of text, scored from `count` down."""
    return [{**JOBS[0], "title": f"Junior .NET Developer (Team {n})", "url": f"https://example.com/jobs/{n}", "match_score": count - n,
             "matched_skills": ["Angular", "EF Core", "SQL Server", "Docker", "Azure", "Git"]} for n in range(count)]


@pytest.mark.parametrize("language", ["en", "ar"])
def test_a_long_digest_stays_under_the_size_gmail_shows_whole(language):
    # Gmail hides the end of a message over 102 KB: 40 cards were 127 KB.
    digest, jobs = Digest(make_profile(email_language=language)), _many(100)
    page = digest.html(jobs, "2026-11-13 09:20", _health())
    assert len(page.encode("utf-8")) <= MAX_HTML_BYTES < 102 * 1024
    positions = [page.index(f'href="{job["url"]}"') for job in jobs]  # every job is there, best first
    assert positions == sorted(positions)
    cards = page.count(digest.text("open_job"))
    assert 5 < cards < 35  # the best on cards, the rest as lines with their score and years
    assert f'{jobs[-1]["match_score"]} / {digest.years_label(jobs[-1])}' in page


def test_a_usual_digest_has_every_job_on_a_card():
    digest = Digest(make_profile())
    assert digest.html(_many(25), "2026-11-13 09:20", _health()).count(digest.text("open_job")) == 25


def test_headline_counts_in_both_languages():
    sure, maybe = JOBS[0], JOBS[1]
    english = Digest(make_profile())
    assert english.headline([sure]) == "1 job got through for you"
    assert english.headline([sure] * 12) == "12 jobs got through for you"
    assert english.headline([maybe]) == "1 job worth a look"
    assert english.headline([maybe] * 2) == "2 jobs worth a look"
    arabic = Digest(make_profile(email_language="ar"))
    assert arabic.headline([sure] * 2) == "وظيفتان اجتازتا الفلترة"
    assert arabic.headline([sure] * 4) == "4 وظائف اجتازت الفلترة"
    assert arabic.headline([sure] * 15) == "15 وظيفة اجتازت الفلترة"
    assert arabic.headline([maybe] * 2) == "وظيفتان قد تناسبانك"
    assert arabic.headline([maybe] * 3) == "3 وظائف قد تناسبك"


def test_your_highlight_skills_come_first_and_are_marked():
    digest = Digest(make_profile(highlight_skills=["EF Core"]))
    card = digest.job_card(JOBS[0])
    assert card.index(">EF Core<") < card.index(">Angular<")
    assert card.count("#fdf1c7") == 1  # only the highlighted skill is filled


def test_a_source_in_trouble_is_shown_in_the_footer():
    health = _health()
    health.record("Talent.com", STATUS_FAILED, 0, "HTTP 403")
    page = Digest(make_profile()).html(JOBS, "2026-11-13 09:20", health)
    assert ">Talent.com</strong> HTTP 403" in page
    assert "Talent.com (HTTP 403)" in page  # the warning above the footer


def test_english_and_arabic_have_the_same_sentences():
    assert set(TEXTS["en"]) <= set(TEXTS["ar"])


def test_headings_name_your_country_in_your_language():
    assert Digest(make_profile()).heading(REGION_REMOTE) == "🌍 Remote, open to Egypt"
    assert "مصر" in Digest(make_profile(email_language="ar")).heading(REGION_REMOTE)
    assert "Germany" in Digest(make_profile(stack="java", home_country="DE", highlight_skills=[])).heading(REGION_HOME)


def test_years_label_warns_at_your_maximum():
    digest = Digest(make_profile(max_years_experience=3))
    assert digest.years_label({"min_years": None}) == "Years of experience not stated"
    assert digest.years_label({"min_years": 0}) == "No experience needed"
    assert digest.years_label({"min_years": 2}) == "Asks for 2 years of experience"
    assert not digest.at_years_limit({"min_years": 2}) and digest.at_years_limit({"min_years": 3})
    assert not digest.at_years_limit({"min_years": None})
    assert Digest(make_profile(email_language="ar")).years_label({"min_years": 2}) == "تطلب سنتين خبرة"


def test_score_badges():
    digest = Digest(make_profile())
    assert [digest.score_tier(s) for s in (80, 75, 60, 55, 54)] == ["strong", "strong", "good", "good", "possible"]
    assert digest.score_badge(80)[0] == "Strong"
    assert Digest(make_profile(email_language="ar")).score_badge(54)[0] == "محتملة"


def test_footer_names_your_highlight_skills_only_when_you_have_some():
    assert "Angular" in Digest(make_profile()).footer_text()
    assert "mentions" not in Digest(make_profile(highlight_skills=[])).footer_text()


def test_tally_leaves_out_groups_you_did_not_ask_for():
    page = Digest(make_profile(relocate_to=[], remote=False)).html(JOBS[:1], "now", _health())
    assert "Relocation" not in page and "🌍 Remote" not in page


def test_plain_text_lists_jobs_with_links():
    digest = Digest(make_profile())
    text = digest.plain_text("subject", JOBS, _health())
    assert "1. Junior .NET Developer - Acme (Cairo, Egypt) [87]" in text
    assert "https://example.com/4" in text
    assert "(the ad does not name the stack)" in text


def test_the_subject_counts_the_jobs_that_name_no_stack_apart():
    sure, maybe = JOBS[0], JOBS[1]
    english = Digest(make_profile())
    assert english.subject([sure] * 4, "13/11") == "🎯 4 new .NET jobs (13/11)"
    assert english.subject([sure], "13/11") == "🎯 1 new .NET job (13/11)"
    assert english.subject(JOBS, "13/11") == "🎯 3 new .NET jobs + 1 worth a look (13/11)"
    assert english.subject([maybe], "13/11") == "🔎 1 job worth a look (13/11)"
    arabic = Digest(make_profile(email_language="ar"))
    assert arabic.subject([sure], "13/11") == "🎯 وظيفة .NET جديدة (13/11)"
    assert arabic.subject([sure] * 2, "13/11") == "🎯 وظيفتا .NET جديدتان (13/11)"
    assert arabic.subject(JOBS, "13/11") == "🎯 3 وظائف .NET جديدة + 1 قد تناسبك (13/11)"
    assert arabic.subject([sure] * 11, "13/11") == "🎯 11 وظيفة .NET جديدة (13/11)"
    assert arabic.subject([maybe], "13/11") == "🔎 وظيفة واحدة قد تناسبك (13/11)"


def test_a_job_that_names_no_stack_is_not_counted_with_your_country():
    digest = Digest(make_profile())
    page = digest.html(JOBS, "now", _health())
    assert page.count("Worth a look") == 2  # its tally cell and its heading
    assert page.index("Junior .NET Developer") < page.index("C# Developer") < page.index("Backend Engineer, New Grad")
    text = digest.plain_text("subject", JOBS, _health())
    assert "4. Backend Engineer, New Grad - Beta <Labs> (Egypt (remote)) [54]" in text
    # Nothing to tell apart: no empty group.
    assert "Worth a look" not in digest.html(JOBS[:1], "now", _health())


def test_the_stack_name_in_an_arabic_heading_reads_left_to_right():
    page = Digest(make_profile(email_language="ar")).html(JOBS, "now", _health())
    assert 'لا يذكر <span dir="ltr" style="unicode-bidi:isolate;">.NET</span>)</td>' in page


def test_the_email_uses_no_negative_margin():
    # Gmail drops them, and the tally then sits 16px off the headline.
    for language in ("en", "ar"):
        assert ":-" not in Digest(make_profile(email_language=language)).html(JOBS, "now", _health())


# ------------------------------------------------------------------ a run with nothing new

def test_first_quiet_run_of_the_day_sends_the_empty_report():
    assert quiet_report_kind({}, TODAY, has_failures=False, now=NOW) == "empty"


def test_no_second_report_the_same_day_or_on_a_day_a_digest_went_out():
    # The digest sets last_email_date too, so the evening run stays quiet.
    assert quiet_report_kind({"last_email_date": TODAY}, TODAY, has_failures=False, now=NOW) is None


def test_next_day_sends_again():
    assert quiet_report_kind({"last_email_date": "2026-11-12"}, TODAY, has_failures=False, now=NOW) == "empty"


def test_a_failed_source_turns_the_report_into_an_alert():
    assert quiet_report_kind({}, TODAY, has_failures=True, now=NOW) == "alert"


def test_alert_respects_its_cooldown_but_still_allows_the_daily_report():
    meta = {"last_alert_at": (NOW - datetime.timedelta(hours=3)).isoformat(), "last_email_date": "2026-11-12"}
    assert quiet_report_kind(meta, TODAY, has_failures=True, now=NOW) == "empty"


def test_empty_report_can_be_switched_off():
    assert quiet_report_kind({}, TODAY, has_failures=False, now=NOW, send_empty=False) is None
    assert quiet_report_kind({}, TODAY, has_failures=True, now=NOW, send_empty=False) == "alert"


def test_rejection_reasons_are_grouped():
    assert rejection_group("Seniority in title: 'senior'") == "seniority"
    assert rejection_group("Listed in 'Germany' and not stated as open to Egypt") == "remote_closed"
    assert rejection_group("Asks for 5+ years of experience") == "years"
    assert rejection_group("No real .NET requirement in the description") == "not_stack"
    assert rejection_group("Not in Egypt or a country you would move to") == "location"
    assert rejection_group("something new") == "other"


def test_every_group_has_a_label_in_both_languages():
    from jobsieve.texts import REJECTION_GROUPS
    for _, group in REJECTION_GROUPS + [("", "other")]:
        for language in ("en", "ar"):
            assert f"group_{group}" in TEXTS[language]


def test_quiet_report_text():
    digest = Digest(make_profile())
    stats = {"fetched": 71, "new": 59, "rejected": 59, "deferred": 0}
    reasons = {"seniority": 30, "not_stack": 12, "other": 1}
    subject, body = digest.quiet_report("empty", _health(), stats, reasons, "now", "13/11")
    assert subject == "📭 No new .NET jobs today (13/11)"
    assert "Fetched 71 jobs, 59 of them new, 59 turned down." in body
    assert body.index("Wrong seniority: 30") < body.index("Not a .NET job: 12")
    assert "LinkedIn: 51" in body

    health = _health()
    health.record("RemoteOK", STATUS_FAILED, 0, "HTTP 403")
    subject, body = digest.quiet_report("alert", health, stats, reasons, "now", "13/11")
    assert subject.startswith("⚠️")
    assert "RemoteOK: HTTP 403" in body


def test_quiet_report_in_arabic():
    digest = Digest(make_profile(email_language="ar"))
    stats = {"fetched": 10, "new": 4, "rejected": 4, "deferred": 0}
    subject, body = digest.quiet_report("empty", _health(), stats, {"years": 4}, "now", "13/11")
    assert subject.startswith("📭") and ".NET" in subject
    assert "جُلبت 10 وظيفة، منها 4 جديدة، ورُفضت 4." in body
    assert "تطلب سنوات خبرة أكثر: 4" in body
