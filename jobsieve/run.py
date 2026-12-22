"""One run: fetch new jobs, keep the ones that fit profile.yml, send them to you.

    python -m jobsieve                 # a normal run (needs the secrets of the channels you chose)
    python -m jobsieve --dry-run       # fetch and filter, write data/latest_digest.html, send nothing
"""

import argparse
import datetime
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import requests

from jobsieve import company_list, notify, same_job, search_order, store
from jobsieve.catalog import load_catalog
from jobsieve.digest import Digest, quiet_report_kind
from jobsieve.profile import Profile, ProfileError, Secrets, load_profile, years_warning
from jobsieve.sieve import REGION_ORDER, Evaluation, Sieve, make_job_signature
from jobsieve.sources import base, collect, google_jobs, linkedin, plan, talent
from jobsieve.sources.base import Context, Job, SearchLog, SourceHealth
from jobsieve.texts import rejection_group

# Job pages read per run, per source. LinkedIn blocks a client that reads too many at once.
# Jobs past the budget wait for the next run instead of being judged without a description.
MAX_DESCRIPTION_FETCHES = {linkedin.NAME: 60, talent.NAME: 40}

# Local hours (start, end) in which a scheduled run sends no "nothing new" email (profile:
# quiet_hours). Jobs that match are still sent at once.
QUIET_HOURS: Tuple[int, int] = (0, 7)

# How far back a run searches. A copy's first run reads a week, so the first message is not an
# empty one; from then on a day is enough, since runs are a few hours apart.
LOOKBACK_HOURS = 24
FIRST_LOOKBACK_HOURS = 7 * 24
# The first week can hold more jobs than one run may read (MAX_DESCRIPTION_FETCHES). The runs
# after it go on reading the week while jobs are left, but no longer than this: a job page that
# never opens would otherwise keep them at it.
MAX_WEEK_RUNS = 3

# Where seen_jobs.json keeps each source's numbers per search (see search_order.py).
SEARCH_STATS_KEYS = {linkedin.NAME: "linkedin_searches", talent.NAME: "talent_searches"}


@dataclass
class Outcome:
    matched: List[Job] = field(default_factory=list)
    stats: Dict[str, int] = field(default_factory=lambda: {"fetched": 0, "new": 0, "rejected": 0, "deferred": 0})
    reasons: Dict[str, int] = field(default_factory=dict)
    # Listings of a job that was already sent, or of a better listing of this run, each with
    # what it repeats and why (same_job.py). Remembered, not sent.
    repeats: List[same_job.Repeat] = field(default_factory=list)


def fetch_description(job: Job, session: requests.Session) -> str:
    if job["source"] == linkedin.NAME:
        return linkedin.fetch_description(session, job["raw_id"])
    return talent.fetch_description(session, job["url"])


def new_candidates(candidates: List[Job], seen: store.Seen, recheck: bool) -> List[Job]:
    """Drop jobs already sent or rejected, and repeats inside this run (same company and title)."""
    fresh: List[Job] = []
    batch: Set[str] = set()
    for job in candidates:
        signature = make_job_signature(job["company"], job["title"])
        job["signature"] = signature
        if job["id"] in seen["ids"] or signature in seen["signatures"] or signature in batch:
            continue
        if job["id"] in seen["rejected"] and not recheck:
            continue
        batch.add(signature)
        fresh.append(job)
    return fresh


