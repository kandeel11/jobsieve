"""Updating a copy: real git repositories in a temporary folder stand for the template, the copy
and the copy's repository on GitHub. Only GitHub's API is made up."""

import io
import json
import os
import re
import subprocess
import urllib.error
from pathlib import Path

import pytest
import yaml

from jobsieve import run, update
from jobsieve.notify import REQUIRED

ROOT = Path(__file__).resolve().parent.parent
HUNT = ".github/workflows/jobsieve.yml"
COPY = "sara/my-jobs"

FIRST = {
    "jobsieve/run.py": "one\ntwo\nthree\nfour\nfive\nsix\nseven\n",
    "jobsieve/old.py": "old\n",
    "catalog/countries.json": "egypt\nkuwait\n\n\n\n\n\noman\n",
    "requirements.txt": "requests\n",
    "README.md": "jobsieve\n",
    "docs/setup.txt": "setup\n",
    HUNT: "name: jobsieve\non:\n  schedule:\n    - cron: '17 5 * * *'\njobs:\n  hunt:\n    env:\n      GMAIL: x\n",
    ".github/workflows/pages.yml": "pages\n",
    ".github/workflows/update.yml": "update\n",
}


class Git:
    def __init__(self, root):
        self.root = root

    def __call__(self, *args, day=None):
        env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
        for who in ("AUTHOR", "COMMITTER"):
            env.update({f"GIT_{who}_NAME": "Sara", f"GIT_{who}_EMAIL": "sara@example.com"})
            if day:
                env[f"GIT_{who}_DATE"] = f"2027-01-{day:02}T12:00:00Z"
        return subprocess.run(["git", *args], cwd=self.root, env=env, check=True, capture_output=True,
                              text=True, encoding="utf-8").stdout

    def commit(self, files, message="change", day=None):
        """Write the files (None deletes one) and commit them."""
        for name, text in files.items():
            path = self.root / name
            if text is None:
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8", newline="\n")
        self("add", "--all")
        self("commit", "--quiet", "--message", message, day=day)


class World:
    """The template with v1 (day 1), a copy made on day 2, and GitHub."""

    def __init__(self, folder, monkeypatch):
        self.monkeypatch = monkeypatch
        self.issues, self.releases = [], []
        for name in ("template", "copy", "github"):
            (folder / name).mkdir()
        self.template, self.copy, self.github = (Git(folder / name) for name in ("template", "copy", "github"))
        self.github("init", "--quiet", "--bare", "--initial-branch=main")
        self.template("init", "--quiet", "--initial-branch=main")
        self.publish("v1", FIRST, day=1)
        self.copy("init", "--quiet", "--initial-branch=main")
        self.copy("remote", "add", "origin", str(self.github.root))
        self.copy.commit(FIRST, "Initial commit", day=2)
        self.edit({"profile.yml": "stack: dotnet\n", "data/seen_jobs.json": "{}\n"})
        monkeypatch.setattr(update, "TEMPLATE_URL", str(self.template.root))
        monkeypatch.setattr(update, "api", self.api)
        monkeypatch.setattr(update, "profile_problem", lambda root: None)
        monkeypatch.setenv("GITHUB_REPOSITORY", COPY)
        monkeypatch.setenv("GITHUB_REF_NAME", "main")
        monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
        monkeypatch.chdir(self.copy.root)

    def api(self, method, path, token, body=None):
        if path == f"/repos/{COPY}/issues" and method == "POST":
            self.issues.append(body)
            return body
        if path.startswith(f"/repos/{COPY}/issues?"):
            return self.issues
        name = path.rsplit("/", 1)[1]
        tag = self.releases[-1] if name == "latest" and self.releases else name
        if tag not in self.releases:
            raise urllib.error.HTTPError(path, 404, "Not Found", {}, io.BytesIO())
        return {"tag_name": tag, "html_url": f"https://github.com/kandeel11/jobsieve/releases/tag/{tag}"}

    def publish(self, tag, files, day):
        self.template.commit(files, f"work for {tag}", day=day)
        self.template("tag", tag)
        self.releases.append(tag)

    def edit(self, files, message="mine"):
        self.copy.commit(files, message, day=3)
        self.copy("push", "--quiet", "origin", "main")

    def update(self, *args, event="workflow_dispatch"):
        self.monkeypatch.setenv("GITHUB_EVENT_NAME", event)
        code = update.main(list(args))
        assert not self.copy("status", "--porcelain")
        assert self.copy("rev-parse", "HEAD") == self.github("rev-parse", "main")
        return code

    def weekly(self):
        return self.update(event="schedule")

    def text(self, path):
        """The file as it is in the copy's repository on GitHub, or None."""
        done = subprocess.run(["git", "show", f"main:{path}"], cwd=self.github.root, capture_output=True,
                              text=True, encoding="utf-8")
        return None if done.returncode else done.stdout

    def commits(self):
        return self.github("log", "--format=%s", "main").splitlines()

    def on(self):
        return (self.text(update.RELEASE_FILE) or "").split(" ")[0]


