"""Every job source, run in turn. Each one reports how it went to `ctx.health`."""

from typing import List, Optional

import requests

from jobsieve.sources import company_boards, google_jobs, inbox_alerts, linkedin, remote_boards, talent
from jobsieve.sources.base import STATUS_SKIPPED, Context, Job


def collect(ctx: Context, session: requests.Session, google_skip_reason: Optional[str] = None) -> List[Job]:
    """Candidates from every source. Jobs from LinkedIn and Talent.com have no description
    yet: the runner reads it later, only for titles that pass. Google Jobs is read unless
    `google_skip_reason` says why not. LinkedIn and the inbox alerts are read only when the
    profile turns them on."""
    jobs: List[Job] = []
    if ctx.profile.linkedin:
        jobs += linkedin.scrape(ctx, session)
    else:
        ctx.health.record(linkedin.NAME, STATUS_SKIPPED, note="off in your profile")
    jobs += talent.scrape(ctx)
    for name, scrape in remote_boards.REMOTE_ONLY:
        if ctx.profile.remote:
            jobs += scrape(ctx)
        else:
            ctx.health.record(name, STATUS_SKIPPED, note="remote is off in your profile")
    jobs += remote_boards.scrape_arbeitnow(ctx)
    jobs += company_boards.scrape(ctx)
    if ctx.profile.inbox_alerts:
        jobs += inbox_alerts.scrape(ctx)
    else:
        ctx.health.record(inbox_alerts.NAME, STATUS_SKIPPED, note="off in your profile")
    if google_skip_reason:
        ctx.health.record(google_jobs.NAME, STATUS_SKIPPED, note=google_skip_reason)
    else:
        jobs += google_jobs.scrape(ctx)
    return jobs