def judge(candidates: List[Job], sieve: Sieve, seen: store.Seen, session: requests.Session,
          now_iso: str, recheck: bool = False, known: Optional[List[Job]] = None) -> Outcome:
    """`known` holds the jobs sent lately (same_job.recent_jobs): a listing that repeats one of
    them under another title or company name is set aside instead of being sent again."""
    outcome = Outcome()
    fresh = new_candidates(candidates, seen, recheck)
    outcome.stats.update(fetched=len(candidates), new=len(fresh))
    fetches: Dict[str, int] = {}
    known = list(known or [])

    for job in fresh:
        description = job.get("description", "")
        job["sketch"] = same_job.sketch(description)
        repeat = same_job.find_same(job, known)
        if repeat:
            # Known again through this listing too, for the rest of the run and later ones.
            outcome.repeats.append((job, repeat[0], repeat[1]))
            known.append(job)
            print(f"  [SAME] {job['title']} @ {job['company']} -> {same_job.describe(repeat)}")
            continue
        missing = fetched = False

        # The title and company are free to check, so check them before spending a request.
        ok, reason = sieve.is_title_acceptable(job["title"])
        if ok:
            ok, reason = sieve.is_company_acceptable(job["company"])
        source = job["source"]
        if ok and "description" not in job and source in MAX_DESCRIPTION_FETCHES:
            if fetches.get(source, 0) >= MAX_DESCRIPTION_FETCHES[source]:
                outcome.stats["deferred"] += 1
                continue
            description = fetch_description(job, session)
            fetches[source] = fetches.get(source, 0) + 1
            fetched, missing = bool(description), not description
            base.pause(0.6)

        if ok:
            result = sieve.evaluate(job["title"], job["company"], job["location"], description,
                                    remote_hint=job.get("remote_hint", False), description_missing=missing)
        else:
            result = Evaluation(False, reason)

        if not result.accepted:
            if not result.definitive:
                outcome.stats["deferred"] += 1
            else:
                outcome.stats["rejected"] += 1
                group = rejection_group(result.reason)
                outcome.reasons[group] = outcome.reasons.get(group, 0) + 1
                # Worth remembering only when judging it cost a request; the rest is free to redo.
                if fetched:
                    store.remember_rejected(seen, job, result.reason, now_iso)
            if sieve.profile.company_list and company_list.is_lead(sieve, job, description, result.reason):
                company_list.remember(seen["companies"], sieve.profile, job, now_iso)
            print(f"  [SKIP] {job['title']} @ {job['company']} ({job['location']}) -> {result.reason}")
            continue

        job.update(description=description, sketch=same_job.sketch(description),
                   match_score=result.score, matched_skills=result.skills,
                   region=result.region, min_years=result.min_years, junior=result.junior,
                   stack_not_named=result.stack_not_named)
        outcome.matched.append(job)
        print(f"  [MATCH {result.score}] {job['title']} @ {job['company']} ({job['location']}, {source})")

    # One job listed twice in this run, or known only now that its page was read: the best
    # listing is sent, the others are set aside.
    outcome.matched, late = same_job.split_repeats(outcome.matched, known)
    for job, other, reason in late:
        print(f"  [SAME] {job['title']} @ {job['company']} -> {same_job.describe((other, reason))}")
    outcome.repeats += late
    outcome.matched.sort(key=lambda j: (REGION_ORDER.index(j["region"]), -j["match_score"]))
    return outcome


def local_now(timezone: str) -> datetime.datetime:
    try:
        from zoneinfo import ZoneInfo
        return datetime.datetime.now(ZoneInfo(timezone))
    except Exception:  # no time zone database on this machine
        return datetime.datetime.now(datetime.timezone.utc)


def quiet_hours_now(now_local: datetime.datetime, event: str, enabled: bool) -> bool:
    """A scheduled run that started in QUIET_HOURS, your time, sends no "nothing new" email.
    GitHub starts scheduled runs hours late, so an evening run often lands after midnight."""
    if not enabled or event != "schedule":
        return False
    start, end = QUIET_HOURS
    return start <= now_local.hour < end


def week_runs(meta: Dict[str, Any]) -> int:
    """How many runs of this copy have read a whole week. MAX_WEEK_RUNS: done with it, also for
    a copy that was running before the count was kept (every finished run saves search numbers)."""
    ran_before = any(key in meta for key in SEARCH_STATS_KEYS.values())
    return meta.get("week_runs", MAX_WEEK_RUNS if ran_before else 0)


