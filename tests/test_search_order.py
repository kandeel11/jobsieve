"""The search order and yield numbers (search_order.py), the scrapers' bookkeeping for them,
the LinkedIn block history and the quiet hours, down to two whole runs."""

import datetime
import json
from pathlib import Path
from zoneinfo import ZoneInfo

from jobsieve import mailer, run, search_order
from jobsieve.profile import load_profile
from jobsieve.sources import base, linkedin, plan, talent
from jobsieve.sources.base import STATUS_OK, STATUS_PARTIAL
from jobsieve.sources.plan import CountrySearch, LinkedInSearch
from tests.helpers import CATALOG, make_context, make_profile

EGYPT = LinkedInSearch(".NET Developer", "Egypt", pages=2)
CSHARP = LinkedInSearch("C# Developer", "Egypt")
EMEA = LinkedInSearch(".NET Developer", "Europe, Middle East and Africa", remote_only=True)
UAE = LinkedInSearch(".NET Developer", "United Arab Emirates")

EXAMPLE = Path(__file__).resolve().parent.parent / "profile.example.yml"


def test_search_key_names_the_remote_variant_and_the_country():
    assert EGYPT.key == ".NET Developer / Egypt"
    assert EMEA.key == ".NET Developer / Europe, Middle East and Africa (remote)"
    assert CountrySearch(".net developer", CATALOG.countries["QA"]).key == ".net developer / Qatar"


def test_with_no_evidence_the_plan_order_is_kept():
    assert search_order.order_searches([EGYPT, CSHARP, EMEA, UAE], {}) == [EGYPT, CSHARP, EMEA, UAE]


def test_a_search_that_pays_off_moves_ahead_of_one_that_does_not():
    stats = {EGYPT.key: {"matches": 0.0, "requests": 40.0}, CSHARP.key: {"matches": 6.0, "requests": 20.0}}
    assert search_order.order_searches([EGYPT, CSHARP], stats) == [CSHARP, EGYPT]


def test_an_untried_search_is_explored_before_a_proven_average_one():
    # About the LinkedIn average (0.1 per request) with plenty of evidence, against no evidence.
    stats = {EGYPT.key: {"matches": 3.0, "requests": 30.0}}
    assert search_order.order_searches([EGYPT, CSHARP], stats) == [CSHARP, EGYPT]


def test_a_clearly_better_search_stays_ahead_of_an_untried_one():
    stats = {EGYPT.key: {"matches": 12.0, "requests": 30.0}}
    assert search_order.order_searches([CSHARP, EGYPT], stats) == [EGYPT, CSHARP]


def test_a_match_found_by_two_searches_is_split_between_them():
    jobs = [{"searches": [EGYPT.key, CSHARP.key]}, {"searches": [EGYPT.key]}, {"source": "Remotive"}]
    assert search_order.match_credit(jobs) == {EGYPT.key: 1.5, CSHARP.key: 0.5}


def test_jobs_per_search_counts_a_shared_job_for_each_search():
    jobs = [{"searches": ["a", "b"]}, {"searches": ["a"]}, {}]
    assert search_order.jobs_per_search(jobs) == {"a": 2, "b": 1}


def test_evidence_fades_new_evidence_is_added_and_searches_out_of_the_plan_are_dropped():
    stats = {EGYPT.key: {"matches": 2.0, "requests": 10.0}, "Removed search / Mars": {"matches": 1.0}}
    updated = search_order.update_stats(stats, [EGYPT, CSHARP], {EGYPT.key: 2, CSHARP.key: 1},
                                        {EGYPT.key: 1.0}, {EGYPT.key: 12})
    assert updated == {
        EGYPT.key: {"matches": 2.9, "requests": 11.5, "jobs": 12},
        CSHARP.key: {"matches": 0.0, "requests": 1, "jobs": 0.0},
    }


def test_a_search_pushed_down_is_tried_again_once_its_evidence_fades():
    stats = {EGYPT.key: {"matches": 0.0, "requests": 30.0}, CSHARP.key: {"matches": 3.0, "requests": 30.0}}
    assert search_order.order_searches([EGYPT, CSHARP], stats)[0] == CSHARP
    # The bottom search is blocked every run (no requests counted); the top one keeps paying
    # off at its usual rate.
    for _ in range(60):
        stats = search_order.update_stats(stats, [EGYPT, CSHARP], {CSHARP.key: 1}, {CSHARP.key: 0.1})
    assert search_order.order_searches([EGYPT, CSHARP], stats)[0] == EGYPT


