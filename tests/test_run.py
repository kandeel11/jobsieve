"""The runner: what is new, what is judged, what is remembered, and a whole dry run offline."""

import datetime
import json

from jobsieve import run, store
from jobsieve.sources import base
from tests.helpers import make_sieve

NOW = datetime.datetime(2026, 12, 4, 9, 0, tzinfo=datetime.timezone.utc)
SIEVE = make_sieve()

DOTNET_DESC = ("We are hiring a junior backend developer to build REST APIs with C#, ASP.NET Core and "
               "Entity Framework Core on SQL Server. 1 year of experience. Angular is a plus.")


def _job(job_id, title, company="Acme", location="Cairo, Egypt", source="Remotive", description=DOTNET_DESC):
    job = {"id": job_id, "raw_id": job_id.split(":")[-1], "source": source, "title": title, "company": company,
           "location": location, "url": f"https://example.com/{job_id}", "remote_hint": False}
    if description is not None:
        job["description"] = description
    return job


def _empty_seen():
    return store.load(__import__("pathlib").Path("does-not-exist.json"))


def test_already_sent_rejected_and_repeated_jobs_are_not_new():
    seen = _empty_seen()
    seen["ids"]["remotive:1"] = {"seen_at": NOW.isoformat()}
    seen["rejected"]["remotive:2"] = {"seen_at": NOW.isoformat()}
    jobs = [_job("remotive:1", "A"), _job("remotive:2", "B"), _job("remotive:3", "C"),
            _job("linkedin:4", "C", source="LinkedIn")]  # same company and title as remotive:3
    assert [j["id"] for j in run.new_candidates(jobs, seen, recheck=False)] == ["remotive:3"]
    assert [j["id"] for j in run.new_candidates(jobs, seen, recheck=True)] == ["remotive:2", "remotive:3"]


def test_judge_keeps_matches_and_sorts_them_by_group_then_score(monkeypatch):
    monkeypatch.setattr(base, "pause", lambda seconds: None)
    jobs = [
        _job("remotive:1", ".NET Developer", location="Dubai, United Arab Emirates"),
        _job("remotive:2", "Junior .NET Developer"),
        _job("remotive:3", "Senior .NET Developer"),
    ]
    outcome = run.judge(jobs, SIEVE, _empty_seen(), session=None, now_iso=NOW.isoformat())
    assert [j["id"] for j in outcome.matched] == ["remotive:2", "remotive:1"]
    assert outcome.stats == {"fetched": 3, "new": 3, "rejected": 1, "deferred": 0}
    assert outcome.reasons == {"seniority": 1}
    assert "Angular" in outcome.matched[0]["matched_skills"]


def test_descriptions_are_read_only_for_titles_that_pass_and_within_the_budget(monkeypatch):
    monkeypatch.setattr(base, "pause", lambda seconds: None)
    monkeypatch.setattr(run, "MAX_DESCRIPTION_FETCHES", {"LinkedIn": 1, "Talent.com": 1})
    read = []
    monkeypatch.setattr(run, "fetch_description", lambda job, session: read.append(job["id"]) or DOTNET_DESC)
    jobs = [
        _job("linkedin:1", "Senior .NET Developer", source="LinkedIn", description=None),
        _job("linkedin:2", "Junior .NET Developer", source="LinkedIn", description=None),
        _job("linkedin:3", "Associate .NET Developer", source="LinkedIn", description=None),
    ]
    outcome = run.judge(jobs, SIEVE, _empty_seen(), session=None, now_iso=NOW.isoformat())
    assert read == ["linkedin:2"]  # the senior title cost nothing, the third waits for the next run
    assert [j["id"] for j in outcome.matched] == ["linkedin:2"]
    assert outcome.stats["deferred"] == 1


