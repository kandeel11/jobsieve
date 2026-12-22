"""Bring a copy of the template up to the template's latest release.

A repository made with "Use this template" has no link to the template: it starts with one
commit of its own, so a fix made in the template never reaches it. The "Update jobsieve"
workflow runs this module in the copy, once a week and when its owner presses the button. It
takes the latest release, not the last commit on main, so a fix reaches the copies once a
release is published with it.

What the release changed is merged into the copy as one commit. profile.yml and data/ are the
owner's and are left alone, and so are the owner's own edits, unless they clash with the release:
then nothing is installed and an issue in the copy says which files clash.

GitHub refuses a push from a workflow's own token that changes a file in .github/workflows. So
those files are left alone too, and an issue asks the owner to change them by hand. That is why
the steps live in .github/actions, which a release can change. A release must keep working with
the workflow files of older copies: same action paths, and nothing new that is required.

Only the standard library is used: this runs before anything is installed.
"""

import argparse
import difflib
import json
import os
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

TEMPLATE = "kandeel11/jobsieve"
TEMPLATE_URL = f"https://github.com/{TEMPLATE}.git"
API = "https://api.github.com"

# Written in the copy by each update: the release it is on, and that release's commit.
RELEASE_FILE = ".jobsieve-release"
WORKFLOWS = ".github/workflows"
# Never changed by an update.
KEPT = ("profile.yml", "data", WORKFLOWS, RELEASE_FILE)
# What a run needs. A clash in any other file (a README the owner rewrote) keeps the owner's
# version and does not hold the update back.
NEEDED = ("jobsieve/", "catalog/", ".github/actions/", "requirements.txt")
# Does nothing in a copy, so its owner is not asked to change it.
TEMPLATE_ONLY = f"{WORKFLOWS}/pages.yml"

# Where the template's branch and tags are fetched to, away from the copy's own.
MAIN_REF = "refs/jobsieve/main"
TAGS_REF = "refs/jobsieve/tags"

BOT = {"NAME": "github-actions[bot]", "EMAIL": "github-actions[bot]@users.noreply.github.com"}


class UpdateError(RuntimeError):
    """The update cannot go on, for a reason its owner has to see: the run fails."""


@dataclass
class Release:
    tag: str
    url: str


@dataclass
class Base:
    """The version of the template that the copy has now."""
    commit: str
    tag: str = ""  # empty until the first update: the commit is then the copy's first one

    @property
    def name(self) -> str:
        return self.tag or "the version your copy started with"


@dataclass
class WorkflowChange:
    path: str
    text: str
    is_new: bool = False
    clashes: bool = False


class Repo:
    """git, in one folder."""

    def __init__(self, root: Path):
        self.root = root
        self.env = {**os.environ, "LC_ALL": "C"}
        for who in ("AUTHOR", "COMMITTER"):
            self.env.update({f"GIT_{who}_{key}": value for key, value in BOT.items()})

    def run(self, *args: str, stdin: Optional[str] = None, index: Optional[str] = None) -> subprocess.CompletedProcess:
        env = {**self.env, "GIT_INDEX_FILE": index} if index else self.env
        return subprocess.run(["git", *args], cwd=self.root, env=env, input=stdin, capture_output=True,
                              text=True, encoding="utf-8", errors="replace")

    def git(self, *args: str, **kwargs: Any) -> str:
        done = self.run(*args, **kwargs)
        if done.returncode:
            raise UpdateError(f"git {args[0]} failed: {(done.stderr or done.stdout).strip()}")
        return done.stdout

    def commit(self, ref: str) -> str:
        """The commit a ref names, or an empty string."""
        return self.run("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}").stdout.strip()

    def text(self, commit: str, path: str) -> Optional[str]:
        done = self.run("show", f"{commit}:{path}")
        return None if done.returncode else done.stdout

    def files(self, commit: str, folder: str) -> Set[str]:
        return {name for name in self.git("ls-tree", "-r", "-z", "--name-only", commit, "--", folder).split("\0") if name}

    def time(self, commit: str) -> int:
        return int(self.git("show", "--no-patch", "--format=%ct", commit))


# ------------------------------------------------------------------ GitHub

def api(method: str, path: str, token: str, body: Optional[Dict[str, Any]] = None) -> Any:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "jobsieve"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(API + path, method=method, headers=headers, data=data)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def find_release(tag: str, token: str) -> Optional[Release]:
    """The release named `tag`, or the latest one (GitHub leaves out drafts and pre-releases).
    None when the template has no release yet."""
    where = f"tags/{urllib.parse.quote(tag, safe='')}" if tag else "latest"
    try:
        found = api("GET", f"/repos/{TEMPLATE}/releases/{where}", token)
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            raise UpdateError(f"GitHub did not give the release: HTTP {exc.code}") from None
        if tag:
            raise UpdateError(f"{TEMPLATE} has no release named {tag}. "
                              f"The names are at https://github.com/{TEMPLATE}/releases") from None
        return None
    except urllib.error.URLError as exc:
        raise UpdateError(f"GitHub could not be reached: {exc.reason}") from None
    return Release(found["tag_name"], found["html_url"])


