"""One job listed again under another title or company name.

sieve.make_job_signature knows a repost only when company and title are written the same.
In the first weeks of real runs one job (an "Application Developer" in Dubai, on Talent.com)
was emailed six times in five days: under four company names, the group's and its legal
entities', and twice retitled "Full-Stack Application Developer | C# & Angular".

Two listings are one job when their titles name the same level, one title holds every word of
the other ("Application Developer" inside the retitled one), and either
- the company is the same, or one name is the longer form of the other; or
- their descriptions are almost the same text, whatever the company is called.

Listings are followed in chains: A is B under another company name, B is C under another
title, so A, B and C are one job. A new listing is compared with the jobs that were sent and
with the listings already found to repeat them, never with a listing the sieve refused.
"""

import datetime
import re
import zlib
from typing import Any, Dict, FrozenSet, List, Optional, Tuple

from jobsieve.sieve import company_words

# Words that set the level of a job: "Software Engineer I" and "II" are two jobs, and so are
# ".NET Developer" and "Junior .NET Developer", even with the same text (one company's two
# levels shared 0.88 of their wording, 2026-12-09).
_LEVELS = frozenset({
    "junior", "jr", "intern", "internship", "trainee", "graduate", "grad", "fresh", "fresher", "entry",
    "early", "associate", "mid", "middle", "senior", "sr", "lead", "principal", "staff", "head",
    "i", "ii", "iii", "iv", "1", "2", "3", "4", "l1", "l2", "l3", "l4",
})
# Some ads write the Roman numeral with the letter l: "Software Engineer ll - Backend".
_ROMAN = {"l": "i", "ll": "ii", "lll": "iii"}
# "(m/w/d)", "(w/m/div.)", "(all genders)": who may apply, by law anyone. The German and the
# English listing of one job write it differently.
_GENDER_MARK = re.compile(
    r"[(\[]\s*(?:all genders?|gn|[mwfdxhi](?:\s*[/|,*]\s*(?:[mwfdxi]|div|gn)\.?){1,3})\s*[)\]]"
    r"|\b[mwf]\s*/\s*[mwf]\s*/\s*(?:[dxi]|div)\b\.?", re.IGNORECASE)
_SPELLINGS = (("fullstack", "full stack"), ("frontend", "front end"), ("backend", "back end"), ("dotnet", "net"))

# Names that are not a company: some boards list many employers as "Confidential".
_NO_NAME = frozenset({"confidential", "confidentialcompany", "company", "undisclosed", "private", "anonymous", "na"})
# A first word that many unrelated companies share says nothing alone.
_COMMON_FIRST_WORDS = frozenset({
    "the", "united", "national", "international", "global", "world", "universal", "general", "first",
    "new", "advanced", "smart", "digital", "tech", "soft", "software", "group", "bank", "ministry",
    "royal", "golden", "future", "modern", "city", "state", "federal", "central", "north", "south",
    "east", "west", "middle", "american", "british", "european", "euro", "asia", "asian", "african",
    "pacific", "arab", "arabian", "gulf", "saudi", "egypt", "egyptian", "emirates", "dubai", "abu",
    "german", "french", "indian", "canadian", "turkish", "nordic", "swiss",
})

# Sent jobs older than this are not compared: after a month, a similar listing is a new opening.
COMPARE_DAYS = 30

SKETCH_SIZE = 32          # shingles kept per description
_SHINGLE_WORDS = 4
_MIN_WORDS = 40           # shorter than this, a text is too thin to compare
SAME_TEXT = 0.8           # one job under two company names: 0.94. Two unrelated jobs: under 0.2.


def title_words(title: str) -> FrozenSet[str]:
    """The words of a title without its gender mark, with the usual spellings read alike
    (Fullstack / Full-Stack, .Net / .NET)."""
    text = _GENDER_MARK.sub(" ", title).lower()
    for written, read_as in _SPELLINGS:
        text = text.replace(written, read_as)
    words = re.findall(r"[a-z0-9#+؀-ۿ]+", text)
    return frozenset(_ROMAN.get(word, word) for word in words)


def _same_company(a: str, b: str) -> bool:
    """The same name, or one the longer form of the other ("Acme", "Acme Healthcare")."""
    words_a, words_b = company_words(a), company_words(b)
    if not words_a or not words_b or "".join(words_a) in _NO_NAME or "".join(words_b) in _NO_NAME:
        return False
    if words_a == words_b:
        return True
    short, long = sorted((words_a, words_b), key=len)
    if long[:len(short)] != short:
        return False
    return len(short) >= 2 or (len(short[0]) >= 3 and short[0] not in _COMMON_FIRST_WORDS)


