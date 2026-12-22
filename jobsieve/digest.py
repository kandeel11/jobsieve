"""The emails: the digest of new jobs, and the short report on a run that found nothing.

HTML email clients ignore stylesheets, so every style is inline. English fragments inside
an Arabic email are wrapped as left-to-right, or "2 days ago" is drawn as "ago days 2".
"""

import datetime
import html
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from jobsieve import company_list
from jobsieve.profile import Profile
from jobsieve.sieve import REGION_HOME, REGION_ORDER, REGION_RELOCATION, REGION_REMOTE
from jobsieve.sources.base import SourceHealth
from jobsieve.texts import TEXTS

Job = Dict[str, Any]

# The palette and type of the setup page, so the email and the page read as one product.
# Readex Pro covers Latin and Arabic; clients that do not load web fonts fall back.
FONT = "'Readex Pro','Segoe UI',Tahoma,Arial,sans-serif"
PAPER, CARD, INK, INK_2 = "#edf2ee", "#ffffff", "#10302a", "#4d6a62"
MESH, MESH_SOFT, PASS, PASS_SOFT = "#a7bfb5", "#dfe9e3", "#f2b705", "#fdf1c7"
CAUGHT, CAUGHT_SOFT = "#8c5a7a", "#f4ecf1"

ALERT_COOLDOWN_HOURS = 24

# Gmail hides the end of a message over 102 KB behind a link. A card is about 3 KB, so past some
# thirty jobs the ones with the lowest scores become lines of about 1 KB.
MAX_HTML_BYTES = 95_000

# The group of entry-level jobs that name no stack, shown and counted after the others.
MAYBE = "maybe"

LEVEL_NAMES = {
    "en": {"junior": "Junior", "mid": "Mid-level", "senior": "Senior"},
    "ar": {"junior": "مبتدئ", "mid": "متوسط", "senior": "خبير"},
}


def _esc(value: Any) -> str:
    return html.escape(str(value or ""))


def split_maybe(jobs: List[Job]) -> Tuple[List[Job], List[Job]]:
    """(the jobs for your stack, the entry-level ones whose ad names no stack), each in its order."""
    return [j for j in jobs if not j.get("stack_not_named")], [j for j in jobs if j.get("stack_not_named")]


def groups(jobs: List[Job]) -> List[Tuple[str, List[Job]]]:
    """(group, its jobs) for each group that has any, in the order every message shows them."""
    sure, maybe = split_maybe(jobs)
    ordered = [(region, [j for j in sure if j["region"] == region]) for region in REGION_ORDER] + [(MAYBE, maybe)]
    return [(group, group_jobs) for group, group_jobs in ordered if group_jobs]