def tell_owner(repository: str, token: str, title: str, body: str) -> None:
    """Open an issue in the copy, once: GitHub emails it to the owner, which a green run's log
    is not. An issue that was closed is not opened again. No failure here ends the run."""
    print(f"::warning::{title}")
    try:
        issues = api("GET", f"/repos/{repository}/issues?state=all&per_page=100&creator=github-actions%5Bbot%5D", token)
        if any(issue["title"] == title for issue in issues):
            return
        api("POST", f"/repos/{repository}/issues", token, {"title": title, "body": body})
    except (urllib.error.URLError, ValueError) as exc:
        print(f"[WARN] The issue could not be opened ({exc}). It would have said:\n\n{body}")


# ------------------------------------------------------------------ what the copy has

def installed(repo: Repo) -> Base:
    saved = (repo.text("HEAD", RELEASE_FILE) or "").split()
    if len(saved) == 2:
        if not repo.commit(saved[1]):
            raise UpdateError(f"{RELEASE_FILE} names {saved[0]} at {saved[1]}, which {TEMPLATE} does not have.")
        return Base(commit=saved[1], tag=saved[0])
    if repo.git("rev-parse", "--is-shallow-repository").strip() == "true":
        raise UpdateError("the checkout has no history. Set fetch-depth: 0 in the Update jobsieve workflow.")
    # The files as they came from the template: "Use this template" makes them the first commit.
    return Base(commit=repo.git("rev-list", "--max-parents=0", "--first-parent", "HEAD").split()[-1])


def update_subject(tag: str) -> str:
    return f"chore: update jobsieve to {tag}"


def reason_to_wait(repo: Repo, base: Base, release: Release, target: str, scheduled: bool) -> Optional[str]:
    """Why the latest release is not installed now, or None."""
    if base.tag:
        newer = repo.run("merge-base", "--is-ancestor", target, base.commit).returncode != 0
    else:
        # A copy takes the template's main branch as it is that day, so one made after the
        # release has it already, and maybe later work too. Installing would take that away.
        newer = repo.time(target) > repo.time(base.commit)
    if not newer:
        return f"Your copy already has everything in {release.tag}, the latest release."
    if scheduled and update_subject(release.tag) in repo.git("log", "--format=%s", "HEAD").splitlines():
        return (f"{release.tag} was installed before and you went back from it, so the weekly update leaves it out. "
                f"Press Run workflow to install it again, or wait for the next release.")
    return None


# ------------------------------------------------------------------ installing

def is_kept(path: str) -> bool:
    return any(path == kept or path.startswith(f"{kept}/") for kept in KEPT)


def release_as_change(repo: Repo, base: Base, target: str) -> str:
    """A commit on top of `base` that turns it into the release, KEPT paths aside. Picking it
    onto the copy is a three-way merge: the owner's edits are what differs from `base`."""
    def entries(commit: str) -> List[str]:
        return [entry for entry in repo.git("ls-tree", "-r", "-z", commit).split("\0") if entry]

    def path_of(entry: str) -> str:
        return entry.split("\t", 1)[1]

    wanted = [entry for entry in entries(target) if not is_kept(path_of(entry))]
    wanted += [entry for entry in entries(base.commit) if is_kept(path_of(entry))]
    with tempfile.TemporaryDirectory() as folder:
        index = str(Path(folder) / "index")
        repo.git("read-tree", "--empty", index=index)
        repo.git("update-index", "-z", "--index-info", stdin="".join(f"{entry}\0" for entry in wanted), index=index)
        tree = repo.git("write-tree", index=index).strip()
    return repo.git("commit-tree", tree, "-p", base.commit, "-m", "jobsieve release").strip()


def unmerged(repo: Repo) -> Dict[str, Set[int]]:
    """Path -> which versions of it git holds: 1 before the release, 2 the copy's, 3 the release's."""
    stages: Dict[str, Set[int]] = {}
    for entry in repo.git("ls-files", "--unmerged", "-z").split("\0"):
        if entry:
            info, path = entry.split("\t", 1)
            stages.setdefault(path, set()).add(int(info.split()[2]))
    return stages