@pytest.fixture
def world(tmp_path, monkeypatch):
    return World(tmp_path, monkeypatch)


# ------------------------------------------------------------------ a fix reaches the copy

def test_a_release_reaches_a_copy_made_before_it_as_one_commit(world):
    # The real case: Talent.com closed its site for Kuwait after copies were made.
    world.publish("v2", {"catalog/countries.json": "egypt\n\n\n\n\n\noman\n", "jobsieve/new.py": "new\n",
                         "jobsieve/old.py": None}, day=5)
    assert world.weekly() == 0
    assert world.text("catalog/countries.json") == "egypt\n\n\n\n\n\noman\n"
    assert world.text("jobsieve/new.py") == "new\n" and world.text("jobsieve/old.py") is None
    assert world.commits() == ["chore: update jobsieve to v2", "mine", "Initial commit"]
    assert world.on() == "v2" and not world.issues


def test_the_profile_and_the_sent_jobs_are_left_alone(world):
    world.publish("v2", {"profile.yml": "stack: java\n", "data/seen_jobs.json": "theirs\n",
                         "data/sample.json": "theirs\n", "jobsieve/run.py": "v2\n"}, day=5)
    assert world.weekly() == 0
    assert world.text("jobsieve/run.py") == "v2\n"
    assert world.text("profile.yml") == "stack: dotnet\n" and world.text("data/seen_jobs.json") == "{}\n"
    assert world.text("data/sample.json") is None


def test_each_release_is_installed_once_and_the_next_one_builds_on_it(world):
    world.publish("v2", {"jobsieve/run.py": FIRST["jobsieve/run.py"] + "eight\n"}, day=5)
    world.weekly()
    world.weekly()
    world.publish("v3", {"jobsieve/run.py": "zero\n" + FIRST["jobsieve/run.py"] + "eight\n"}, day=6)
    world.weekly()
    assert world.commits()[:3] == ["chore: update jobsieve to v3", "chore: update jobsieve to v2", "mine"]
    assert world.text("jobsieve/run.py") == "zero\n" + FIRST["jobsieve/run.py"] + "eight\n"


def test_main_is_not_installed_before_it_is_released(world):
    world.template.commit({"jobsieve/run.py": "half done\n"}, day=5)
    world.weekly()
    assert world.text("jobsieve/run.py") == FIRST["jobsieve/run.py"] and world.on() == ""


def test_a_copy_newer_than_the_release_is_not_taken_back(world, capsys):
    # The copy was made on day 2 from a main that already had more than v1, released on day 1.
    assert world.weekly() == 0 and world.update() == 0
    assert "already has everything in v1" in capsys.readouterr().out
    assert world.commits() == ["mine", "Initial commit"]


def test_a_template_with_no_release_changes_nothing(world, capsys):
    world.releases.clear()
    assert world.weekly() == 0
    assert "no release yet" in capsys.readouterr().out


def test_a_run_that_saves_its_jobs_meanwhile_does_not_stop_the_update(world, tmp_path):
    world.publish("v2", {"jobsieve/run.py": "v2\n"}, day=5)
    (tmp_path / "hunt").mkdir()
    hunt = Git(tmp_path / "hunt")
    hunt("clone", "--quiet", str(world.github.root), ".")

    def save_seen_jobs(root):
        hunt.commit({"data/seen_jobs.json": "{1}\n"}, "chore: update seen_jobs.json [skip ci]", day=6)
        hunt("push", "--quiet")

    world.monkeypatch.setattr(update, "profile_problem", save_seen_jobs)
    assert world.weekly() == 0
    assert world.text("data/seen_jobs.json") == "{1}\n" and world.text("jobsieve/run.py") == "v2\n"


