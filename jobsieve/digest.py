"""The emails: the digest of new jobs, and the short report on a run that found nothing.

HTML email clients ignore stylesheets, so every style is inline. English fragments inside
an Arabic email are wrapped as left-to-right, or "2 days ago" is drawn as "ago days 2".
"""

import datetime
import html
from typing import Any, Dict, List, Optional, Tuple

from jobsieve.profile import Profile
from jobsieve.sieve import REGION_HOME, REGION_ORDER, REGION_RELOCATION, REGION_REMOTE
from jobsieve.sources.base import SourceHealth
from jobsieve.texts import TEXTS

Job = Dict[str, Any]

FONT = "'Segoe UI',Tahoma,Geneva,Verdana,sans-serif"
INK, MUTED, LINE, ACCENT = "#0f172a", "#475569", "#e2e8f0", "#0f766e"

ALERT_COOLDOWN_HOURS = 24


class Digest:
    """Builds the emails for one profile, in its language."""

    def __init__(self, profile: Profile):
        self.profile = profile
        self.lang = profile.email_language
        self.t = TEXTS[self.lang]
        home = profile.home
        self.home_name = home.name_ar if self.lang == "ar" else home.name
        self.label = profile.stack.label

    def text(self, key: str, **values: Any) -> str:
        values.setdefault("label", self.label)
        values.setdefault("home", self.home_name)
        values.setdefault("flag", self.profile.home.flag)
        return self.t[key].format(**values)

    def ltr(self, fragment: str) -> str:
        """`fragment` is already HTML-escaped."""
        if self.lang != "ar":
            return fragment
        return f'<span dir="ltr" style="display:inline-block;">{fragment}</span>'

    # ----------------------------------------------------------------- pieces

    def heading(self, region: str, short: bool = False) -> str:
        return self.text(("short_" if short else "heading_") + region)

    def years_label(self, job: Job) -> str:
        years = job.get("min_years")
        if years is None:
            return self.text("years_unknown")
        if years == 0:
            return self.text("years_zero")
        if years == 1:
            return self.text("years_one")
        if years == 2 and "years_two" in self.t:
            return self.text("years_two")
        label = self.text("years_many", n=years)
        return f"⚠️ {label}" if years >= self.profile.max_years_experience else label

    def score_badge(self, score: int) -> Tuple[str, str, str]:
        """(label, background, text colour)."""
        if score >= 75:
            return self.text("badge_strong", n=score), "#dcfce7", "#166534"
        if score >= 55:
            return self.text("badge_good", n=score), "#dbeafe", "#1e40af"
        return self.text("badge_possible", n=score), "#fef9c3", "#854d0e"

    def job_card(self, idx: int, job: Job) -> str:
        label, badge_bg, badge_color = self.score_badge(job.get("match_score", 0))
        chip = (f"display:inline-block;background:#f1f5f9;color:#334155;padding:3px 9px;border-radius:12px;"
                f"font-size:12px;margin:2px 4px 2px 0;border:1px solid #cbd5e1;font-family:{FONT};")
        skills = "".join(f'<span style="{chip}">{html.escape(s)}</span>' for s in job.get("matched_skills", []))

        meta = [self.ltr(f'📌 <strong>{html.escape(job.get("source", ""))}</strong>')]
        if job.get("posted_ago"):
            meta.insert(0, self.ltr(f'🕒 {html.escape(job["posted_ago"])}'))
        if job.get("junior"):
            meta.append(self.text("junior"))

        stack_note = ""
        if job.get("stack_not_named"):
            stack_note = (f'<p style="margin:0 0 8px 0;font-size:13px;color:#92400e;">'
                          f'{html.escape(self.text("stack_not_named"))}</p>')

        location = html.escape(job.get("location") or "Remote")
        return f"""
        <div style="background:#ffffff;border:1px solid {LINE};border-radius:12px;padding:18px;margin-bottom:14px;">
          <div>
            <span style="display:inline-block;background:{badge_bg};color:{badge_color};padding:2px 10px;border-radius:6px;font-size:12px;font-weight:700;">{html.escape(label)}</span>
            <span style="display:inline-block;color:#64748b;font-size:12px;margin:0 8px;">{" • ".join(meta)}</span>
          </div>
          <h3 style="margin:10px 0 4px 0;font-size:17px;color:{INK};direction:ltr;text-align:left;">{idx}. {html.escape(job["title"])}</h3>
          <p style="margin:0 0 6px 0;font-size:14px;color:{MUTED};direction:ltr;text-align:left;">
            🏢 <strong>{html.escape(job["company"])}</strong> &nbsp;|&nbsp; 📍 {location}
          </p>
          <p style="margin:0 0 8px 0;font-size:13px;color:{MUTED};">{html.escape(self.years_label(job))}</p>
          {stack_note}
          <div style="margin:8px 0 12px 0;direction:ltr;text-align:left;">{skills}</div>
          <div style="margin-top:14px;">
            <a href="{html.escape(job["url"])}" target="_blank"
               style="display:inline-block;background:{ACCENT};color:#ffffff;text-decoration:none;padding:8px 18px;border-radius:8px;font-size:13px;font-weight:600;">{html.escape(self.text("open_job"))}</a>
          </div>
        </div>"""

    def footer_text(self) -> str:
        skills = ", ".join(self.profile.highlight_skills)
        return self.text("footer", skills=self.text("footer_skills", skills=skills) if skills else "")

    # ----------------------------------------------------------------- the digest

    def subject(self, count: int, day: str) -> str:
        return self.text("subject", n=count, day=day)

    def html(self, jobs: List[Job], run_time: str, health: SourceHealth) -> str:
        counts = {region: sum(1 for j in jobs if j["region"] == region) for region in REGION_ORDER}
        regions = [r for r in REGION_ORDER if r == REGION_HOME or (r == REGION_REMOTE and self.profile.remote)
                   or (r == REGION_RELOCATION and self.profile.relocate_to)]

        sections: List[str] = []
        idx = 0
        for region in REGION_ORDER:
            region_jobs = [j for j in jobs if j["region"] == region]
            if not region_jobs:
                continue
            sections.append(f'<h2 style="margin:22px 0 10px 0;font-size:17px;color:{INK};">'
                            f'{html.escape(self.heading(region))} ({len(region_jobs)})</h2>')
            for job in region_jobs:
                idx += 1
                sections.append(self.job_card(idx, job))

        problems = ""
        if health.problems:
            names = ", ".join(f'{e["name"]} ({e["note"]})' for e in health.problems)
            problems = (f'<div style="margin:0 18px 14px 18px;padding:10px 14px;background:#fef2f2;border:1px solid #fecaca;'
                        f'border-radius:8px;font-size:13px;color:#991b1b;">{html.escape(self.text("problems", names=names))}</div>')

        tally = " &nbsp;|&nbsp; ".join(
            f'{html.escape(self.heading(r, short=True))} <strong>{counts[r]}</strong>' for r in regions)
        t = self.t
        return f"""<!DOCTYPE html>
<html lang="{self.lang}" dir="{t["dir"]}">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>jobsieve</title>
</head>
<body style="margin:0;padding:0;background-color:#f1f5f9;font-family:{FONT};">
  <div style="max-width:680px;margin:20px auto;background:#f8fafc;border-radius:16px;overflow:hidden;border:1px solid #cbd5e1;">
    <div style="background:{INK};color:#ffffff;padding:24px;text-align:{t["align"]};">
      <div style="font-size:12px;letter-spacing:2px;color:#5eead4;text-transform:uppercase;" dir="ltr">jobsieve</div>
      <h1 style="margin:6px 0 0 0;font-size:22px;">{html.escape(self.text("title"))}</h1>
      <div style="margin-top:12px;font-size:13px;background:rgba(255,255,255,0.12);padding:10px 14px;border-radius:8px;">
        {self.text("summary", n=len(jobs))}: {tally}
        <br>⏰ {html.escape(run_time)}
      </div>
    </div>
    <div style="padding:4px 18px 8px 18px;">
      {"".join(sections)}
    </div>
    {problems}
    <div style="background:{LINE};color:{MUTED};padding:14px 20px;font-size:12px;text-align:center;">
      {html.escape(self.footer_text())}
      <div dir="ltr" style="margin-top:6px;">{html.escape(health.as_text())}</div>
    </div>
  </div>
</body>
</html>
"""

    def plain_text(self, subject: str, jobs: List[Job], health: SourceHealth) -> str:
        lines = [subject, "=" * 40, ""]
        idx = 0
        for region in REGION_ORDER:
            region_jobs = [j for j in jobs if j["region"] == region]
            if not region_jobs:
                continue
            lines += [self.heading(region), ""]
            for job in region_jobs:
                idx += 1
                lines.append(f"{idx}. {job['title']} - {job['company']} ({job['location'] or 'Remote'}) "
                             f"[{job.get('match_score', 0)}]")
                note = self.text("plain_stack_not_named") if job.get("stack_not_named") else ""
                lines.append(f"   {self.years_label(job)}{note}")
                lines.append(f"   {job['url']}")
                lines.append("")
        lines.append(f"{self.text('sources')}: {health.as_text()}")
        return "\r\n".join(lines)

    # ----------------------------------------------------------------- a run with nothing new

    def quiet_report(self, kind: str, health: SourceHealth, stats: Dict[str, int], reasons: Dict[str, int],
                     run_time: str, day: str) -> Tuple[str, str]:
        """(subject, plain-text body) for a run that found no new matching job."""
        if kind == "alert":
            subject = self.text("quiet_subject_alert", day=day)
            lines = [self.text("quiet_alert_intro"), ""]
            lines += [f"- {e['name']}: {e['note']}" for e in health.failures]
            lines += ["", self.text("quiet_alert_hint"), ""]
        else:
            subject = self.text("quiet_subject_empty", day=day)
            lines = [self.text("quiet_empty_intro"), ""]

        lines.append(self.text("quiet_stats", fetched=stats["fetched"], new=stats["new"], rejected=stats["rejected"]))
        if reasons:
            lines += ["", self.text("quiet_reasons")]
            for group, count in sorted(reasons.items(), key=lambda kv: -kv[1])[:5]:
                lines.append(f"- {self.text('group_' + group)}: {count}")
        lines += ["", f"{self.text('sources')}: {health.as_text()}", f"{self.text('run_time')}: {run_time}"]
        return subject, "\r\n".join(lines)


def quiet_report_kind(meta: Dict[str, Any], today: str, has_failures: bool, now: datetime.datetime,
                      send_empty: bool = True) -> Optional[str]:
    """Which email, if any, a run that found nothing should send: "alert", "empty" or None.

    "alert" when a source failed outright (at most once per ALERT_COOLDOWN_HOURS).
    "empty" once a day, so a quiet day still shows the hunter ran, but not on a day a
    digest or another report already went out.
    """
    if has_failures:
        last = meta.get("last_alert_at", "")
        try:
            recent = bool(last) and now - datetime.datetime.fromisoformat(last) < datetime.timedelta(hours=ALERT_COOLDOWN_HOURS)
        except ValueError:
            recent = False
        if not recent:
            return "alert"
    if send_empty and meta.get("last_email_date") != today:
        return "empty"
    return None
