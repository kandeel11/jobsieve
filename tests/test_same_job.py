"""Tests for same_job.py: one job listed again under another title or company name.

In the first weeks of real runs, Cigna's "Application Developer" (Dubai, Talent.com) was emailed
six times in five days. The names, titles and texts below are the real ones.
"""

import datetime
import itertools
import json

import pytest

from jobsieve import mailer, run, same_job
from jobsieve.sources import base, plan, talent
from tests.helpers import FIXTURES, fixture_json

TEXTS = fixture_json("same_job_descriptions.json")
CIGNA = TEXTS["cigna_healthcare_application_developer"]
UA10 = TEXTS["ua10_healthbridge_application_developer"]
UA10_REWRITE = TEXTS["ua10_healthbridge_full_stack_rewrite"]
QB1 = TEXTS["quantumblack_software_engineer_1"]
QB2 = TEXTS["quantumblack_software_engineer_2"]
EXAMPLE = FIXTURES.parent.parent / "profile.example.yml"


def _job(title, company, description=""):
    return {"title": title, "company": company, "sketch": same_job.sketch(description)}


def _same(a, b):
    return bool(same_job.same_job(a, b)) and bool(same_job.same_job(b, a))


# ------------------------------------------------------------------ the company named differently

@pytest.mark.parametrize("other", [
    "Cigna Healthcare", "Cigna Health and Life Insurance Company", "Cigna Group", "Cigna"])
def test_cigna_under_its_other_names_is_one_job(other):
    assert _same(_job("Application Developer", "Cigna Group"), _job("Application Developer", other))


@pytest.mark.parametrize("a, b", [
    ("United Arab Emirates University, Department of Family Medicine", "United Arab Emirates University"),
    ("Delivery Hero SE", "Delivery Hero"),
    ("Zain", "Zain Bahrain"),
    ("Edenred (United Arab Emirates)", "Edenred"),
])
def test_longer_form_of_the_same_company_name(a, b):
    assert _same(_job("Application Developer", a), _job("Application Developer", b))


@pytest.mark.parametrize("a, b", [
    ("United Bank", "United Arab Emirates University"),   # share only a common first word
    ("Smart Hatch", "Smart Village"),
    ("Confidential", "Confidential"),                     # a board's name for many employers
    ("Confidential", "Confidential Company"),
    ("Cigna Healthcare", "UA10 HealthBridge Corporate Services FZ"),
])
def test_other_companies_with_the_same_title_stay_apart(a, b):
    assert not _same(_job(".NET Developer", a), _job(".NET Developer", b))
    assert not _same(_job(".NET Developer", a), _job(".NET Developer (Angular)", b))


# ------------------------------------------------------------------ the title decorated

@pytest.mark.parametrize("company, plain, decorated", [
    # Each pair was emailed twice.
    ("Cigna Health and Life Insurance Company", "Application Developer", "Full-Stack Application Developer | C# & Angular"),
    ("Van Lanschot Kempen", "Junior .Net Developer", "Junior .Net Developer(EN)"),
    ("Smart Hatch Technologies FZE", ".NET Full Stack Engineer", "Dubai On-Site .NET Full‑Stack Engineer"),
    ("Smart Hatch", ".NET Full Stack Engineer", ".NET Full Stack Engineer — Arabic Speaking"),
    ("Gainwell Technologies", "Early Career C# .Net Developer", "Early Career C#/.NET Developer (Healthcare Applications)"),
    ("N-iX", "Middle .Net Full Stack engineer", "Middle .Net Full-Stack Engineer (with React)"),
    ("Master Works", "OutSystems / .NET, Developer", "OutSystems/.NET Developer - Build Modern Business Apps"),
    ("talabat", "Software Engineer ll - Backend", "Software Engineer II - Backend (DMarts Network Management)"),
    ("Quarks Technosoft Pvt. Ltd", "Full Stack Engineer", "Full-Stack Engineer: React + .NET for Scalable Apps"),
])
def test_same_company_and_one_title_inside_the_other_is_one_job(company, plain, decorated):
    assert _same(_job(plain, company), _job(decorated, company))


@pytest.mark.parametrize("a, b", [
    ("Software Engineer I - Backend", "Software Engineer II - Backend"),        # another level
    ("Software Engineer l - Backend", "Software Engineer ll - Backend"),        # talabat writes I as l
    ("Backend Developer (L2)", "Backend Developer L3"),
    (".NET Developer", "Junior .NET Developer"),
    ("Software Engineer", "Software Engineer Intern"),
    (".NET Developer", "Angular Developer"),                                    # neither holds the other
    ("Developer", ".NET Developer"),                                            # one word says nothing
])
def test_same_company_but_another_role_or_level_stays_apart(a, b):
    assert not _same(_job(a, "talabat"), _job(b, "talabat"))


