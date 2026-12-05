"""The order the LinkedIn searches run in, learned from what each one has found.

LinkedIn's guest API answers 429 to part of the searches in most runs, so the searches that
run last are the ones most often lost. The best searches should run first.

This is a multi-armed bandit with one arm per search. The reward is a new job that matched
and was emailed; the cost is a page request. Each search's rate of matches per request gets
a Gamma posterior (prior PRIOR_MATCHES over PRIOR_REQUESTS), and searches are sorted by an
upper bound on that rate: the posterior mean plus EXPLORATION standard deviations. A search
with little evidence gets a wide bound, so it is still tried near the top now and then; a
search that keeps paying off stays there.

Evidence fades by DECAY each run, so the order follows the market, and a search that was
pushed down is tried again once its old numbers have faded.

A job found by several searches is split evenly between them: in the game "which matches
would these searches find together", that share is each search's Shapley value.

Talent.com is not blocked, so the order of its searches does not matter; the same numbers
are kept for it to show which searches pay off (see yield_table in the run summary).
"""

import datetime
import math
from typing import Any, Dict, Iterable, List, Optional, Protocol, Sequence, TypeVar

PRIOR_MATCHES = 0.5  # prior mean 0.1 matches per request, about what LinkedIn gives
PRIOR_REQUESTS = 5.0
EXPLORATION = 1.0
DECAY = 0.95  # per run; at three runs a day, evidence halves in about five days

# Runs kept in seen_jobs.json meta "linkedin_blocks" (about three weeks).
BLOCK_HISTORY = 60

Stats = Dict[str, Dict[str, float]]


class Search(Protocol):
    @property
    def key(self) -> str: ...


S = TypeVar("S", bound=Search)


def score(entry: Dict[str, float]) -> float:
    """Upper bound on the matches per request a search will bring."""
    matches = PRIOR_MATCHES + entry.get("matches", 0.0)
    requests = PRIOR_REQUESTS + entry.get("requests", 0.0)
    return (matches + EXPLORATION * math.sqrt(matches)) / requests


def order_searches(searches: Sequence[S], stats: Stats) -> List[S]:
    """Best first. With no evidence every score is equal and the plan's order is kept."""
    return sorted(searches, key=lambda search: -score(stats.get(search.key, {})))


def match_credit(jobs: Iterable[Dict[str, Any]]) -> Dict[str, float]:
    """Each matched job counts once, split evenly between the searches that found it."""
    credit: Dict[str, float] = {}
    for job in jobs:
        found_by = job.get("searches") or []
        for key in found_by:
            credit[key] = credit.get(key, 0.0) + 1.0 / len(found_by)
    return credit


def jobs_per_search(jobs: Iterable[Dict[str, Any]]) -> Dict[str, int]:
    """How many of the jobs each search listed (a job listed by two searches counts for both)."""
    counts: Dict[str, int] = {}
    for job in jobs:
        for key in job.get("searches") or []:
            counts[key] = counts.get(key, 0) + 1
    return counts


def update_stats(stats: Stats, searches: Iterable[Search], requests_made: Dict[str, int],
                 credit: Dict[str, float], listed: Optional[Dict[str, int]] = None) -> Stats:
    """The numbers after one run. Only searches in the current plan are kept.

    A blocked page is not counted as a request: being blocked says where the search ran, not
    how good it is. `listed` (jobs each search returned) is kept for the yield report only.
    """
    listed = listed or {}
    updated: Stats = {}
    for search in searches:
        key = search.key
        old = stats.get(key, {})
        updated[key] = {
            "matches": round(DECAY * old.get("matches", 0.0) + credit.get(key, 0.0), 4),
            "requests": round(DECAY * old.get("requests", 0.0) + requests_made.get(key, 0), 4),
            "jobs": round(DECAY * old.get("jobs", 0.0) + listed.get(key, 0), 4),
        }
    return updated


def yield_table(title: str, stats: Stats) -> List[str]:
    """Markdown table of each search's faded totals, best first, for the run summary."""
    lines = [f"### {title}", "", "| Search | Pages | Jobs listed | Matches sent | Matches per page |",
             "|---|---:|---:|---:|---:|"]
    for key, entry in sorted(stats.items(), key=lambda kv: -score(kv[1])):
        requests = entry.get("requests", 0.0)
        rate = f"{entry.get('matches', 0.0) / requests:.2f}" if requests else "-"
        lines.append(f"| {key} | {requests:.1f} | {entry.get('jobs', 0.0):.1f} | "
                     f"{entry.get('matches', 0.0):.2f} | {rate} |")
    return lines


# ------------------------------------------------------------------ LinkedIn block history

def record_blocks(meta: Dict[str, Any], blocked: int, searches: int, delay: float,
                  now: datetime.datetime) -> None:
    """Keep how many LinkedIn searches were blocked, with the delay between pages, for the
    last BLOCK_HISTORY runs: it shows whether a slower pace gets fewer blocks."""
    history = list(meta.get("linkedin_blocks", []))
    history.append({"at": now.isoformat(timespec="minutes"), "blocked": blocked, "searches": searches,
                    "delay": delay})
    meta["linkedin_blocks"] = history[-BLOCK_HISTORY:]


def block_summary(history: List[Dict[str, Any]]) -> str:
    """One part per delay: the share of LinkedIn searches blocked at that pace."""
    by_delay: Dict[float, List[Dict[str, Any]]] = {}
    for run in history:
        by_delay.setdefault(run["delay"], []).append(run)
    parts = []
    for delay, runs in sorted(by_delay.items()):
        blocked = sum(run["blocked"] for run in runs)
        searches = sum(run["searches"] for run in runs)
        if not searches:
            continue
        parts.append(f"{delay:g} s between pages: {blocked} of {searches} searches blocked "
                     f"({blocked / searches:.0%}) over {len(runs)} run{'s' if len(runs) != 1 else ''}")
    return "LinkedIn blocks: " + ("; ".join(parts) or "no runs recorded yet")