# ------------------------------------------------------------------ the owner's own edits

MY_COUNTRY = "egypt\nkuwait\n\n\n\n\n\noman\nsudan\n"


def test_an_edit_that_does_not_clash_stays(world):
    world.edit({"catalog/countries.json": MY_COUNTRY})
    world.publish("v2", {"catalog/countries.json": "egypt\n\n\n\n\n\noman\n"}, day=5)
    world.weekly()
    assert world.text("catalog/countries.json") == "egypt\n\n\n\n\n\noman\nsudan\n"


def test_a_clash_installs_nothing_and_says_so_once(world):
    world.edit({"jobsieve/run.py": "mine\n"})
    world.publish("v2", {"jobsieve/run.py": "v2\n", "requirements.txt": "requests\nlxml\n"}, day=5)
    # Not a failed run every week: the issue is the message, and it is opened once.
    assert world.weekly() == 0 and world.weekly() == 0
    assert world.text("jobsieve/run.py") == "mine\n" and world.text("requirements.txt") == "requests\n"
    assert world.commits()[0] == "mine" and world.on() == ""
    [issue] = world.issues
    assert issue["title"] == "jobsieve v2 is not installed: it clashes with your changes"
    assert "`jobsieve/run.py`" in issue["body"] and "requirements.txt" not in issue["body"]
    assert f"https://github.com/{COPY}/actions/workflows/update.yml" in issue["body"]


def test_overwrite_takes_the_release_only_where_the_two_clash(world):
    world.edit({"jobsieve/run.py": "mine\n", "catalog/countries.json": MY_COUNTRY})
    world.publish("v2", {"jobsieve/run.py": "v2\n", "catalog/countries.json": "egypt\n\n\n\n\n\noman\n"}, day=5)
    assert world.update("--overwrite") == 0
    assert world.text("jobsieve/run.py") == "v2\n"
    assert world.text("catalog/countries.json") == "egypt\n\n\n\n\n\noman\nsudan\n"
    assert world.on() == "v2" and not world.issues


def test_a_rewritten_readme_and_deleted_files_do_not_hold_the_update_back(world):
    world.edit({"README.md": "my job search\n", "docs/setup.txt": None})
    world.publish("v2", {"README.md": "jobsieve 2\n", "docs/setup.txt": "setup 2\n", "jobsieve/run.py": "v2\n"}, day=5)
    assert world.weekly() == 0
    assert world.text("jobsieve/run.py") == "v2\n" and not world.issues
    assert world.text("README.md") == "my job search\n" and world.text("docs/setup.txt") is None


def test_a_release_that_does_not_accept_the_profile_is_not_installed(world):
    world.monkeypatch.setattr(update, "profile_problem", lambda root: "[ERROR] stack: 'dotnet' is not supported")
    world.publish("v2", {"jobsieve/run.py": "v2\n", "jobsieve/new.py": "new\n"}, day=5)
    assert world.weekly() == 0 and world.weekly() == 0
    assert world.commits()[0] == "mine" and world.text("jobsieve/run.py") == FIRST["jobsieve/run.py"]
    [issue] = world.issues
    assert issue["title"].endswith("it does not accept your profile.yml") and "'dotnet' is not supported" in issue["body"]


# ------------------------------------------------------------------ going back

def test_going_back_stays_until_the_next_release(world):
    world.publish("v2", {"jobsieve/run.py": "broken\n"}, day=5)
    world.weekly()
    assert world.update("--release", "v1") == 0
    assert world.text("jobsieve/run.py") == FIRST["jobsieve/run.py"] and world.on() == "v1"
    world.weekly()  # would bring v2 back
    assert world.on() == "v1"
    world.publish("v3", {"jobsieve/run.py": "fixed\n"}, day=6)
    world.weekly()
    assert world.on() == "v3" and world.text("jobsieve/run.py") == "fixed\n"