def merge_release(repo: Repo, change: str, overwrite: bool) -> List[str]:
    """Merge the release into the working tree. Returns the files that clash with the owner's
    edits; the tree is then back as it was."""
    picked = repo.run("cherry-pick", "--no-commit", *(["-X", "theirs"] if overwrite else []), change)
    stages = unmerged(repo)
    if picked.returncode and not stages:
        raise UpdateError(f"git cherry-pick failed: {picked.stderr.strip()}")

    clashes = []
    for path, have in sorted(stages.items()):
        if overwrite:
            side = "--theirs" if 3 in have else None
        elif have == {1, 3}:
            side = None  # a file the owner deleted stays deleted
        elif not path.startswith(NEEDED):
            side = "--ours" if 2 in have else None
        else:
            clashes.append(path)
            continue
        if side:
            repo.git("checkout", side, "--", path)
            repo.git("add", "--", path)
        else:
            repo.git("rm", "--quiet", "--force", "--", path)
    if clashes:
        repo.git("reset", "--hard", "--quiet", "HEAD")
    return clashes


def profile_problem(root: Path) -> Optional[str]:
    """What the new code says about the owner's profile.yml when it does not accept it."""
    if not (root / "profile.yml").exists():
        return None
    pip = [sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "-r", "requirements.txt"]
    if subprocess.run(pip, cwd=root).returncode:
        raise UpdateError("the release's requirements could not be installed. Nothing was changed.")
    check = subprocess.run([sys.executable, "-m", "jobsieve", "--check"], cwd=root, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    return check.stdout.strip() or "It stopped without a message." if check.returncode else None


def push(repo: Repo, branch: str) -> None:
    for _attempt in range(3):
        pushed = repo.run("push", "--quiet", "origin", f"HEAD:refs/heads/{branch}")
        if not pushed.returncode:
            return
        # A run that saved seen_jobs.json meanwhile. Updates never touch that file.
        repo.git("pull", "--quiet", "--rebase", "origin", branch)
    raise UpdateError(f"the update could not be pushed: {pushed.stderr.strip()}")


# ------------------------------------------------------------------ workflow files

def came_from(repo: Repo, path: str, target: str, text: str) -> str:
    """The template's version of a workflow file that the copy's one was made from: the closest
    one. The owner may have skipped an earlier change, so the installed release does not say."""
    versions = [repo.text(commit, path) for commit in repo.git("log", "--format=%H", target, "--", path).split()]
    lines = text.splitlines()
    return max((version for version in versions if version is not None),
               key=lambda version: difflib.SequenceMatcher(None, lines, version.splitlines(), autojunk=False).ratio())


def merge_text(repo: Repo, mine: str, base: str, theirs: str) -> Optional[str]:
    """None when the two sides changed the same lines."""
    with tempfile.TemporaryDirectory() as folder:
        names = []
        for name, text in (("mine", mine), ("base", base), ("theirs", theirs)):
            path = Path(folder) / name
            path.write_text(text, encoding="utf-8", newline="\n")
            names.append(str(path))
        merged = repo.run("merge-file", "-p", *names)
    return None if merged.returncode else merged.stdout


def workflow_changes(repo: Repo, base: Base, target: str) -> List[WorkflowChange]:
    """The workflow files the owner has to change by hand, each with the text to paste. The
    owner's own changes, such as other hours, are merged into it."""
    changes = []
    for path in sorted(repo.files(target, WORKFLOWS) - {TEMPLATE_ONLY}):
        theirs, mine = repo.text(target, path), repo.text("HEAD", path)
        if mine is None:
            if repo.text(base.commit, path) is None:  # otherwise the owner deleted it
                changes.append(WorkflowChange(path, theirs, is_new=True))
            continue
        merged = merge_text(repo, mine, came_from(repo, path, target, mine), theirs)
        if merged is None:
            changes.append(WorkflowChange(path, theirs, clashes=True))
        elif merged != mine:
            changes.append(WorkflowChange(path, merged))
    return changes


# ------------------------------------------------------------------ messages

def workflow_issue(release: Release, changes: List[WorkflowChange], repository: str, branch: str) -> Dict[str, str]:
    lines = [f"[{release.tag}]({release.url}) is installed, but it also changes the files below, and GitHub does not "
             f"let a workflow change files in `{WORKFLOWS}`. Until you change them, jobsieve runs with the old ones.", ""]
    for change in changes:
        place = f"https://github.com/{repository}"
        if change.is_new:
            step = f"[Create the file]({place}/new/{branch}?filename={change.path}) and paste the text below into it."
        else:
            step = f"[Open the file]({place}/edit/{branch}/{change.path}) and replace everything in it with the text below."
        if change.clashes:
            step += " You changed the same lines yourself, and your changes are **not** in the text: add them again."
        elif not change.is_new:
            step += " It has your own changes to the file, if you made any."
        lines += [f"### `{change.path}`", "", step, "", "````yaml", change.text.rstrip("\n"), "````", ""]
    lines.append("Press **Commit changes** for each file, then close this issue.")
    return {"title": f"jobsieve {release.tag}: change its workflow files by hand", "body": "\n".join(lines)}


def clash_issue(release: Release, base: Base, clashes: List[str], repository: str) -> Dict[str, str]:
    files = "\n".join(f"- `{path}` ([the release's version](https://github.com/{TEMPLATE}/blob/{release.tag}/{path}))"
                      for path in clashes)
    return {"title": f"jobsieve {release.tag} is not installed: it clashes with your changes", "body": (
        f"[{release.tag}]({release.url}) changes lines that you changed too:\n\n{files}\n\n"
        f"Nothing was changed: your copy stays on {base.name} and keeps running.\n\n"
        f"- **To install it**, open [Update jobsieve](https://github.com/{repository}/actions/workflows/update.yml), "
        f"press **Run workflow** and tick **Where my edits clash with the release, take the release's version**. "
        f"Your other edits stay.\n"
        f"- **To keep your version**, do nothing. The next release is tried again.\n")}


def profile_issue(release: Release, base: Base, problem: str) -> Dict[str, str]:
    return {"title": f"jobsieve {release.tag} is not installed: it does not accept your profile.yml", "body": (
        f"[{release.tag}]({release.url}) was tried with your `profile.yml` and stopped:\n\n"
        f"````\n{problem}\n````\n\n"
        f"Nothing was changed: your copy stays on {base.name} and keeps running. Change `profile.yml` as the "
        f"message says, and the next update installs it.\n")}


def say(text: str) -> None:
    """In the log and on the run's page."""
    print(text)
    path = os.getenv("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"{text}\n\n")


# ------------------------------------------------------------------ one update

def update(root: Path, repository: str, branch: str, token: str = "", tag: str = "", overwrite: bool = False,
           scheduled: bool = False) -> None:
    release = find_release(tag, token)
    if release is None:
        return say("jobsieve has no release yet, so there is nothing to install.")

    repo = Repo(root)
    if repo.git("status", "--porcelain", "--untracked-files=no").strip():
        raise UpdateError("the working tree has changes that are not committed.")
    repo.git("fetch", "--quiet", "--no-tags", TEMPLATE_URL,
             f"+refs/heads/main:{MAIN_REF}", f"+refs/tags/*:{TAGS_REF}/*")
    target = repo.commit(f"{TAGS_REF}/{release.tag}")
    if not target:
        raise UpdateError(f"{TEMPLATE} has no tag {release.tag}.")
    base = installed(repo)

    if base.tag == release.tag:
        say(f"Your copy is on {release.tag} already.")
    else:
        # A release asked for by name is installed whatever the copy has: that is the way back.
        wait = None if tag else reason_to_wait(repo, base, release, target, scheduled)
        if wait:
            return say(wait)
        clashes = merge_release(repo, release_as_change(repo, base, target), overwrite)
        if clashes:
            say(f"{release.tag} was not installed: it clashes with your changes in {', '.join(clashes)}.")
            return tell_owner(repository, token, **clash_issue(release, base, clashes, repository))
        problem = profile_problem(root)
        if problem:
            repo.git("reset", "--hard", "--quiet", "HEAD")
            say(f"{release.tag} was not installed: it does not accept your profile.yml.\n\n{problem}")
            return tell_owner(repository, token, **profile_issue(release, base, problem))
        (root / RELEASE_FILE).write_text(f"{release.tag} {target}\n", encoding="utf-8", newline="\n")
        repo.git("add", "--", RELEASE_FILE)
        repo.git("commit", "--quiet", "-m", update_subject(release.tag), "-m", release.url)
        push(repo, branch)
        say(f"Installed [{release.tag}]({release.url}). Before it: {base.name}.")

    changes = workflow_changes(repo, base, target)
    if changes:
        say(f"To change by hand: {', '.join(change.path for change in changes)}. An issue in your repository says how.")
        tell_owner(repository, token, **workflow_issue(release, changes, repository, branch))


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="jobsieve.update", description="Install the template's latest release in this copy. "
                                     "Made for the Update jobsieve workflow.")
    parser.add_argument("--release", default="", help="Install this release instead of the latest, e.g. v1.2.0")
    parser.add_argument("--overwrite", action="store_true", help="Where your edits clash with the release, take the release's version")
    args = parser.parse_args(argv)

    repository, branch = os.getenv("GITHUB_REPOSITORY", ""), os.getenv("GITHUB_REF_NAME", "")
    if not repository or not branch:
        print("[ERROR] This runs in GitHub Actions: open the Actions tab, then Update jobsieve, then Run workflow.")
        return 2
    if repository.lower() == TEMPLATE:
        print("[INFO] This is the template itself: there is nothing to update from.")
        return 0
    try:
        update(Path.cwd(), repository, branch, os.getenv("GITHUB_TOKEN", ""), args.release.strip(), args.overwrite,
               scheduled=os.getenv("GITHUB_EVENT_NAME") == "schedule")
    except UpdateError as exc:
        print(f"::error::{exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
