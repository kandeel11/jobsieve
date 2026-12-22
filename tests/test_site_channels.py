"""The setup page's channel choice: site/channels.js is run with node, and the page's texts and
steps are checked against what the hunter reads."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from jobsieve import notify
from jobsieve.profile import CHANNELS
from tests.helpers import make_profile

SITE = Path(__file__).resolve().parent.parent / "site"
NODE = shutil.which("node")
# Made up, in the shape @BotFather gives, and put together here so that no secret scanner
# takes it for a real one.
TOKEN = "1234567890:" + "FAKE-token_" * 3 + "xy"

needs_node = pytest.mark.skipif(NODE is None, reason="node is not installed")


def module(call: str):
    script = (f"import * as m from {json.dumps((SITE / 'channels.js').as_uri())};"
              f"console.log(JSON.stringify({call}));")
    out = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True, text=True,
                         check=True, encoding="utf-8")
    return json.loads(out.stdout)


def _message(chat, key="message"):
    return {"update_id": 1, key: {"message_id": 1, "chat": chat, "text": "/start"}}


SARA = {"id": 987654321, "type": "private", "first_name": "Sara", "last_name": "Ali"}
TEAM = {"id": -1001234567890, "type": "supergroup", "title": "Job alerts"}


@needs_node
def test_the_page_and_the_hunter_know_the_same_channels_and_secrets():
    assert module("m.CHANNELS") == list(CHANNELS)
    assert module("m.SECRETS") == {channel: [name for name, _ in pairs] for channel, pairs in notify.REQUIRED.items()}


@needs_node
@pytest.mark.parametrize("picked, line", [
    (["email"], "notify: [email]"),
    (["discord", "email"], "notify: [email, discord]"),           # always in the same order
    (["telegram", "discord", "email"], "notify: [email, telegram, discord]"),
    ([], "notify: [email]"),                                     # never an empty list
    (["whatsapp"], "notify: [email]"),
])
def test_the_profile_line_is_one_the_hunter_accepts(picked, line):
    assert module(f"m.notifyLine(new Set({json.dumps(picked)}))") == line
    channels = re.fullmatch(r"notify: \[(.*)\]", line).group(1).split(", ")
    assert make_profile(notify=channels).notify == channels


@needs_node
@pytest.mark.parametrize("token, ok", [
    (TOKEN, True),
    (f"  {TOKEN}\n", True),
    ("1234567890", False),
    ("1234567890:short", False),
    ("github_pat_11ABCDEFG0123456789_abcdefghijklmnopqrstuvwxyz", False),
    ("https://discord.com/api/webhooks/123/abc", False),
    ("", False),
])
def test_looks_like_a_bot_token(token, ok):
    assert module(f"m.looksLikeBotToken({json.dumps(token)})") is ok


@needs_node
def test_the_token_is_sent_to_telegram_and_nowhere_else():
    url = module(f"m.updatesUrl({json.dumps(' ' + TOKEN + ' ')})")
    assert url == f"https://api.telegram.org/bot{TOKEN}/getUpdates"


@needs_node
def test_your_own_chat_comes_first_and_each_chat_once():
    updates = [_message(TEAM), _message(SARA), _message(SARA, "edited_message"),
               _message({"id": -100555, "type": "channel", "title": "News"}, "channel_post"),
               {"update_id": 9, "my_chat_member": {"chat": {"id": 42, "type": "private", "username": "omar"}}},
               {"update_id": 10, "poll": {"id": "1"}}]
    assert module(f"m.chatsFrom({json.dumps(updates)})") == [
        {"id": "987654321", "name": "Sara Ali", "kind": "private"},
        {"id": "42", "name": "omar", "kind": "private"},
        {"id": "-1001234567890", "name": "Job alerts", "kind": "supergroup"},
        {"id": "-100555", "name": "News", "kind": "channel"},
    ]


@needs_node
@pytest.mark.parametrize("status, body, kind", [
    (200, {"ok": True, "result": [_message(SARA)]}, "ok"),
    (200, {"ok": True, "result": []}, "none"),                                   # Start not pressed yet
    (401, {"ok": False, "error_code": 401, "description": "Unauthorized"}, "token"),
    (404, {"ok": False, "error_code": 404, "description": "Not Found"}, "token"),
    (409, {"ok": False, "error_code": 409, "description": "Conflict: can't use getUpdates method while webhook is active"}, "taken"),
    (502, None, "failed"),
    (200, {"ok": False}, "failed"),
    (200, {"ok": True, "result": "not a list"}, "none"),
])
def test_what_telegrams_answer_means(status, body, kind):
    answer = module(f"m.readUpdates({status}, {json.dumps(body)})")
    assert answer["kind"] == kind
    assert (answer["chats"] == [{"id": "987654321", "name": "Sara Ali", "kind": "private"}]) is (kind == "ok")


def test_the_page_has_steps_and_secret_names_for_every_channel():
    page = (SITE / "index.html").read_text(encoding="utf-8")
    for channel, pairs in notify.REQUIRED.items():
        assert f'id="{channel}Setup"' in page
        for name, _ in pairs:
            assert f'data-copy="{name}"' in page
    # One "Add a secret" button under each channel's steps, and one for Google Jobs.
    assert page.count('class="button needs-repo secrets-link"') == len(notify.REQUIRED) + 1


def test_the_bot_token_field_is_hidden_and_never_saved():
    page = (SITE / "index.html").read_text(encoding="utf-8")
    assert re.search(r'<input type="password" id="tgToken"[^>]*autocomplete="off"', page)
    script = (SITE / "app.js").read_text(encoding="utf-8")
    saved = re.search(r"const SAVED = \[(.*?)\];", script, re.S).group(1)
    assert "botToken" not in saved and "chats" not in saved
    # The page asks for three things: its lists, the Apps Script, and Telegram with the token.
    assert sorted(set(re.findall(r"\bfetch\(([^,)]+)", script))) == ['"apps_script.gs"', "base + name", "updatesUrl(token"]


def test_every_text_the_page_asks_for_exists_in_both_languages():
    page = (SITE / "index.html").read_text(encoding="utf-8")
    script = (SITE / "app.js").read_text(encoding="utf-8")
    english, arabic = script.split("\n  ar: {", 1)
    arabic = arabic.split("\n};", 1)[0]
    asked = set(re.findall(r'data-i18n(?:-label)?="(\w+)"', page)) | set(re.findall(r'\bt\("(\w+)"\)', script))
    for key in sorted(asked):
        assert re.search(rf"^    {key}: ", english, re.M), f"{key} has no English text"
        assert re.search(rf"^    {key}: ", arabic, re.M), f"{key} has no Arabic text"
