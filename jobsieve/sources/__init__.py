"""Every job source, run in turn. Each one reports how it went to `ctx.health`."""

import traceback
from pathlib import Path
from typing import Any, Callable, List, Optional

import requests

from jobsieve.sources import company_boards, google_jobs, inbox_alerts, linkedin, remote_boards, talent
from jobsieve.sources.base import STATUS_FAILED, STATUS_SKIPPED, Context, Job


def read(ctx: Context, name: str, scrape: Callable[..., List[Job]], *args: Any) -> List[Job]:
    """One source. A site that changes its answer can break its reader; that must not cost you
    the jobs of every other source, so it is reported like any failed source. The note names
    the place in the code and never the error's text, which could hold an address or a key."""
    try:
        return scrape(ctx, *args)
    except Exception as exc:
        frame = traceback.extract_tb(exc.__traceback__)[-1]
        ctx.health.record(name, STATUS_FAILED, 0,
                          f"{type(exc).__name__} in {Path(frame.filename).name}:{frame.lineno}")
        return []


def collect(ctx: Context, session: requests.Session, google_skip_reason: Optional[str] = None) -> List[Job]:
    """Candidates from every source. Jobs from LinkedIn and Talent.com have no description
    yet: the runner reads it later, only for titles that pass. Google Jobs is read unless
    `google_skip_reason` says why not. LinkedIn and the inbox alerts are read only when the
    profile turns them on."""
    jobs: List[Job] = []
    if ctx.profile.linkedin:
        jobs += read(ctx, linkedin.NAME, linkedin.scrape, session)
    else:
        ctx.health.record(linkedin.NAME, STATUS_SKIPPED, note="off in your profile")
    jobs += read(ctx, talent.NAME, talent.scrape)
    for name, scrape in remote_boards.REMOTE_ONLY:
        if ctx.profile.remote:
            jobs += read(ctx, name, scrape)
        else:
            ctx.health.record(name, STATUS_SKIPPED, note="remote is off in your profile")
    jobs += read(ctx, "Arbeitnow", remote_boards.scrape_arbeitnow)
    for name, scrape in company_boards.BOARDS:
        jobs += read(ctx, name, scrape)
    if ctx.profile.inbox_alerts:
        jobs += read(ctx, inbox_alerts.NAME, inbox_alerts.scrape)
    else:
        ctx.health.record(inbox_alerts.NAME, STATUS_SKIPPED, note="off in your profile")
    if google_skip_reason:
        ctx.health.record(google_jobs.NAME, STATUS_SKIPPED, note=google_skip_reason)
    else:
        jobs += read(ctx, google_jobs.NAME, google_jobs.scrape)
    return jobs