def test_yield_table_lists_searches_best_first():
    stats = {".net developer / Qatar": {"matches": 0.0, "requests": 6.0, "jobs": 40.0},
             ".net developer / Egypt": {"matches": 1.5, "requests": 6.0, "jobs": 20.0},
             ".net developer / Oman": {}}
    lines = search_order.yield_table("Talent.com searches", stats)
    assert lines[0] == "### Talent.com searches"
    rows = [line for line in lines if line.startswith("| .net")]
    assert rows[0] == "| .net developer / Egypt | 6.0 | 20.0 | 1.50 | 0.25 |"
    assert rows[-1] == "| .net developer / Qatar | 6.0 | 40.0 | 0.00 | 0.00 |"
    assert "| .net developer / Oman | 0.0 | 0.0 | 0.00 | - |" in rows


# ------------------------------------------------------------------ the scrapers' bookkeeping

def _card(raw_id: str, title: str) -> str:
    return (f'<li><div data-entity-urn="urn:li:jobPosting:{raw_id}">'
            f'<h3 class="base-search-card__title">{title}</h3>'
            f'<h4 class="base-search-card__subtitle">Acme</h4>'
            f'<span class="job-search-card__location">Cairo, Egypt</span></div></li>')


class _Resp:
    def __init__(self, text: str):
        self.text = text


def test_linkedin_runs_searches_best_first_and_records_who_found_what(monkeypatch):
    pages = {
        "C%23+Developer": "".join(_card(i, f"C# Developer {i}") for i in ("1", "2")),
        ".NET+Developer&location=Egypt": "".join(_card(i, f".NET Developer {i}") for i in ("2", "3")),
    }
    calls, sleeps = [], []

    def fake_get(url, **kwargs):
        calls.append(url)
        if "United+Arab+Emirates" in url:
            return None, "HTTP 429"
        return _Resp(next((body for marker, body in pages.items() if marker in url), "")), ""

    monkeypatch.setattr(plan, "linkedin_searches", lambda profile: [EGYPT, UAE, CSHARP])
    monkeypatch.setattr(base, "http_get", fake_get)
    monkeypatch.setattr(base, "pause", sleeps.append)
    ctx = make_context()
    # C# has paid off and runs first; the others have no evidence and keep the plan's order.
    ctx.search_stats = {linkedin.NAME: {CSHARP.key: {"matches": 4.0, "requests": 10.0}}}
    jobs = linkedin.scrape(ctx, session=None)

    assert "C%23+Developer" in calls[0] and "location=Egypt" in calls[1] and "United+Arab+Emirates" in calls[2]
    assert sleeps == [3.0, 3.0, 3.0]  # after every page, blocked or not
    by_id = {job["id"]: job for job in jobs}
    assert by_id["linkedin:1"]["searches"] == [CSHARP.key]
    assert by_id["linkedin:2"]["searches"] == [CSHARP.key, EGYPT.key]
    assert by_id["linkedin:3"]["searches"] == [EGYPT.key]
    log = ctx.search_logs[linkedin.NAME]
    # Fewer than 10 cards ends a search after its first page; the blocked page is not counted.
    assert log.requests == {CSHARP.key: 1, EGYPT.key: 1}
    assert log.blocked == [UAE.key] and log.searches == 3
    assert ctx.health.entries[0]["status"] == STATUS_PARTIAL
    assert "1 of 3 searches failed" in ctx.health.entries[0]["note"]


def test_talent_records_who_found_what(monkeypatch):
    egypt = CountrySearch(".net developer", CATALOG.countries["EG"])
    aspnet = CountrySearch("asp.net", CATALOG.countries["EG"])
    qatar = CountrySearch(".net developer", CATALOG.countries["QA"])
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()

    def card(job_id):
        return base.job(talent.NAME, f"talent:{job_id}", str(job_id), "Dev", "Acme", "Cairo, Egypt",
                        f"https://eg.talent.com/view?id={job_id}", posted_date=now)

    listings = {"k=.net+developer&l=Egypt": [1, 2], "k=asp.net": [2]}

    def fake_get(url, **kwargs):
        if "qa.talent.com" in url:
            return None, "HTTP 403"
        return _Resp(next(key for key in listings if key in url)), ""

    monkeypatch.setattr(plan, "talent_searches", lambda profile: [egypt, aspnet, qatar])
    monkeypatch.setattr(base, "http_get", fake_get)
    monkeypatch.setattr(base, "pause", lambda seconds: None)
    monkeypatch.setattr(talent, "parse_search", lambda text, site, ctx: [card(i) for i in listings[text]])
    ctx = make_context()
    jobs = talent.scrape(ctx)
    assert [job["searches"] for job in jobs] == [[egypt.key], [egypt.key, aspnet.key]]
    log = ctx.search_logs[talent.NAME]
    assert log.requests == {egypt.key: 1, aspnet.key: 1}
    assert log.blocked == [qatar.key]