def test_title_words_read_the_usual_spellings_alike():
    assert same_job.title_words("Fullstack .NET Developer") == same_job.title_words("Full-Stack .Net developer")
    assert same_job.title_words("C#/.NET Backend Engineer") == same_job.title_words("Back-End Engineer, C# .NET")
    assert same_job.title_words("Software Engineer ll") == same_job.title_words("Software Engineer II")


# ------------------------------------------------------------------ the same text

def test_cigna_text_under_an_unrelated_company_name_is_one_job():
    # "UA10 HealthBridge Corporate Services FZ" shares no word with "Cigna Healthcare".
    cigna = _job("Application Developer", "Cigna Healthcare", CIGNA)
    ua10 = _job("Application Developer", "UA10 HealthBridge Corporate Services FZ", UA10)
    assert same_job.similarity(cigna["sketch"], ua10["sketch"]) > 0.85
    assert _same(cigna, ua10)


def test_the_short_rewrite_is_caught_through_its_own_company():
    # Its text is a 60-word summary, unlike the original. The link is the company and title.
    original = _job("Application Developer", "UA10 HealthBridge Corporate Services FZ", UA10)
    rewrite = _job("Full-Stack Application Developer | C# & Angular", "UA10 HealthBridge Corporate Services FZ", UA10_REWRITE)
    assert same_job.similarity(original["sketch"], rewrite["sketch"]) < 0.5
    assert _same(original, rewrite)


def test_same_text_under_another_role_is_another_job():
    # A company's boilerplate fills most of a listing: the same text is not enough alone.
    backend = _job("Backend Engineer", "Acme", CIGNA)
    frontend = _job("Frontend Engineer", "Acme Careers Portal", CIGNA)
    assert same_job.similarity(backend["sketch"], frontend["sketch"]) == 1.0
    assert not _same(backend, frontend)


def test_two_levels_with_almost_the_same_text_are_two_jobs():
    one = _job("Software Engineer I - QuantumBlack", "McKinsey & Company", QB1)
    two = _job("Software Engineer II - QuantumBlack", "McKinsey & Company", QB2)
    assert same_job.similarity(one["sketch"], two["sketch"]) > 0.8
    assert not _same(one, two)


def test_different_jobs_have_different_text():
    assert same_job.similarity(same_job.sketch(CIGNA), same_job.sketch(QB1)) < 0.2


def test_short_or_missing_text_has_no_sketch():
    assert same_job.sketch("") == ""
    assert same_job.sketch("Entry Level · -2 Yrs of Exp") == ""
    assert same_job.similarity("", same_job.sketch(CIGNA)) == 0.0
    assert not _same(_job(".NET Developer", "Acme"), _job(".NET Developer", "Other"))


def test_sketch_is_small_and_stable():
    sketch = same_job.sketch(CIGNA)
    assert sketch == same_job.sketch(CIGNA)
    assert len(sketch) <= 8 * same_job.SKETCH_SIZE
    assert same_job.similarity(sketch, sketch) == 1.0


# ------------------------------------------------------------------ against what was sent

def _sent(title, company, days_ago, description=""):
    when = datetime.datetime(2026, 12, 11, 12, 0, tzinfo=datetime.timezone.utc) - datetime.timedelta(days=days_ago)
    entry = {"title": title, "company": company, "seen_at": when.isoformat()}
    if description:
        entry["sketch"] = same_job.sketch(description)
    return entry


def test_recent_sent_jobs_are_the_ones_compared():
    now = datetime.datetime(2026, 12, 11, 12, 0, tzinfo=datetime.timezone.utc)
    seen_ids = {
        "talent:1": _sent("Application Developer", "Cigna Group", 5),
        "talent:2": _sent(".NET Developer", "Acme", 45),
        "old:3": {"title": "No date", "company": "Acme"},
    }
    known = same_job.recent_jobs(seen_ids, now, days=30)
    assert [job["title"] for job in known] == ["Application Developer"]

    repeat = _job("Full-Stack Application Developer | C# & Angular", "Cigna Health and Life Insurance Company")
    found = same_job.find_same(repeat, known)
    assert found is not None
    assert found[0]["company"] == "Cigna Group" and found[1] == "same company"
    # The same title at Acme was sent 45 days ago: that is a new opening.
    assert same_job.find_same(_job(".NET Developer", "Acme"), known) is None


# ------------------------------------------------------------------ one run

