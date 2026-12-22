"""What a shared link shows, and the forms for a report."""

import struct
from html.parser import HTMLParser
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
FORMS = sorted((ROOT / ".github" / "ISSUE_TEMPLATE").glob("*.yml"))


class _Meta(HTMLParser):
    def __init__(self):
        super().__init__()
        self.found = {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "meta" and (attrs.get("property") or attrs.get("name")):
            self.found[attrs.get("property") or attrs["name"]] = attrs.get("content")


def test_a_shared_link_to_the_setup_page_has_a_title_a_text_and_a_picture():
    page = _Meta()
    page.feed((ROOT / "site" / "index.html").read_text(encoding="utf-8"))
    assert page.found["og:title"] and page.found["og:description"] and page.found["og:image:alt"]
    assert page.found["twitter:card"] == "summary_large_image"
    # The whole address, of a file the Pages workflow publishes, in the size the page gives.
    address = page.found["og:image"]
    assert address.startswith(page.found["og:url"])
    picture = (ROOT / "site" / address[len(page.found["og:url"]):]).read_bytes()
    assert picture[:8] == b"\x89PNG\r\n\x1a\n"
    size = struct.unpack(">II", picture[16:24])
    assert size == (int(page.found["og:image:width"]), int(page.found["og:image:height"]))


@pytest.mark.parametrize("path", FORMS, ids=lambda path: path.stem)
def test_a_report_form_is_one_github_accepts_and_warns_that_it_is_public(path):
    form = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert form["name"] and form["description"]
    fields = [part for part in form["body"] if part["type"] != "markdown"]
    assert {part["type"] for part in fields} <= {"input", "textarea", "dropdown", "checkboxes"}
    ids = [part["id"] for part in fields]
    assert len(set(ids)) == len(ids)
    assert all(part["attributes"]["label"] for part in fields)
    assert "Issues are public" in form["body"][0]["attributes"]["value"]


def test_there_is_a_form_for_a_job_and_one_for_a_problem():
    assert [path.stem for path in FORMS] == ["job", "problem"]