def lookback_hours(meta: Dict[str, Any]) -> int:
    return FIRST_LOOKBACK_HOURS if week_runs(meta) < MAX_WEEK_RUNS else LOOKBACK_HOURS


def count_week_run(meta: Dict[str, Any], jobs_left: bool) -> None:
    """After a finished run that read a week: the next one reads it again only for jobs left."""
    meta["week_runs"] = week_runs(meta) + 1 if jobs_left else MAX_WEEK_RUNS


def learn_from_run(meta: Dict[str, Any], profile: Profile, candidates: List[Job], matched: List[Job],
                   logs: Dict[str, SearchLog]) -> None:
    """Fade each search's numbers and add this run's: pages read, jobs listed, matches sent.
    A match is credited only to the searches of the source that found it."""
    planned = {linkedin.NAME: plan.linkedin_searches(profile) if profile.linkedin else [],
               talent.NAME: plan.talent_searches(profile)}
    for name, meta_key in SEARCH_STATS_KEYS.items():
        log = logs.get(name, SearchLog())
        meta[meta_key] = search_order.update_stats(
            meta.get(meta_key, {}), planned[name], log.requests,
            search_order.match_credit(job for job in matched if job["source"] == name),
            search_order.jobs_per_search(job for job in candidates if job["source"] == name))