def _matched(title, company, description, score):
    return {"title": title, "company": company, "sketch": same_job.sketch(description), "match_score": score}


def _cigna_listings():
    """The three listings as the private tool scored them on 2026-12-11."""
    return [
        _matched("Application Developer", "Cigna Healthcare", CIGNA, 30),
        _matched("Application Developer", "UA10 HealthBridge Corporate Services FZ", UA10, 30),
        _matched("Full-Stack Application Developer | C# & Angular", "UA10 HealthBridge Corporate Services FZ",
                 UA10_REWRITE, 65),
    ]


@pytest.mark.parametrize("order", list(itertools.permutations(range(3))))
def test_three_listings_of_one_job_send_the_best_one_in_any_order(order):
    # The first and the last share neither company nor text: the middle one links them.
    listings = _cigna_listings()
    assert not _same(listings[0], listings[2])
    send, repeats = same_job.split_repeats([listings[i] for i in order], known=[])
    assert [job["title"] for job in send] == ["Full-Stack Application Developer | C# & Angular"]
    assert sorted(job["company"] for job, _, _ in repeats) == ["Cigna Healthcare", "UA10 HealthBridge Corporate Services FZ"]
    assert all(other is send[0] for _, other, _ in repeats)


@pytest.mark.parametrize("order", list(itertools.permutations(range(2))))
def test_listings_of_a_sent_job_are_not_sent_again(order):
    sent = {"title": "Application Developer", "company": "Cigna Healthcare", "sketch": same_job.sketch(CIGNA)}
    listings = _cigna_listings()[1:]
    send, repeats = same_job.split_repeats([listings[i] for i in order], known=[sent])
    assert send == []
    assert len(repeats) == 2 and all(other is sent for _, other, _ in repeats)
    assert {reason for _, _, reason in repeats} == {"same description", "same job through another listing"}


def test_other_jobs_in_the_run_are_all_sent_in_their_order():
    jobs = [_matched(".NET Developer", "Acme", CIGNA, 50), _matched("Software Engineer I - QuantumBlack", "McKinsey", QB1, 40),
            _matched("Software Engineer II - QuantumBlack", "McKinsey", QB2, 45)]
    send, repeats = same_job.split_repeats(jobs, known=[])
    assert send == jobs and repeats == []


# ------------------------------------------------------------------ the whole run

DUBAI = "Dubai, United Arab Emirates"
CIGNA_HEALTHCARE = {"id": "talent:646216406714032136", "title": "Application Developer", "company": "Cigna Healthcare",
                    "description": CIGNA}
UA10_SAME_TITLE = {"id": "talent:645024266626277384", "title": "Application Developer",
                   "company": "UA10 HealthBridge Corporate Services FZ", "description": UA10}
UA10_RETITLED = {"id": "talent:649991068686947345", "title": "Full-Stack Application Developer | C# & Angular",
                 "company": "UA10 HealthBridge Corporate Services FZ", "description": UA10_REWRITE}
CIGNA_LONG_NAME = {"id": "talent:644899314282073414", "title": "Application Developer",
                   "company": "Cigna Health and Life Insurance Company", "description": CIGNA}


def _url(job):
    return "https://ae.talent.com/view?id=" + job["id"].split(":")[1]


def _run(monkeypatch, tmp_path, listings, seen=None, send_ok=True, text_on_page=False):
    """One run of the example profile in which Talent.com lists `listings` and nothing else does.
    `text_on_page`: the search page gives no description, as on Talent.com; the job page does."""
    pages = {_url(job): job["description"] for job in listings}
    read, emails = [], []
    _run.pages_read = read
    profile_path = tmp_path / "profile.yml"
    profile_path.write_text(EXAMPLE.read_text(encoding="utf-8").replace("daily_report: true", "daily_report: false"),
                            encoding="utf-8")

    def fake_collect(ctx, session, google_skip_reason=None):
        key = plan.talent_searches(ctx.profile)[0].key
        ctx.health.record(talent.NAME, base.STATUS_OK, len(listings))
        ctx.search_log(talent.NAME).page_read(key)
        jobs = []
        for listing in listings:
            job = dict(listing, raw_id=listing["id"].split(":")[1], source=talent.NAME, location=DUBAI,
                       remote_hint=False, url=_url(listing), searches=[key])
            if text_on_page:
                del job["description"]
            jobs.append(job)
        return jobs

    monkeypatch.setattr(run, "collect", fake_collect)
    monkeypatch.setattr(run, "fetch_description", lambda job, session: read.append(job["url"]) or pages[job["url"]])
    monkeypatch.setattr(base, "pause", lambda seconds: None)
    monkeypatch.setattr(mailer, "send", lambda secrets, subject, text, html=None: emails.append(text) or send_ok)
    monkeypatch.setenv("GMAIL_USER", "someone@example.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "not-a-real-password")
    monkeypatch.delenv("JSEARCH_RAPIDAPI_KEY", raising=False)
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary.md"))
    monkeypatch.chdir(tmp_path)
    data = tmp_path / "data"
    if seen is not None:
        data.mkdir(exist_ok=True)
        (data / "seen_jobs.json").write_text(json.dumps(seen), encoding="utf-8")
    assert run.main(["--profile", str(profile_path), "--data-dir", str(data)]) == (0 if send_ok else 1)
    return emails, json.loads((data / "seen_jobs.json").read_text(encoding="utf-8"))


def _sent_entry(job, days_ago, with_text):
    when = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days_ago)
    entry = {"title": job["title"], "company": job["company"], "source": "Talent.com", "url": _url(job),
             "seen_at": when.isoformat()}
    if with_text:
        entry["sketch"] = same_job.sketch(job["description"])
    return entry