def sketch(description: str) -> str:
    """A small fingerprint of a description: the lowest hashes of its four-word runs, as hex.
    Two texts share about as much of their sketches as they share of their wording."""
    words = re.findall(r"[a-z0-9#+؀-ۿ]+", (description or "").lower())
    if len(words) < _MIN_WORDS:
        return ""
    runs = {zlib.crc32(" ".join(words[i:i + _SHINGLE_WORDS]).encode("utf-8"))
            for i in range(len(words) - _SHINGLE_WORDS + 1)}
    return "".join(f"{value:08x}" for value in sorted(runs)[:SKETCH_SIZE])


def similarity(sketch_a: str, sketch_b: str) -> float:
    """How much of their wording two descriptions share, 0 to 1, from their sketches."""
    if not sketch_a or not sketch_b:
        return 0.0
    a = {sketch_a[i:i + 8] for i in range(0, len(sketch_a), 8)}
    b = {sketch_b[i:i + 8] for i in range(0, len(sketch_b), 8)}
    lowest = sorted(a | b)[:min(SKETCH_SIZE, len(a), len(b))]
    return sum(1 for value in lowest if value in a and value in b) / len(lowest)


def same_job(a: Dict[str, Any], b: Dict[str, Any]) -> str:
    """Why two listings are one job, or "" when they are not. Each has "title", "company" and
    may have "sketch"."""
    words_a, words_b = title_words(a["title"]), title_words(b["title"])
    if words_a & _LEVELS != words_b & _LEVELS:
        return ""
    # A company's shared boilerplate makes two roles read alike, so the titles must fit as well.
    if min(len(words_a), len(words_b)) < 2 or not (words_a <= words_b or words_b <= words_a):
        return ""
    if _same_company(a["company"], b["company"]):
        return "same company"
    if similarity(a.get("sketch", ""), b.get("sketch", "")) >= SAME_TEXT:
        return "same description"
    return ""


def describe(repeat: Tuple[Dict[str, Any], str]) -> str:
    """For the log: what a listing repeats and why."""
    other, reason = repeat
    return f"{reason} as \"{other['title']}\" @ {other['company']}"


def find_same(job: Dict[str, Any], known: List[Dict[str, Any]]) -> Optional[Tuple[Dict[str, Any], str]]:
    """The first known job that `job` repeats, with the reason."""
    for other in known:
        reason = same_job(job, other)
        if reason:
            return other, reason
    return None


Repeat = Tuple[Dict[str, Any], Dict[str, Any], str]


def split_repeats(matched: List[Dict[str, Any]],
                  known: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Repeat]]:
    """Of the jobs that passed the filter in one run: those to send, and those that repeat a
    job already sent or a better listing of this run, each with what it repeats and why.

    Of several new listings of one job, the one with the highest score is sent.
    """
    items = list(known) + list(matched)
    first_new = len(known)
    group = list(range(len(items)))
    linked: Dict[Tuple[int, int], str] = {}

    def root(i: int) -> int:
        while group[i] != i:
            group[i] = group[group[i]]
            i = group[i]
        return i

    for i in range(first_new, len(items)):
        for j in range(i):
            reason = same_job(items[i], items[j])
            if reason:
                linked[(i, j)] = reason
                group[root(i)] = root(j)

    members: Dict[int, List[int]] = {}
    for i in range(len(items)):
        members.setdefault(root(i), []).append(i)

    send: List[int] = []
    repeats: List[Repeat] = []
    for indexes in members.values():
        new = [i for i in indexes if i >= first_new]
        old = [i for i in indexes if i < first_new]
        if not new:
            continue
        if old:
            kept: List[int] = old
        else:
            kept = [max(new, key=lambda i: (items[i].get("match_score", 0), -i))]
            send += kept
        for i in new:
            if i in kept:
                continue
            direct = [k for k in kept if (max(i, k), min(i, k)) in linked]
            other = direct[0] if direct else kept[0]
            reason = linked.get((max(i, other), min(i, other)), "same job through another listing")
            repeats.append((items[i], items[other], reason))
    return [items[i] for i in sorted(send)], repeats


def recent_jobs(seen_ids: Dict[str, Any], now: datetime.datetime,
                days: int = COMPARE_DAYS) -> List[Dict[str, Any]]:
    """Sent jobs young enough to compare with. After that, a similar title is a new opening."""
    cutoff = (now - datetime.timedelta(days=days)).isoformat()
    return [{"title": entry.get("title", ""), "company": entry.get("company", ""),
             "sketch": entry.get("sketch", ""), "seen_at": entry["seen_at"]}
            for entry in seen_ids.values() if entry.get("seen_at", "") >= cutoff]