def test_a_job_whose_description_could_not_be_read_is_not_remembered_as_rejected(monkeypatch):
    monkeypatch.setattr(base, "pause", lambda seconds: None)
    monkeypatch.setattr(run, "fetch_description", lambda job, session: "")
    seen = _empty_seen()
    jobs = [_job("linkedin:1", ".NET Developer", location="Berlin, Germany", source="LinkedIn", description=None)]
    outcome = run.judge(jobs, SIEVE, seen, session=None, now_iso=NOW.isoformat())
    assert outcome.matched == [] and outcome.stats["deferred"] == 1
    assert seen["rejected"] == {}


def test_a_rejection_that_cost_a_request_is_remembered(monkeypatch):
    monkeypatch.setattr(base, "pause", lambda seconds: None)
    monkeypatch.setattr(run, "fetch_description", lambda job, session: "Java, Spring Boot and Hibernate. 6+ years of experience.")
    seen = _empty_seen()
    jobs = [_job("linkedin:1", "Software Engineer", source="LinkedIn", description=None)]
    run.judge(jobs, SIEVE, seen, session=None, now_iso=NOW.isoformat())
    assert "linkedin:1" in seen["rejected"]


def test_store_forgets_old_entries(tmp_path):
    seen = _empty_seen()
    seen["ids"]["old"] = {"seen_at": (NOW - datetime.timedelta(days=100)).isoformat()}
    seen["ids"]["new"] = {"seen_at": NOW.isoformat()}
    seen["rejected"]["old"] = {"seen_at": (NOW - datetime.timedelta(days=20)).isoformat()}
    path = tmp_path / "data" / "seen_jobs.json"
    store.save(seen, path, NOW)
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert list(saved["ids"]) == ["new"] and saved["rejected"] == {}
    assert path.read_bytes().endswith(b"}\n") and b"\r\n" not in path.read_bytes()


def test_broken_store_file_starts_fresh(tmp_path):
    path = tmp_path / "seen_jobs.json"
    path.write_text("{not json", encoding="utf-8")
    assert store.load(path)["ids"] == {}


def test_bad_profile_stops_the_run_with_a_clear_message(tmp_path, capsys):
    profile = tmp_path / "profile.yml"
    profile.write_text("stack: cobol\nhome_country: EG\n", encoding="utf-8")
    assert run.main(["--profile", str(profile), "--dry-run", "--data-dir", str(tmp_path)]) == 2
    assert "stack:" in capsys.readouterr().out