def test_a_run_emails_one_of_the_three_listings_and_remembers_the_others(monkeypatch, tmp_path, capsys):
    emails, seen = _run(monkeypatch, tmp_path, [CIGNA_HEALTHCARE, UA10_SAME_TITLE, UA10_RETITLED])
    assert len(emails) == 1
    assert "Full-Stack Application Developer | C# & Angular" in emails[0]
    assert "Cigna Healthcare" not in emails[0]
    kept = "Full-Stack Application Developer | C# & Angular @ UA10 HealthBridge Corporate Services FZ"
    assert "repeat_of" not in seen["ids"][UA10_RETITLED["id"]]
    assert seen["ids"][UA10_SAME_TITLE["id"]]["repeat_of"] == kept
    assert seen["ids"][CIGNA_HEALTHCARE["id"]]["repeat_of"] == kept
    assert seen["ids"][CIGNA_HEALTHCARE["id"]]["sketch"] == same_job.sketch(CIGNA)
    assert "repeats of a sent job: **2**" in (tmp_path / "summary.md").read_text(encoding="utf-8")
    out = capsys.readouterr().out
    assert out.count("[SAME]") == 2
    assert "0 sent and" in out  # nothing had been sent before this run


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
def test_the_job_listed_again_under_another_company_name_is_not_emailed(monkeypatch, tmp_path, order):
    seen = {"ids": {CIGNA_HEALTHCARE["id"]: _sent_entry(CIGNA_HEALTHCARE, days_ago=5, with_text=True)}}
    listings = [UA10_SAME_TITLE, UA10_RETITLED]
    emails, seen = _run(monkeypatch, tmp_path, [listings[i] for i in order], seen)
    assert emails == []
    assert seen["ids"][UA10_SAME_TITLE["id"]]["repeat_of"] == "Application Developer @ Cigna Healthcare"
    # The retitled one shares neither name nor text with the sent job: the other listing links them.
    assert "repeat_of" in seen["ids"][UA10_RETITLED["id"]]
    assert len(seen["signatures"]) == 0


def test_the_repeat_is_found_once_its_page_is_read_and_is_not_read_again(monkeypatch, tmp_path, capsys):
    # Talent.com's search page has no description: nothing links the new name before the page is read.
    seen = {"ids": {CIGNA_HEALTHCARE["id"]: _sent_entry(CIGNA_HEALTHCARE, days_ago=5, with_text=True)}}
    emails, seen = _run(monkeypatch, tmp_path, [UA10_SAME_TITLE], seen, text_on_page=True)
    assert emails == [] and len(_run.pages_read) == 1
    assert seen["ids"][UA10_SAME_TITLE["id"]]["repeat_of"] == "Application Developer @ Cigna Healthcare"
    capsys.readouterr()
    emails, seen = _run(monkeypatch, tmp_path, [UA10_SAME_TITLE, UA10_RETITLED], seen, text_on_page=True)
    assert emails == [] and _run.pages_read == []
    # One job was sent; its two other listings are remembered beside it, not counted as sent.
    assert "1 sent and" in capsys.readouterr().out


def test_the_link_holds_after_the_listing_that_made_it_is_gone(monkeypatch, tmp_path):
    seen = {"ids": {CIGNA_HEALTHCARE["id"]: _sent_entry(CIGNA_HEALTHCARE, days_ago=5, with_text=True)}}
    _, seen = _run(monkeypatch, tmp_path, [UA10_SAME_TITLE], seen)
    emails, seen = _run(monkeypatch, tmp_path, [UA10_RETITLED], seen)
    assert emails == []
    assert seen["ids"][UA10_RETITLED["id"]]["repeat_of"] == "Application Developer @ UA10 HealthBridge Corporate Services FZ"


