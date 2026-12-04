"""Every job source, run in turn. Each one reports how it went to `ctx.health`."""

from typing import List

import requests

from jobsieve.sources import company_boards, google_jobs, linkedin, remote_boards, talent
from jobsieve.sources.base import STATUS_SKIPPED, Context, Job


def collect(ctx: Context, session: requests.Session, read_google_jobs: bool) -> List[Job]:
    """Candidates from every source. Most have no description yet when they come from
    LinkedIn or Talent.com: the runner reads it later, only for titles that pass."""
    jobs: List[Job] = []
    jobs += linkedin.scrape(ctx, session)
    jobs += talent.scrape(ctx)
    for name, scrape in remote_boards.REMOTE_ONLY:
        if ctx.profile.remote:
            jobs += scrape(ctx)
        else:
            ctx.health.record(name, STATUS_SKIPPED, note="remote is off in your profile")
    jobs += remote_boards.scrape_arbeitnow(ctx)
    jobs += company_boards.scrape(ctx)
    if read_google_jobs:
        jobs += google_jobs.scrape(ctx)
    else:
        ctx.health.record(google_jobs.NAME, STATUS_SKIPPED, note="already read today")
    return jobs