@pytest.mark.parametrize("undo", ["revert", "button"])
def test_the_button_installs_again_what_the_weekly_run_leaves_out(world, undo):
    world.publish("v2", {"jobsieve/run.py": "v2\n"}, day=5)
    world.weekly()
    if undo == "revert":
        world.copy("revert", "--no-edit", "HEAD", day=6)
        world.copy("push", "--quiet", "origin", "main")
    else:
        world.update("--release", "v1")
    world.weekly()
    assert world.text("jobsieve/run.py") == FIRST["jobsieve/run.py"]
    world.update()
    assert world.text("jobsieve/run.py") == "v2\n" and world.on() == "v2"


def test_a_release_name_that_does_not_exist_fails_the_run(world, capsys):
    assert world.update("--release", "v9") == 1
    assert "::error::kandeel11/jobsieve has no release named v9" in capsys.readouterr().out


# ------------------------------------------------------------------ workflow files

HUNT_2 = FIRST[HUNT].replace("GMAIL: x\n", "GMAIL: x\n      SLACK: x\n")
HUNT_3 = HUNT_2 + "      TEAMS: x\n"


def pasted(issue):
    """The text an issue asks the owner to paste."""
    [text] = re.findall(r"````yaml\n(.*?)\n````", issue["body"], re.S)
    return text + "\n"


def test_a_workflow_file_is_never_in_the_commit_and_the_owner_is_told_once(world):
    # GitHub refuses the whole push when a workflow's own token changes one of these files.
    world.publish("v2", {HUNT: HUNT_2, "jobsieve/run.py": "v2\n"}, day=5)
    assert world.weekly() == 0 and world.weekly() == 0
    assert world.text(HUNT) == FIRST[HUNT] and world.text("jobsieve/run.py") == "v2\n"
    assert not world.github("log", "--format=%s", "main", "--", ".github/workflows").count("update")
    [issue] = world.issues
    assert issue["title"] == "jobsieve v2: change its workflow files by hand"
    assert f"https://github.com/{COPY}/edit/main/{HUNT}" in issue["body"]
    assert pasted(issue) == HUNT_2


def test_the_text_to_paste_keeps_the_owners_hours(world):
    mine = FIRST[HUNT].replace("17 5", "0 9")
    world.edit({HUNT: mine})
    world.publish("v2", {HUNT: HUNT_2}, day=5)
    world.weekly()
    assert pasted(world.issues[0]) == HUNT_2.replace("17 5", "0 9")
    world.edit({HUNT: pasted(world.issues.pop())})
    world.weekly()
    assert not world.issues


def test_a_workflow_change_that_was_skipped_comes_with_the_next_one(world):
    world.publish("v2", {HUNT: HUNT_2}, day=5)
    world.weekly()
    world.publish("v3", {HUNT: HUNT_3}, day=6)
    world.weekly()
    assert [issue["title"].split(":")[0] for issue in world.issues] == ["jobsieve v2", "jobsieve v3"]
    assert pasted(world.issues[1]) == HUNT_3


def test_a_workflow_the_owner_changed_on_the_same_lines_comes_with_a_warning(world):
    world.edit({HUNT: FIRST[HUNT].replace("GMAIL: x", "GMAIL: mine")})
    world.publish("v2", {HUNT: HUNT_2.replace("GMAIL: x", "GMAIL: y")}, day=5)
    world.weekly()
    assert "add them again" in world.issues[0]["body"]
    assert pasted(world.issues[0]) == HUNT_2.replace("GMAIL: x", "GMAIL: y")


def test_a_new_workflow_is_offered_and_one_the_owner_deleted_is_not(world):
    world.edit({".github/workflows/update.yml": None})
    world.publish("v2", {".github/workflows/update.yml": "update 2\n", ".github/workflows/pages.yml": "pages 2\n",
                         ".github/workflows/clean.yml": "clean\n"}, day=5)
    world.weekly()
    [issue] = world.issues
    assert re.findall(r"^### `(.*)`$", issue["body"], re.M) == [".github/workflows/clean.yml"]
    assert f"https://github.com/{COPY}/new/main?filename=.github/workflows/clean.yml" in issue["body"]