def test_a_sent_job_without_a_sketch_still_stops_the_longer_company_name(monkeypatch, tmp_path, capsys):
    # A job sent before this check existed has no sketch: "Cigna Group", sent on 2026-12-06.
    cigna_group = dict(CIGNA_HEALTHCARE, id="talent:649001339027914995", company="Cigna Group")
    seen = {"ids": {cigna_group["id"]: _sent_entry(cigna_group, days_ago=5, with_text=False)}}
    retitled = dict(UA10_RETITLED, id="talent:649872643011778235", company="Cigna Health and Life Insurance Company")
    emails, seen = _run(monkeypatch, tmp_path, [CIGNA_LONG_NAME, retitled], seen)
    assert emails == []
    assert seen["ids"][CIGNA_LONG_NAME["id"]]["repeat_of"] == "Application Developer @ Cigna Group"
    assert seen["ids"][retitled["id"]]["repeat_of"] == "Application Developer @ Cigna Group"
    # Known from the title and company alone, before the sieve or any page.
    out = capsys.readouterr().out
    assert out.count('-> same company as "Application Developer" @ Cigna Group') == 2 and "[MATCH" not in out


def test_the_same_listing_a_month_later_is_a_new_opening(monkeypatch, tmp_path):
    seen = {"ids": {CIGNA_HEALTHCARE["id"]: _sent_entry(CIGNA_HEALTHCARE, days_ago=45, with_text=True)}}
    emails, seen = _run(monkeypatch, tmp_path, [UA10_SAME_TITLE], seen)
    assert len(emails) == 1 and "UA10 HealthBridge" in emails[0]
    assert "repeat_of" not in seen["ids"][UA10_SAME_TITLE["id"]]


def test_nothing_is_remembered_when_the_email_fails(monkeypatch, tmp_path):
    emails, seen = _run(monkeypatch, tmp_path, [CIGNA_HEALTHCARE, UA10_SAME_TITLE, UA10_RETITLED], send_ok=False)
    assert len(emails) == 1 and seen["ids"] == {}


def test_a_dry_run_remembers_nothing(monkeypatch, tmp_path):
    monkeypatch.setattr(run, "collect", lambda ctx, session, google_skip_reason=None: (
        ctx.health.record(talent.NAME, base.STATUS_OK, 2) or [
            dict(job, raw_id="1", source=talent.NAME, location=DUBAI, remote_hint=False, url=_url(job))
            for job in (CIGNA_HEALTHCARE, UA10_SAME_TITLE)]))
    monkeypatch.setattr(base, "pause", lambda seconds: None)
    monkeypatch.chdir(tmp_path)
    assert run.main(["--profile", str(EXAMPLE), "--dry-run", "--data-dir", str(tmp_path / "data")]) == 0
    preview = (tmp_path / "data" / "latest_digest.html").read_text(encoding="utf-8")
    assert preview.count("Application Developer</a>") == 1  # one of the two listings is shown
    assert not (tmp_path / "data" / "seen_jobs.json").exists()


# ------------------------------------------------------------------ one job in two languages

def test_the_german_and_the_english_listing_of_one_job_are_one_job():
    # Himalayas, 2026-12-22: both were sent to a front-end developer in Germany. The two texts
    # share no wording, so only the titles and the company can tell.
    german = {"title": "Senior Full-Stack Software Engineer (w/m/div.)", "company": "Bosch Group"}
    english = {"title": "Senior Full-Stack Software Engineer (m/f/div.)", "company": "Bosch Group"}
    assert same_job.same_job(german, english) == "same company"


@pytest.mark.parametrize("mark", ["(m/w/d)", "(w/m/d)", "(f/m/x)", "(m/f/div.)", "[m|w|d]", "(all genders)", "(gn)", "m/w/d", "(h/f)", "(M/W/D)"])
def test_a_gender_mark_is_not_a_word_of_the_title(mark):
    assert same_job.title_words(f"Frontend Developer {mark}") == same_job.title_words("Frontend Developer")


@pytest.mark.parametrize("title, word", [("C/C++ Developer", "c++"), ("Software Engineer I", "i"), ("Software Engineer (II)", "ii"),
                                         ("Engineer (R&D)", "d"), ("Developer (F#)", "f#")])
def test_other_letters_and_brackets_stay(title, word):
    assert word in same_job.title_words(title)