def write_yield_summary(meta: Dict[str, Any]) -> None:
    """What each search has brought, faded like the numbers behind the search order."""
    path = os.getenv("GITHUB_STEP_SUMMARY")
    if not path:
        return
    lines = ["", f"Faded totals: each run counts {1 - search_order.DECAY:.0%} less than the one after it.", ""]
    if meta.get("linkedin_searches"):
        lines += [search_order.block_summary(meta.get("linkedin_blocks", [])), ""]
        lines += search_order.yield_table("LinkedIn searches (run best first)", meta["linkedin_searches"]) + [""]
    lines += search_order.yield_table("Talent.com searches", meta.get("talent_searches", {}))
    with open(path, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def write_step_summary(outcome: Outcome, health: SourceHealth) -> None:
    """Shown on the run's page in GitHub Actions."""
    path = os.getenv("GITHUB_STEP_SUMMARY")
    if not path:
        return
    s = outcome.stats
    lines = [
        "## jobsieve", "",
        f"- Fetched: **{s['fetched']}** · new: **{s['new']}** · matched: **{len(outcome.matched)}** · "
        f"rejected: **{s['rejected']}** · left for next run: **{s['deferred']}** · "
        f"repeats of a sent job: **{len(outcome.repeats)}**",
        f"- Sources: {health.as_text()}", "",
    ]
    if outcome.matched:
        lines += ["| Score | Job | Company | Location |", "|---|---|---|---|"]
        lines += [f"| {j['match_score']} | [{j['title']}]({j['url']}) | {j['company']} | {j['location']} |"
                  for j in outcome.matched]
    with open(path, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def write_delivery_summary(sent: Dict[str, bool]) -> None:
    path = os.getenv("GITHUB_STEP_SUMMARY")
    if not path:
        return
    with open(path, "a", encoding="utf-8") as f:
        f.write(f"\n- Sent by: {notify.summary(sent)}\n")


def on_run_page(level: str, message: str) -> None:
    """Print a message, on GitHub also at the top of the run's page: few people open the log."""
    if os.getenv("GITHUB_ACTIONS") == "true":
        print(f"::{level}::{message}")
    else:
        print(f"[{'WARN' if level == 'warning' else 'ERROR'}] {message}")


def can_send(profile: Profile, secrets: Secrets) -> bool:
    """False when no chosen channel takes your secrets: the run stops there."""
    refused = notify.refused(profile, secrets)
    stops = len(refused) == len(profile.notify)
    for channel, reason in refused.items():
        on_run_page("error" if stops else "warning", f"{notify.NAMES[channel]}: {reason}")
    if stops:
        print("[ERROR] Nothing could be sent, so no job was fetched. Correct the secret and run it again.")
    return not stops


def parse_args(argv: Optional[List[str]]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="jobsieve", description="Fetch new jobs, keep the ones that fit you, send them to you.")
    parser.add_argument("--profile", type=Path, default=Path("profile.yml"), help="Your profile (default: profile.yml)")
    parser.add_argument("--data-dir", type=Path, default=Path("data"), help="Where seen_jobs.json lives (default: data)")
    parser.add_argument("--lookback-hours", type=int, default=None,
                        help=f"How far back to search (default: {LOOKBACK_HOURS}, and {FIRST_LOOKBACK_HOURS} on the first run)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Fetch and filter, write data/latest_digest.html, send nothing and change nothing")
    parser.add_argument("--skip-google-jobs", action="store_true", help="Do not read Google Jobs this run")
    parser.add_argument("--check", action="store_true", help="Only check that profile.yml is valid")
    parser.add_argument("--recheck", action="store_true", help="Judge again jobs turned down on earlier runs")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    catalog = load_catalog()
    try:
        profile = load_profile(args.profile, catalog)
    except ProfileError as exc:
        print(f"[ERROR] {exc}")
        return 2
    if args.check:
        print(f"{args.profile.name} is valid: {profile.stack.label} in {profile.home.name}")
        return 0

    secrets = Secrets.from_environment()
    missing = notify.missing_secrets(profile, secrets)
    if not args.dry_run and missing:
        names = " and ".join([", ".join(missing[:-1]), missing[-1]] if len(missing) > 1 else missing)
        on_run_page("error", f"{names} must be set (repository secrets, or .env on your machine): profile.yml "
                             f"sends your jobs by {', '.join(profile.notify)}. Use --dry-run to try it without sending.")
        return 1

    if not args.dry_run and not can_send(profile, secrets):
        return 1

    now_local = local_now(profile.home.timezone)
    today, day = now_local.date().isoformat(), now_local.strftime("%d/%m")
    run_time = now_local.strftime("%Y-%m-%d %H:%M ") + profile.home.timezone
    print(f"=== jobsieve: {profile.stack.label} jobs for {profile.home.name} ({run_time}) ===")
    warning = years_warning(profile)
    if warning:
        print(f"[WARN] {warning}")

    seen_path = args.data_dir / "seen_jobs.json"
    seen = store.load(seen_path)
    print(f"[INFO] {store.sent_count(seen)} sent and {len(seen['rejected'])} rejected jobs remembered")

    sieve = Sieve(profile, catalog)
    meta = seen["meta"]
    hours = args.lookback_hours if args.lookback_hours is not None else lookback_hours(meta)
    reads_first_week = args.lookback_hours is None and hours == FIRST_LOOKBACK_HOURS
    print(f"[INFO] Looking back {hours} hours" + (" (first run)" if reads_first_week else ""))
    ctx = Context(sieve=sieve, catalog=catalog, health=SourceHealth(), lookback_hours=hours,
                  secrets=secrets, search_stats={name: meta.get(key, {}) for name, key in SEARCH_STATS_KEYS.items()})
    session = requests.Session()

    google_skip = None
    if args.skip_google_jobs:
        google_skip = "skipped this run"
    elif not google_jobs.due(seen["meta"], today):
        google_skip = "already read today"
    candidates = collect(ctx, session, google_skip)
    if google_skip is None and secrets.jsearch_key:
        # Counted as done even when it failed: a used-up quota fails the same way an hour later.
        seen["meta"]["last_google_jobs_date"] = today
    print(f"[INFO] Sources -> {ctx.health.as_text()}")

    now_utc = datetime.datetime.now(datetime.timezone.utc)
    linkedin_log = ctx.search_logs.get(linkedin.NAME)
    if linkedin_log and linkedin_log.searches:
        search_order.record_blocks(meta, len(linkedin_log.blocked), linkedin_log.searches, linkedin.PAGE_DELAY, now_utc)
        print(f"[INFO] {search_order.block_summary(meta['linkedin_blocks'])}")
    outcome = judge(candidates, sieve, seen, session, now_utc.isoformat(), args.recheck,
                    known=same_job.recent_jobs(seen["ids"], now_utc))
    write_step_summary(outcome, ctx.health)

    if ctx.health.all_failed:
        print("[ERROR] Every source failed. Nothing was checked this run.")
        return 1

    digest = Digest(profile)
    companies = company_list.due(seen["companies"], meta, sieve, now_local.date())
    if profile.company_list:
        print(f"[INFO] {len(company_list.waiting(seen['companies'], sieve))} companies in {profile.home.name} that hire for "
              f"{profile.stack.label} are waiting to be listed; this message lists {len(companies)}.")
    if args.dry_run:
        preview = args.data_dir / "latest_digest.html"
        preview.parent.mkdir(parents=True, exist_ok=True)
        preview.write_text(digest.html(outcome.matched, run_time, ctx.health, companies), encoding="utf-8")
        print(f"[DRY-RUN] {len(outcome.matched)} jobs would be sent. Preview: {preview}")
        return 0

    unsent = False
    if outcome.matched:
        subject = digest.subject(outcome.matched, day)
        sent = notify.send_digest(profile, secrets, digest, outcome.matched, ctx.health, run_time, subject, companies)
        write_delivery_summary(sent)
        if not any(sent.values()):
            print("[WARN] Nothing was sent, so these jobs will be tried again next run.")
            store.save(seen, seen_path, now_utc)
            return 1
        if notify.failed(sent):
            # Sent again, they would arrive twice where they did arrive.
            print(f"[WARN] Not sent on {', '.join(notify.failed(sent))}. The jobs reached you another way, "
                  f"so they will not be sent again.")
        for job in outcome.matched:
            store.remember_sent(seen, job, now_utc.isoformat())
        company_list.mark_shown(companies, meta, now_local.date())
        seen["meta"]["last_email_date"] = today
    else:
        print("[INFO] No new matching jobs this run.")
        # Jobs are sent whatever the hour: holding them for a morning run that GitHub may
        # drop made them hours late. Only the "nothing new" email waits for the day.
        quiet = quiet_hours_now(now_local, os.getenv("GITHUB_EVENT_NAME", ""), profile.quiet_hours)
        if quiet:
            print(f"[INFO] Quiet hours ({now_local:%H:%M} in {profile.home.name}): "
                  f"the \"nothing new\" email waits for a daytime run.")
        kind = None if quiet else quiet_report_kind(seen["meta"], today, bool(ctx.health.failures), now_utc,
                                                    profile.daily_report)
        if kind:
            subject, body = digest.quiet_report(kind, ctx.health, outcome.stats, outcome.reasons, run_time, day)
            if any(notify.send_report(profile, secrets, digest, subject, body, companies).values()):
                company_list.mark_shown(companies, meta, now_local.date())
                seen["meta"]["last_email_date"] = today
                if kind == "alert":
                    seen["meta"]["last_alert_at"] = now_utc.isoformat()
            else:
                unsent = True
                on_run_page("error", "No new job this run, and the message that says so could not be sent. "
                                     "The log says why.")

    # From here on the run sent what it had to. A repeat is remembered only now: after a failed
    # send, the job it repeats may be a listing of this run that never went out.
    for job, other, _reason in outcome.repeats:
        store.remember_repeat(seen, job, other, now_utc.isoformat())

    # Before learn_from_run, whose numbers mark a copy that has run.
    if reads_first_week:
        count_week_run(meta, jobs_left=outcome.stats["deferred"] > 0)
    # Learn only from runs whose matches were sent (a failed send tries them again).
    learn_from_run(meta, profile, candidates, outcome.matched, ctx.search_logs)
    write_yield_summary(meta)
    store.save(seen, seen_path, now_utc)
    return 1 if unsent else 0