class Digest:
    """Builds the emails for one profile, in its language."""

    def __init__(self, profile: Profile):
        self.profile = profile
        self.lang = profile.email_language
        self.t = TEXTS[self.lang]
        home = profile.home
        self.home_name = home.name_ar if self.lang == "ar" else home.name
        self.label = profile.stack.label
        self.start = "right" if self.lang == "ar" else "left"
        self.end = "left" if self.lang == "ar" else "right"

    def text(self, key: str, **values: Any) -> str:
        values.setdefault("label", self.label)
        values.setdefault("home", self.home_name)
        values.setdefault("flag", self.profile.home.flag)
        return self.t[key].format(**values)

    def html_text(self, key: str, **values: Any) -> str:
        """Like text(), escaped for HTML, with the stack and skill names kept left-to-right
        inside Arabic (".NET" would otherwise show its dot on the wrong side)."""
        values.setdefault("label", self.label)
        values.setdefault("home", self.home_name)
        values.setdefault("flag", self.profile.home.flag)
        safe = {name: _esc(value) for name, value in values.items()}
        for name in ("label", "skills", "source"):
            if name in safe:
                safe[name] = self.ltr(safe[name])
        return _esc(self.t[key]).format(**safe)

    def ltr(self, fragment: str) -> str:
        """`fragment` is already HTML-escaped."""
        if self.lang != "ar":
            return fragment
        return f'<span dir="ltr" style="unicode-bidi:isolate;">{fragment}</span>'

    # ----------------------------------------------------------------- pieces

    def heading(self, group: str, short: bool = False) -> str:
        """`group` is one of the regions, or MAYBE."""
        return self.text(("short_" if short else "heading_") + group)

    def counted(self, key: str, n: int, **values: Any) -> str:
        """The form of a sentence that fits the count: key_one, key_two (Arabic), key_few
        (Arabic, 3 to 10), or the plain key."""
        form = {1: "_one", 2: "_two"}.get(n, "_few" if 3 <= n <= 10 else "")
        return self.text(key + form if key + form in self.t else key, n=n, **values)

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
        return self.text("years_many", n=years)

    def at_years_limit(self, job: Job) -> bool:
        years = job.get("min_years")
        return years is not None and years >= self.profile.max_years_experience

    @staticmethod
    def score_tier(score: int) -> str:
        if score >= 75:
            return "strong"
        if score >= 55:
            return "good"
        return "possible"

    def score_badge(self, score: int) -> Tuple[str, str, str, str]:
        """(tier name, background, number colour, border) for the score block on a job."""
        tier = self.score_tier(score)
        label = self.text("badge_" + tier)
        if tier == "strong":
            return label, PASS, INK, PASS
        if tier == "good":
            return label, MESH_SOFT, INK, MESH
        return label, CARD, INK_2, MESH

    def _chip(self, name: str, mine: bool) -> str:
        bg, border = (PASS_SOFT, PASS) if mine else (CARD, MESH)
        return (f'<span style="display:inline-block;margin:0 6px 6px 0;padding:3px 10px;border-radius:999px;'
                f'background:{bg};border:1px solid {border};color:{INK};font-size:12px;line-height:18px;">'
                f'{_esc(name)}</span>')

    def job_card(self, job: Job) -> str:
        score = job.get("match_score", 0)
        tier_label, block_bg, block_ink, block_border = self.score_badge(score)
        mine = set(self.profile.highlight_skills)
        skills = sorted(job.get("matched_skills", []), key=lambda s: s not in mine)
        chips = "".join(self._chip(s, s in mine) for s in skills)

        facts = []
        years_colour = CAUGHT if self.at_years_limit(job) else INK_2
        facts.append(f'<span style="color:{years_colour};">{_esc(self.years_label(job))}</span>')
        if job.get("junior"):
            facts.append(_esc(self.text("junior")))
        facts.append(self.ltr(_esc(self.text("via", source=job.get("source", "")))))
        if job.get("posted_ago"):
            facts.append(self.ltr(_esc(job["posted_ago"])))
        gap = '<span style="color:{0};padding:0 6px;">/</span>'.format(MESH)
        facts_html = gap.join(facts)

        note = ""
        if job.get("stack_not_named"):
            note = (f'<p style="margin:10px 0 0 0;padding:{"0 10px 0 0" if self.lang == "ar" else "0 0 0 10px"};'
                    f'border-{self.start}:3px solid {CAUGHT};color:{CAUGHT};font-size:13px;line-height:19px;">'
                    f'{self.html_text("stack_not_named")}</p>')

        url = _esc(job["url"])
        location = _esc(job.get("location") or "Remote")
        return f"""
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:separate;background:{CARD};border:1px solid {MESH_SOFT};border-radius:14px;margin:0 0 12px 0;">
  <tr>
    <td width="68" valign="top" style="padding:18px 0 18px 0;padding-{self.start}:18px;">
      <div style="width:56px;border-radius:10px;background:{block_bg};border:1px solid {block_border};text-align:center;padding:8px 0 6px 0;">
        <div style="font-size:22px;line-height:24px;font-weight:700;color:{block_ink};">{score}</div>
        <div style="font-size:10px;line-height:14px;color:{block_ink};">{_esc(tier_label)}</div>
      </div>
    </td>
    <td valign="top" style="padding:16px 18px 18px 14px;padding-{self.start}:14px;padding-{self.end}:18px;">
      <a href="{url}" target="_blank" dir="ltr" style="display:block;color:{INK};text-decoration:none;font-size:17px;line-height:23px;font-weight:600;text-align:left;">{_esc(job["title"])}</a>
      <div dir="ltr" style="margin:3px 0 0 0;font-size:14px;line-height:20px;color:{INK};text-align:left;"><strong style="font-weight:600;">{_esc(job["company"])}</strong><span style="color:{MESH};padding:0 6px;">/</span><span style="color:{INK_2};">{location}</span></div>
      <div style="margin:8px 0 0 0;font-size:12px;line-height:18px;color:{INK_2};">{facts_html}</div>
      {note}
      {f'<div dir="ltr" style="margin:12px 0 0 0;text-align:left;font-size:0;">{chips}</div>' if chips else ''}
      <div style="margin:12px 0 0 0;">
        <a href="{url}" target="_blank" style="display:inline-block;background:{INK};color:{PAPER};text-decoration:none;padding:8px 16px;border-radius:8px;font-size:13px;line-height:18px;font-weight:600;">{_esc(self.text("open_job"))}</a>
      </div>
    </td>
  </tr>
</table>"""

    def job_line(self, job: Job) -> str:
        """A job in a line instead of a card, for a digest too long for Gmail."""
        facts = f'{job.get("match_score", 0)} / {self.years_label(job)}'
        return (f'<div dir="ltr" style="padding:9px 4px;border-bottom:1px solid {MESH_SOFT};font-size:14px;line-height:20px;text-align:left;">'
                f'<a href="{_esc(job["url"])}" target="_blank" style="color:{INK};font-weight:600;">{_esc(job["title"])}</a><br>'
                f'<span style="font-size:12px;line-height:18px;color:{INK_2};">{_esc(job["company"])} / {_esc(job.get("location") or "Remote")} / '
                f'<span dir="{self.t["dir"]}">{_esc(facts)}</span></span></div>')

    def footer_text(self) -> str:
        skills = ", ".join(self.profile.highlight_skills)
        return self.text("footer", skills=self.text("footer_skills", skills=skills) if skills else "")

    def footer_html(self) -> str:
        skills = ", ".join(self.profile.highlight_skills)
        extra = self.html_text("footer_skills", skills=skills) if skills else ""
        return _esc(self.t["footer"]).format(label=self.ltr(_esc(self.label)), home=_esc(self.home_name), skills=extra)

    def sources_table(self, health: SourceHealth) -> str:
        """Every source with what it brought, three to a row; a source in trouble shows why."""
        cells = []
        for entry in health.entries:
            ok = entry["status"] == "ok"
            skipped = entry["status"] == "skipped"
            detail = str(entry["fetched"]) if ok else (entry["note"] or entry["status"])
            colour = INK_2 if ok or skipped else CAUGHT
            mark = {"ok": "", "skipped": "&#8211; "}.get(entry["status"], "! ")
            cells.append(f'<td width="33%" valign="top" style="padding:4px 8px 4px 0;font-size:12px;line-height:17px;color:{colour};">'
                         f'{mark}<strong style="color:{INK if ok else colour};font-weight:600;">{_esc(entry["name"])}</strong> {_esc(detail)}</td>')
        rows = ["".join(cells[i:i + 3]) for i in range(0, len(cells), 3)]
        body = "".join(f"<tr>{row}</tr>" for row in rows)
        return f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" dir="ltr">{body}</table>'

    # ----------------------------------------------------------------- the companies list

    def company_links(self, company: Dict[str, Any]) -> List[Tuple[str, str]]:
        """(text, address) of the two searches offered for a company."""
        country = self.profile.home.name
        return [(self.text("companies_careers"), company_list.careers_search_url(company["name"], country)),
                (self.text("companies_recruiters"), company_list.recruiter_search_url(company["name"], country))]

    def companies_html(self, companies: Sequence[Dict[str, Any]]) -> str:
        if not companies:
            return ""
        gap = f'<span style="color:{MESH};padding:0 8px;">/</span>'
        rows = []
        for i, company in enumerate(companies):
            links = gap.join(
                f'<a href="{_esc(url)}" target="_blank" style="color:{INK};font-size:13px;line-height:18px;font-weight:600;">{_esc(text)}</a>'
                for text, url in self.company_links(company))
            rows.append(
                f'<tr><td style="padding:12px 16px;{f"border-top:1px solid {MESH_SOFT};" if i else ""}">'
                f'<div dir="ltr" style="font-size:15px;line-height:21px;font-weight:600;color:{INK};text-align:left;">{_esc(company["name"])}</div>'
                f'<div dir="ltr" style="font-size:13px;line-height:19px;text-align:left;"><a href="{_esc(company["url"])}" target="_blank" style="color:{INK_2};">{_esc(company["title"])}</a></div>'
                f'<div style="margin:6px 0 0 0;">{links}</div></td></tr>')
        return (
            self._section_heading(self.html_text("companies_heading"), len(companies))
            + f'<p style="margin:0 0 12px 0;font-size:13px;line-height:20px;color:{INK_2};">{self.html_text("companies_note")}</p>'
            + f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:separate;background:{CARD};border:1px solid {MESH_SOFT};border-radius:14px;margin:0 0 12px 0;">{"".join(rows)}</table>')

    def companies_text(self, companies: Sequence[Dict[str, Any]]) -> List[str]:
        """Lines for a plain-text message."""
        if not companies:
            return []
        lines = [self.text("companies_heading"), self.text("companies_note"), ""]
        for company in companies:
            lines += [f"- {company['name']}: {company['title']}", f"  {company['url']}"]
            lines += [f"  {text}: {url}" for text, url in self.company_links(company)]
            lines.append("")
        return lines

    # ----------------------------------------------------------------- the digest

    def subject(self, jobs: List[Job], day: str) -> str:
        """Counts the jobs for your stack, and the rest apart:
        "🎯 2 new .NET jobs + 1 worth a look (13/11)"."""
        sure, maybe = split_maybe(jobs)
        if not sure:
            return self.text("subject_maybe", headline=self.headline(jobs), day=day)
        more = self.text("subject_more", n=len(maybe)) if maybe else ""
        return self.counted("subject", len(sure), more=more, day=day)

    def headline(self, jobs: List[Job]) -> str:
        sure, maybe = split_maybe(jobs)
        return self.counted("headline", len(sure)) if sure or not maybe else self.counted("maybe", len(maybe))

    def _section_heading(self, title: str, count: int) -> str:
        """`title` is escaped HTML."""
        return (
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin:26px 0 12px 0;border-bottom:2px solid {INK};">'
            f'<tr><td style="padding:0 0 8px 0;font-size:18px;line-height:24px;font-weight:700;color:{INK};text-align:{self.start};">{title}</td>'
            f'<td style="padding:0 0 8px 0;padding-{self.start}:12px;font-size:13px;line-height:24px;color:{INK_2};text-align:{self.end};">{count}</td></tr></table>')

    def level_name(self) -> str:
        return LEVEL_NAMES[self.lang][self.profile.level]

    def profile_line(self) -> str:
        """Escaped HTML."""
        return self.html_text("profile_line", level=self.level_name())

    def html(self, jobs: List[Job], run_time: str, health: SourceHealth,
             companies: Sequence[Dict[str, Any]] = ()) -> str:
        """The digest, with as many of the best jobs on cards as Gmail shows whole."""
        best_first = sorted(jobs, key=lambda job: -job.get("match_score", 0))
        page = ""
        for cards in range(len(jobs), -1, -1):
            page = self._page(jobs, {id(job) for job in best_first[:cards]}, run_time, health, companies)
            if len(page.encode("utf-8")) <= MAX_HTML_BYTES:
                break
        return page

    def _page(self, jobs: List[Job], on_cards: Set[int], run_time: str, health: SourceHealth,
              companies: Sequence[Dict[str, Any]]) -> str:
        found = dict(groups(jobs))
        tally = [r for r in REGION_ORDER if r == REGION_HOME or (r == REGION_REMOTE and self.profile.remote)
                 or (r == REGION_RELOCATION and self.profile.relocate_to)]
        tally += [MAYBE] if MAYBE in found else []
        t = self.t

        # The first cell lines up with the headline through its own padding: Gmail drops
        # negative margins.
        tally_cells = "".join(
            f'<td valign="top" style="padding:12px 16px;{f"border-{self.start}:1px solid #2c4f47;" if i else f"padding-{self.start}:0;"}">'
            f'<div style="font-size:22px;line-height:26px;font-weight:700;color:{PASS if g in found else MESH};">{len(found.get(g, []))}</div>'
            f'<div style="font-size:12px;line-height:16px;color:{MESH};">{_esc(self.heading(g, short=True))}</div></td>'
            for i, g in enumerate(tally))

        sections: List[str] = []
        for group, group_jobs in found.items():
            sections.append(self._section_heading(self.html_text("heading_" + group), len(group_jobs)))
            sections.extend(self.job_card(job) for job in group_jobs if id(job) in on_cards)
            sections.extend(self.job_line(job) for job in group_jobs if id(job) not in on_cards)

        problems = ""
        if health.problems:
            names = ", ".join(f'{e["name"]} ({e["note"]})' for e in health.problems)
            problems = (f'<div style="margin:6px 0 0 0;padding:12px 14px;background:{CAUGHT_SOFT};border-radius:10px;'
                        f'font-size:13px;line-height:19px;color:{CAUGHT};">{_esc(self.text("problems", names=names))}</div>')

        return f"""<!DOCTYPE html>
<html lang="{self.lang}" dir="{t["dir"]}">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light">
  <meta name="supported-color-schemes" content="light">
  <title>jobsieve</title>
  <link href="https://fonts.googleapis.com/css2?family=Readex+Pro:wght@400;600;700&amp;display=swap" rel="stylesheet">
</head>
<body style="margin:0;padding:0;background:{PAPER};font-family:{FONT};color:{INK};">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background:{PAPER};">
<tr><td align="center" style="padding:24px 12px;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:640px;">
    <tr><td style="background:{INK};border-radius:18px;padding:22px 22px 0 22px;text-align:{self.start};">
      <div dir="ltr" style="font-size:14px;line-height:18px;font-weight:600;color:{MESH};text-align:{self.start};">jobsieve</div>
      <h1 style="margin:14px 0 4px 0;font-size:28px;line-height:34px;font-weight:700;color:{PAPER};">{_esc(self.headline(jobs))}</h1>
      <div style="font-size:14px;line-height:20px;color:{MESH};">{self.profile_line()}<br>{self.ltr(_esc(run_time))}</div>
      <table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin:18px 0 0 0;">
        <tr>{tally_cells}</tr>
      </table>
      <div style="height:16px;line-height:16px;font-size:0;">&nbsp;</div>
    </td></tr>
    <tr><td style="padding:0 4px;">
      {"".join(sections)}
      {self.companies_html(companies)}
      {problems}
    </td></tr>
    <tr><td style="padding:26px 6px 8px 6px;border-top:1px solid {MESH};">
      <p style="margin:18px 0 12px 0;font-size:12px;line-height:18px;color:{INK_2};">{self.footer_html()}</p>
      <div style="font-size:12px;line-height:17px;font-weight:600;color:{INK};margin:0 0 4px 0;">{_esc(self.text("sources"))}</div>
      {self.sources_table(health)}
      <p style="margin:14px 0 0 0;font-size:11px;line-height:16px;color:{INK_2};">{_esc(self.text("sent_by"))}</p>
    </td></tr>
  </table>
</td></tr>
</table>
</body>
</html>
"""

    def plain_text(self, subject: str, jobs: List[Job], health: SourceHealth,
                   companies: Sequence[Dict[str, Any]] = ()) -> str:
        lines = [subject, "=" * 40, ""]
        idx = 0
        for group, group_jobs in groups(jobs):
            lines += [self.heading(group), ""]
            for job in group_jobs:
                idx += 1
                lines.append(f"{idx}. {job['title']} - {job['company']} ({job['location'] or 'Remote'}) "
                             f"[{job.get('match_score', 0)}]")
                note = self.text("plain_stack_not_named") if job.get("stack_not_named") else ""
                lines.append(f"   {self.years_label(job)}{note}")
                lines.append(f"   {job['url']}")
                lines.append("")
        lines += self.companies_text(companies)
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