def test_matches_are_credited_only_to_the_searches_of_their_own_source():
    profile = make_profile(linkedin=True)
    li_key = plan.linkedin_searches(profile)[0].key
    talent_key = plan.talent_searches(profile)[0].key
    candidates = [
        {"id": "linkedin:1", "source": linkedin.NAME, "searches": [li_key]},
        {"id": "linkedin:2", "source": linkedin.NAME, "searches": [li_key]},
        {"id": "talent:1", "source": talent.NAME, "searches": [talent_key]},
        {"id": "remotive:1", "source": "Remotive"},
    ]
    logs = {linkedin.NAME: base.SearchLog(requests={li_key: 2}), talent.NAME: base.SearchLog(requests={talent_key: 1})}
    meta = {}
    run.learn_from_run(meta, profile, candidates, candidates[1:], logs)
    assert meta["linkedin_searches"][li_key] == {"matches": 1.0, "requests": 2, "jobs": 2}
    assert meta["talent_searches"][talent_key] == {"matches": 1.0, "requests": 1, "jobs": 1}
    assert set(meta["linkedin_searches"]) == {s.key for s in plan.linkedin_searches(profile)}
    assert set(meta["talent_searches"]) == {s.key for s in plan.talent_searches(profile)}


# ------------------------------------------------------------------ LinkedIn block history

def test_block_history_keeps_the_delay_and_only_the_last_runs(monkeypatch):
    monkeypatch.setattr(search_order, "BLOCK_HISTORY", 2)
    meta = {"linkedin_blocks": [{"at": "old", "blocked": 6, "searches": 10, "delay": 1.2}]}
    at = datetime.datetime(2026, 12, 5, 13, 37, tzinfo=datetime.timezone.utc)
    search_order.record_blocks(meta, 1, 10, 3.0, at)
    search_order.record_blocks(meta, 2, 10, 3.0, at)
    assert meta["linkedin_blocks"] == [
        {"at": "2026-12-05T13:37+00:00", "blocked": 1, "searches": 10, "delay": 3.0},
        {"at": "2026-12-05T13:37+00:00", "blocked": 2, "searches": 10, "delay": 3.0},
    ]


def test_block_summary_compares_the_delays():
    history = [{"blocked": 6, "searches": 10, "delay": 1.2}, {"blocked": 2, "searches": 10, "delay": 1.2},
               {"blocked": 1, "searches": 10, "delay": 3.0}]
    assert search_order.block_summary(history) == (
        "LinkedIn blocks: 1.2 s between pages: 8 of 20 searches blocked (40%) over 2 runs; "
        "3 s between pages: 1 of 10 searches blocked (10%) over 1 run")
    assert search_order.block_summary([]) == "LinkedIn blocks: no runs recorded yet"


# ------------------------------------------------------------------ quiet hours

CAIRO = ZoneInfo("Africa/Cairo")


def _cairo(hour: int, minute: int = 0) -> datetime.datetime:
    return datetime.datetime(2026, 12, 5, hour, minute, tzinfo=CAIRO)


def test_quiet_hours_hold_scheduled_runs_only():
    assert run.quiet_hours_now(_cairo(1, 17), "schedule", True)
    assert run.quiet_hours_now(_cairo(0, 0), "schedule", True)
    assert run.quiet_hours_now(_cairo(6, 59), "schedule", True)
    assert not run.quiet_hours_now(_cairo(7, 0), "schedule", True)
    assert not run.quiet_hours_now(_cairo(23, 59), "schedule", True)
    assert not run.quiet_hours_now(_cairo(1, 17), "workflow_dispatch", True)
    assert not run.quiet_hours_now(_cairo(1, 17), "", True)  # on your own machine
    assert not run.quiet_hours_now(_cairo(1, 17), "schedule", False)  # quiet_hours: false


def test_quiet_hours_use_local_time_not_utc():
    # 23:30 UTC is 01:30 in Cairo: quiet. 05:30 UTC is 07:30 in Cairo: not quiet.
    late = datetime.datetime(2026, 12, 4, 23, 30, tzinfo=datetime.timezone.utc).astimezone(CAIRO)
    morning = datetime.datetime(2026, 12, 5, 5, 30, tzinfo=datetime.timezone.utc).astimezone(CAIRO)
    assert run.quiet_hours_now(late, "schedule", True)
    assert not run.quiet_hours_now(morning, "schedule", True)


DOTNET_DESC = ("We build web APIs with C#, ASP.NET Core, Entity Framework Core and SQL Server. "
               "1 year of experience.")