def test_an_issue_that_cannot_be_opened_does_not_fail_the_update(world, capsys):
    def no_issues(method, path, token, body=None):
        if "/issues" in path:
            raise urllib.error.HTTPError(path, 410, "Issues are disabled", {}, io.BytesIO())
        return world.api(method, path, token, body)

    world.monkeypatch.setattr(update, "api", no_issues)
    world.publish("v2", {HUNT: HUNT_2}, day=5)
    assert world.weekly() == 0
    assert world.on() == "v2" and "SLACK: x" in capsys.readouterr().out


# ------------------------------------------------------------------ where it must not run

def test_a_checkout_without_history_is_refused(world, tmp_path, capsys):
    # The first commit would be a recent one, and the owner's edits would pass for the template's.
    world.publish("v2", {"jobsieve/run.py": "v2\n"}, day=5)
    (tmp_path / "shallow").mkdir()
    Git(tmp_path / "shallow")("clone", "--quiet", "--depth=1", world.github.root.as_uri(), ".")
    world.monkeypatch.chdir(tmp_path / "shallow")
    assert update.main([]) == 1
    assert "fetch-depth: 0" in capsys.readouterr().out


def test_nothing_happens_in_the_template_or_outside_github(world, monkeypatch):
    monkeypatch.setattr(update, "update", lambda *a, **k: pytest.fail("it ran"))
    monkeypatch.setenv("GITHUB_REPOSITORY", "Kandeel11/jobsieve")
    assert update.main([]) == 0
    monkeypatch.delenv("GITHUB_REPOSITORY")
    assert update.main([]) == 2


def test_the_token_goes_in_a_header(monkeypatch):
    sent = []

    def urlopen(request, timeout):
        sent.append(request)
        return io.BytesIO(json.dumps({"tag_name": "v2", "html_url": "https://example.com"}).encode())

    monkeypatch.setattr(update.urllib.request, "urlopen", urlopen)
    assert update.find_release("", "FAKE").tag == "v2"
    assert sent[0].full_url == "https://api.github.com/repos/kandeel11/jobsieve/releases/latest"
    assert sent[0].get_header("Authorization") == "Bearer FAKE"


# ------------------------------------------------------------------ this repository's own files

def test_check_accepts_the_example_profile_and_refuses_a_wrong_one(tmp_path, capsys):
    assert run.main(["--check", "--profile", str(ROOT / "profile.example.yml")]) == 0
    (tmp_path / "profile.yml").write_text("stack: cobol\nhome_country: EG\n", encoding="utf-8")
    assert run.main(["--check", "--profile", str(tmp_path / "profile.yml")]) == 2
    assert "'cobol' is not supported" in capsys.readouterr().out


def _load(path):
    return yaml.safe_load((ROOT / path).read_text(encoding="utf-8"))


@pytest.mark.parametrize("workflow, job, action", [("jobsieve.yml", "hunt", "hunt"), ("update.yml", "update", "update")])
def test_the_workflows_pass_only_what_their_action_takes(workflow, job, action):
    steps = _load(f".github/workflows/{workflow}")["jobs"][job]["steps"]
    [step] = [step for step in steps if step.get("uses", "").startswith("./")]
    assert step["uses"] == f"./.github/actions/{action}"
    inputs = _load(f".github/actions/{action}/action.yml")["inputs"]
    assert set(step["with"]) <= set(inputs)
    # A copy's workflow file is older than its actions: what it does not pass must be optional.
    assert all("default" in spec and not spec.get("required") for spec in inputs.values())


def test_every_secret_the_hunter_needs_reaches_it():
    action = _load(".github/actions/hunt/action.yml")
    [hunt] = [step for step in action["runs"]["steps"] if step.get("id") == "hunt"]
    needed = {name for pairs in REQUIRED.values() for name, _ in pairs} | {"RECIPIENT_EMAIL", "JSEARCH_RAPIDAPI_KEY"}
    assert set(hunt["env"]) == needed
    assert hunt["env"] == {name: f"${{{{ inputs.{name} }}}}" for name in needed}


def test_the_update_never_sees_the_owners_secrets():
    for path in (".github/workflows/update.yml", ".github/actions/update/action.yml"):
        assert "secrets." not in (ROOT / path).read_text(encoding="utf-8")


def test_the_files_a_run_needs_are_the_ones_named():
    for path in update.NEEDED:
        assert (ROOT / path).exists()
