"""Exact times: site/exact_times.js fills in site/apps_script.gs, and the filled script is run
with node against stand-ins for Google's services."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

SITE = Path(__file__).resolve().parent.parent / "site"
NODE = shutil.which("node")
TOKEN = "github_pat_11ABCDEFG0123456789_abcdefghijklmnopqrstuvwxyz0123456789ABCDEFGHIJ"

pytestmark = pytest.mark.skipif(NODE is None, reason="node is not installed")


def module(call: str):
    script = (f"import * as m from {json.dumps((SITE / 'exact_times.js').as_uri())};"
              f"console.log(JSON.stringify({call}));")
    out = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True, text=True,
                         check=True, encoding="utf-8")
    return json.loads(out.stdout)


def filled(token=TOKEN, owner="sara-dev", repo="jobsieve", zone="Africa/Cairo"):
    template = (SITE / "apps_script.gs").read_text(encoding="utf-8")
    values = {"owner": owner, "repo": repo, "token": token, "timeZone": zone}
    return module(f"m.fillScript({json.dumps(template)}, {json.dumps(values)})")


# Stand-ins for PropertiesService, UrlFetchApp and ScriptApp that record each call.
HARNESS = r"""
const vm = require("vm");
const [source, status, call] = process.argv.slice(1);
const calls = { fetch: [], triggers: [], deleted: [] };
const builder = (handler) => {
  const t = { handler };
  const b = {
    timeBased: () => b, everyDays: (n) => { t.everyDays = n; return b; },
    atHour: (h) => { t.hour = h; return b; }, nearMinute: (m) => { t.minute = m; return b; },
    inTimezone: (z) => { t.zone = z; return b; }, create: () => { calls.triggers.push(t); return t; },
  };
  return b;
};
const sandbox = {
  console: { log: () => {} },
  PropertiesService: { getScriptProperties: () => ({ getProperty: () => null }) },
  UrlFetchApp: { fetch: (url, opts) => {
    calls.fetch.push({ url, opts });
    return { getResponseCode: () => Number(status), getContentText: () => "" };
  } },
  ScriptApp: { getProjectTriggers: () => [{ getHandlerFunction: () => "runJobsieve" }],
               deleteTrigger: (t) => calls.deleted.push(t.getHandlerFunction()), newTrigger: builder },
};
vm.createContext(sandbox);
vm.runInContext(source, sandbox);
try { vm.runInContext(`${call}()`, sandbox); calls.error = null; } catch (e) { calls.error = e.message; }
console.log(JSON.stringify(calls));
"""


def run_script(source: str, call: str, status: int = 204):
    out = subprocess.run([NODE, "-e", HARNESS, source, str(status), call], capture_output=True, text=True,
                         check=True, encoding="utf-8")
    return json.loads(out.stdout)


def test_token_link_fills_in_the_form_for_the_owner():
    link = module('m.tokenLink("sara-dev")')
    assert link.startswith("https://github.com/settings/personal-access-tokens/new?")
    for part in ("name=jobsieve+runs", "expires_in=366", "actions=write", "target_name=sara-dev"):
        assert part in link
    assert "target_name" not in module('m.tokenLink("")')


@pytest.mark.parametrize("token, ok", [
    (TOKEN, True),
    ("ghp_" + "a1" * 18, True),
    ("  " + TOKEN + "\n", True),
    ("github_pat_short", False),
    ("my-gmail-app-password", False),
    ("", False),
])
def test_looks_like_token(token, ok):
    assert module(f"m.looksLikeToken({json.dumps(token)})") is ok


def test_every_value_is_filled_in_and_nothing_is_left():
    script = filled()
    assert "__" not in script.replace("startsWith(\"__\")", "")
    assert 'const OWNER = "sara-dev";' in script
    assert f'const TOKEN = "{TOKEN}";' in script
    assert 'const TIME_ZONE = "Africa/Cairo";' in script


def test_a_quote_in_a_value_cannot_break_out_of_the_string():
    script = filled(repo='job"sieve')
    assert 'const REPO = "job\\"sieve";' in script


def test_the_page_shows_the_token_shortened():
    shown = module(f"m.maskToken({json.dumps(filled())}, {json.dumps(TOKEN)})")
    assert TOKEN not in shown
    assert f'const TOKEN = "github_pat_…{TOKEN[-4:]}";' in shown


def test_the_filled_script_starts_jobsieve_in_the_users_repository():
    calls = run_script(filled(), "runJobsieve")
    assert calls["error"] is None
    [request] = calls["fetch"]
    assert request["url"] == "https://api.github.com/repos/sara-dev/jobsieve/actions/workflows/jobsieve.yml/dispatches"
    assert request["opts"]["headers"]["Authorization"] == f"Bearer {TOKEN}"
    assert json.loads(request["opts"]["payload"]) == {"ref": "main", "inputs": {"skip_google_jobs": "false"}}


def test_setup_sets_six_runs_in_the_home_time_zone_and_starts_one():
    calls = run_script(filled(zone="Asia/Riyadh"), "setup")
    assert calls["error"] is None
    assert calls["deleted"] == ["runJobsieve"]
    assert [(t["hour"], t["minute"]) for t in calls["triggers"]] == [(h, 17) for h in (7, 10, 13, 16, 19, 22)]
    assert {t["zone"] for t in calls["triggers"]} == {"Asia/Riyadh"}
    assert len(calls["fetch"]) == 1


def test_an_unfilled_script_says_what_is_missing():
    template = (SITE / "apps_script.gs").read_text(encoding="utf-8")
    calls = run_script(template, "runJobsieve")
    assert "TOKEN" in calls["error"] and calls["fetch"] == []


@pytest.mark.parametrize("status, hint", [(401, "expired"), (404, "repository name")])
def test_a_refused_run_fails_loudly_with_a_hint(status, hint):
    calls = run_script(filled(), "runJobsieve", status=status)
    assert calls["error"].startswith(f"GitHub answered {status}.") and hint in calls["error"]


def test_the_workflow_takes_the_input_the_script_sends():
    workflow = (SITE.parent / ".github" / "workflows" / "jobsieve.yml").read_text(encoding="utf-8")
    assert "workflow_dispatch:" in workflow and "skip_google_jobs:" in workflow
    # The first run is one the user starts by hand: it must read Google Jobs like the others.
    assert yaml.safe_load(workflow)[True]["workflow_dispatch"]["inputs"]["skip_google_jobs"]["default"] is False


def test_the_page_shows_only_the_filled_in_values():
    summary = module(f"m.scriptSummary({json.dumps(filled())}, {json.dumps(TOKEN)})")
    assert summary.split("\n") == [
        'const OWNER = "sara-dev";',
        'const REPO = "jobsieve";',
        f'const TOKEN = "github_pat_…{TOKEN[-4:]}";',
        'const TIME_ZONE = "Africa/Cairo";',
    ]