def _run_main(monkeypatch, tmp_path, local_time, event="schedule", linkedin=False, match=True):
    """One run of the example profile with a single matching Talent.com job (or none)."""
    sent = []
    profile_path = tmp_path / "profile.yml"
    profile_path.write_text(EXAMPLE.read_text(encoding="utf-8").replace("linkedin: false", f"linkedin: {str(linkedin).lower()}"),
                            encoding="utf-8")

    def fake_collect(ctx, session, google_skip_reason=None):
        key = plan.talent_searches(ctx.profile)[0].key
        ctx.health.record(talent.NAME, STATUS_OK, 1)
        ctx.search_log(talent.NAME).page_read(key)
        if not match:
            return []
        return [{"id": "talent:1", "raw_id": "1", "source": talent.NAME, "title": "Junior .NET Developer",
                 "company": "Acme Software", "location": "Cairo, Egypt", "remote_hint": False,
                 "url": "https://eg.talent.com/view?id=1", "description": DOTNET_DESC, "searches": [key]}]

    monkeypatch.setattr(run, "collect", fake_collect)
    monkeypatch.setattr(run, "local_now", lambda timezone: local_time)
    monkeypatch.setattr(base, "pause", lambda seconds: None)
    monkeypatch.setattr(mailer, "send", lambda secrets, subject, text, html=None: sent.append(subject) or True)
    monkeypatch.setenv("GMAIL_USER", "someone@example.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "not-a-real-password")
    monkeypatch.delenv("JSEARCH_RAPIDAPI_KEY", raising=False)
    monkeypatch.setenv("GITHUB_EVENT_NAME", event)
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary.md"))
    monkeypatch.chdir(tmp_path)
    data = tmp_path / "data"
    assert run.main(["--profile", str(profile_path), "--data-dir", str(data)]) == 0
    return sent, json.loads((data / "seen_jobs.json").read_text(encoding="utf-8"))


def test_a_scheduled_run_after_midnight_still_sends_a_match(monkeypatch, tmp_path):
    # Holding it for the morning made it hours late when GitHub dropped the morning runs.
    sent, seen = _run_main(monkeypatch, tmp_path, _cairo(1, 17))
    assert len(sent) == 1 and "talent:1" in seen["ids"]


def test_a_scheduled_run_after_midnight_with_no_match_sends_no_nothing_new_email(monkeypatch, tmp_path):
    sent, seen = _run_main(monkeypatch, tmp_path, _cairo(1, 17), match=False)
    assert sent == []
    assert "last_email_date" not in seen["meta"]  # the first daytime run still sends it


def test_the_nothing_new_email_goes_out_in_the_day(monkeypatch, tmp_path):
    sent, seen = _run_main(monkeypatch, tmp_path, _cairo(9, 30), match=False)
    assert len(sent) == 1


def test_a_run_started_by_hand_after_midnight_still_sends(monkeypatch, tmp_path):
    sent, seen = _run_main(monkeypatch, tmp_path, _cairo(1, 17), event="workflow_dispatch")
    assert len(sent) == 1 and "talent:1" in seen["ids"]


def test_the_morning_run_sends_the_match_and_credits_its_search(monkeypatch, tmp_path):
    sent, seen = _run_main(monkeypatch, tmp_path, _cairo(9, 30), linkedin=True)
    assert len(sent) == 1
    assert "talent:1" in seen["ids"]
    key = plan.talent_searches(load_profile(EXAMPLE, CATALOG))[0].key
    assert seen["meta"]["talent_searches"][key] == {"matches": 1.0, "requests": 1, "jobs": 1}
    assert all(entry["matches"] == 0 for entry in seen["meta"]["linkedin_searches"].values())
    summary = (tmp_path / "summary.md").read_text(encoding="utf-8")
    assert "Talent.com searches" in summary and "LinkedIn blocks:" in summary


def test_with_linkedin_off_no_linkedin_numbers_are_kept(monkeypatch, tmp_path):
    sent, seen = _run_main(monkeypatch, tmp_path, _cairo(9, 30))
    assert len(sent) == 1
    assert seen["meta"]["linkedin_searches"] == {} and "linkedin_blocks" not in seen["meta"]
    summary = (tmp_path / "summary.md").read_text(encoding="utf-8")
    assert "Talent.com searches" in summary
    assert "LinkedIn searches" not in summary and "LinkedIn blocks" not in summary


def test_a_job_from_a_remote_search_on_linkedin_is_marked_remote(monkeypatch):
    card = _card("7", ".NET Developer").replace("Cairo, Egypt", "Warsaw, Poland")
    monkeypatch.setattr(base, "http_get", lambda url, **kwargs: (_Resp(card), ""))
    monkeypatch.setattr(base, "pause", lambda seconds: None)
    office = plan.LinkedInSearch("C#", "Poland")
    remote = plan.LinkedInSearch(".NET", "Worldwide", remote_only=True)
    for searches, expected in (([office], "Warsaw, Poland"), ([remote], "Warsaw, Poland (remote)"),
                               ([office, remote], "Warsaw, Poland (remote)"), ([remote, office], "Warsaw, Poland (remote)")):
        monkeypatch.setattr(plan, "linkedin_searches", lambda profile, found=searches: found)
        [job] = linkedin.scrape(make_context(), session=None)
        assert job["location"] == expected
