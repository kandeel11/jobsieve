"""The setup page's part for the sites that block jobsieve: Google Jobs and the inbox alerts."""

import re
from pathlib import Path

from jobsieve.sources import inbox_alerts, plan

ROOT = Path(__file__).resolve().parent.parent
PAGE = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
SCRIPT = (ROOT / "site" / "app.js").read_text(encoding="utf-8")
STYLE = (ROOT / "site" / "style.css").read_text(encoding="utf-8")
FREE_REQUESTS_A_MONTH = 200  # JSearch's Basic plan, read on its pricing page on 2026-12-22


def _step(step_id):
    return re.search(rf'<li id="{step_id}"[^>]*>(.*?)</li>', PAGE, re.S).group(1)


def _checkbox(box_id):
    return re.search(rf'<input type="checkbox" id="{box_id}"[^>]*>', PAGE).group(0)


def test_both_ways_are_asked_about_before_more_options():
    more = PAGE.index('<details class="more">')
    for box in ("googleJobs", "inboxAlerts"):
        assert PAGE.index(f'id="{box}"') < more


def test_the_inbox_is_read_only_when_the_user_says_so():
    assert "checked" not in _checkbox("inboxAlerts")
    assert re.search(r"^  inboxAlerts: false,", SCRIPT, re.M)
    # Google Jobs only shows its step: the page and the script must start the same way.
    assert "checked" in _checkbox("googleJobs")
    assert re.search(r"^  googleJobs: true,", SCRIPT, re.M)


def test_google_jobs_has_a_step_with_its_secret():
    step = _step("googleSetup")
    assert 'data-copy="JSEARCH_RAPIDAPI_KEY"' in step and "secrets-link" in step
    workflow = (ROOT / ".github" / "workflows" / "jobsieve.yml").read_text(encoding="utf-8")
    assert "secrets.JSEARCH_RAPIDAPI_KEY" in workflow


def test_the_alerts_step_links_every_site_whose_alerts_are_read():
    links = re.findall(r'<a href="https://(?:www\.)?([a-z.]+)"', _step("alertsSetup"))
    assert sorted(host.split(".")[0] for host in links) == sorted(inbox_alerts.SITES)


def test_the_free_plan_is_enough_for_what_the_page_promises():
    assert plan.MAX_GOOGLE_QUERIES * 31 <= FREE_REQUESTS_A_MONTH
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for text in (SCRIPT, readme):
        assert f"{FREE_REQUESTS_A_MONTH} requests a month" in text
        assert f"at most {plan.MAX_GOOGLE_QUERIES} a day" in text


def test_there_is_an_arabic_letter_for_every_step():
    steps = PAGE[PAGE.index('id="stepRepo"'):PAGE.index('id="exact"')].count("<li")
    letters = re.search(r"@counter-style abjad \{[^}]*symbols: ([^;]*);", STYLE).group(1).split()
    # The help list is after the optional part, so only the setup steps are counted.
    assert steps == 9 and len(letters) >= steps