def test_dry_run_offline_writes_the_preview_and_changes_nothing(tmp_path, monkeypatch):
    from pathlib import Path
    example = Path(__file__).resolve().parent.parent / "profile.example.yml"

    def fake_collect(ctx, session, google_skip_reason=None):
        ctx.health.record("Remotive", base.STATUS_OK, 1)
        return [_job("remotive:1", "Junior .NET Developer")]

    monkeypatch.setattr(run, "collect", fake_collect)
    monkeypatch.setattr(base, "pause", lambda seconds: None)
    for name in ("GMAIL_USER", "GMAIL_APP_PASSWORD", "JSEARCH_RAPIDAPI_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
    assert run.main(["--profile", str(example), "--dry-run", "--data-dir", str(tmp_path / "data")]) == 0
    preview = (tmp_path / "data" / "latest_digest.html").read_text(encoding="utf-8")
    assert "Junior .NET Developer" in preview
    assert not (tmp_path / "data" / "seen_jobs.json").exists()


def test_a_real_run_needs_the_gmail_secrets(tmp_path, monkeypatch, capsys):
    from pathlib import Path
    example = Path(__file__).resolve().parent.parent / "profile.example.yml"
    for name in ("GMAIL_USER", "GMAIL_APP_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
    assert run.main(["--profile", str(example), "--data-dir", str(tmp_path)]) == 1
    assert "GMAIL_USER and GMAIL_APP_PASSWORD" in capsys.readouterr().out


# ------------------------------------------------------------------ how far back a run looks

def _run_offline(tmp_path, monkeypatch, jobs=(), sent=True, args=()):
    """One real run with no network. Returns its exit code and the hours it looked back."""
    from pathlib import Path
    example = Path(__file__).resolve().parent.parent / "profile.example.yml"
    hours = []

    def fake_collect(ctx, session, google_skip_reason=None):
        hours.append(ctx.lookback_hours)
        ctx.health.record("Remotive", base.STATUS_OK, len(jobs))
        return [dict(job) for job in jobs]

    monkeypatch.setattr(run, "collect", fake_collect)
    monkeypatch.setattr(base, "pause", lambda seconds: None)
    monkeypatch.setattr(run.notify, "send_digest", lambda *a, **k: {"email": sent})
    monkeypatch.setattr(run.notify, "send_report", lambda *a, **k: {"email": sent})
    monkeypatch.setenv("GMAIL_USER", "me@example.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "x" * 16)
    monkeypatch.delenv("JSEARCH_RAPIDAPI_KEY", raising=False)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.chdir(tmp_path)
    code = run.main(["--profile", str(example), "--data-dir", str(tmp_path / "data"), *args])
    return code, hours[0]


def test_the_first_run_looks_back_a_week_and_later_ones_a_day(tmp_path, monkeypatch):
    assert _run_offline(tmp_path, monkeypatch) == (0, 168)
    assert _run_offline(tmp_path, monkeypatch) == (0, 24)


def test_a_first_run_that_could_not_send_is_still_the_first(tmp_path, monkeypatch):
    # A mistyped App Password: the week's jobs must still arrive once it is corrected.
    jobs = [_job("remotive:1", "Junior .NET Developer")]
    assert _run_offline(tmp_path, monkeypatch, jobs, sent=False) == (1, 168)
    assert _run_offline(tmp_path, monkeypatch, jobs) == (0, 168)
    assert _run_offline(tmp_path, monkeypatch, jobs) == (0, 24)


def test_the_week_is_read_again_while_jobs_are_left_but_not_for_ever(tmp_path, monkeypatch):
    # Over the budget of one run. The oldest are days old: a day's look-back would lose them.
    monkeypatch.setattr(run, "MAX_DESCRIPTION_FETCHES", {"Talent.com": 1})
    monkeypatch.setattr(run, "fetch_description", lambda job, session: DOTNET_DESC)
    jobs = [_job(f"talent:{n}", f".NET Developer {team}", company=team, source="Talent.com", description=None)
            for n, team in enumerate(("Alpha", "Bravo"))]
    assert _run_offline(tmp_path, monkeypatch, jobs) == (0, 168)
    assert _run_offline(tmp_path, monkeypatch, jobs) == (0, 168)
    assert _run_offline(tmp_path, monkeypatch, jobs) == (0, 24)
    sent = json.loads((tmp_path / "data" / "seen_jobs.json").read_text(encoding="utf-8"))["ids"]
    assert sorted(sent) == ["talent:0", "talent:1"]


def test_a_page_that_never_opens_does_not_keep_the_week_open(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "fetch_description", lambda job, session: "")
    jobs = [_job("talent:1", "Software Engineer", source="Talent.com", description=None)]
    hours = [_run_offline(tmp_path, monkeypatch, jobs)[1] for _ in range(run.MAX_WEEK_RUNS + 1)]
    assert hours == [168] * run.MAX_WEEK_RUNS + [24]


def test_a_copy_that_was_running_before_does_not_read_the_week():
    # seen_jobs.json of a copy made from v1.0.0 has search numbers and no count of week runs.
    assert run.lookback_hours({"linkedin_searches": {}, "talent_searches": {}}) == 24
    assert run.lookback_hours({}) == 168


def test_your_own_look_back_wins(tmp_path, monkeypatch):
    assert _run_offline(tmp_path, monkeypatch, args=("--lookback-hours", "72")) == (0, 72)
    assert _run_offline(tmp_path, monkeypatch) == (0, 24)


def test_the_workflow_leaves_the_look_back_to_the_program():
    from pathlib import Path
    action = Path(__file__).resolve().parent.parent / ".github" / "actions" / "hunt" / "action.yml"
    assert "python -m jobsieve" in action.read_text(encoding="utf-8")
    assert "--lookback-hours" not in action.read_text(encoding="utf-8")
