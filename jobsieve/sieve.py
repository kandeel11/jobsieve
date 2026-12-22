"""The sieve: decides whether a job fits the profile, which group it goes in, and its score.

Pure rules: no network and no files, so every rule here has a test in tests/test_sieve.py.

A job is kept only if it passes four gates, in this order:
  1. title     - not the wrong seniority, not another stack, not written for another market
  2. relevance - a real job for your stack, not one that mentions it once
  3. location  - your country, a country you would move to, or remote and open to you
  4. years     - asks for no more experience than your profile allows

A role (project manager, QA, designer, ...) is judged on its title: the title must name the
role, must not name another industry ("Construction Project Manager"), and the description,
when there is one, must read like a tech job.
"""

import hashlib
import re
from dataclasses import dataclass, field
from typing import Iterable, List, Optional, Tuple

from jobsieve import wordlists
from jobsieve.catalog import Catalog, Country, Stack
from jobsieve.profile import Profile

REGION_HOME = "home"
REGION_REMOTE = "remote"
REGION_RELOCATION = "relocation"
REGION_ORDER = [REGION_HOME, REGION_REMOTE, REGION_RELOCATION]

# A job that got in without naming your stack can never outrank a real one.
STACK_NOT_NAMED_MAX_SCORE = 54


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


# Words a company name may or may not carry from one site to the next.
_COMPANY_SUFFIXES = {
    "fze", "fzco", "fz", "llc", "ltd", "limited", "inc", "corp", "corporation", "gmbh", "ag", "bv", "sa",
    "sae", "spa", "plc", "co", "company", "technologies", "technology", "tech", "group", "holding",
}


def company_words(company: str) -> List[str]:
    """The words of a company name without its trailing legal or generic words."""
    words = re.findall(r"[a-z0-9؀-ۿ]+", company.lower())
    while len(words) > 1 and words[-1] in _COMPANY_SUFFIXES:
        words.pop()
    return words


def _company_key(company: str) -> str:
    """"Smart Hatch Technologies FZE" and "Smart Hatch" give the same key."""
    return "".join(company_words(company))


def make_job_signature(company: str, title: str) -> str:
    """Hash of company + title, so the same job reposted or listed on two sites is sent once."""
    clean_company = _company_key(company)
    clean_title = re.sub(r"[^a-z0-9؀-ۿ]+", "", title.lower())
    return hashlib.sha1(f"{clean_company}|{clean_title}".encode("utf-8")).hexdigest()[:16]


_ARABIC_LETTER = "\u0621-\u064a"
_SCRIPT_CHANGE = re.compile(
    rf"(?<=[{_ARABIC_LETTER}])(?=[A-Za-z0-9])|(?<=[A-Za-z0-9])(?=[{_ARABIC_LETTER}])"
)


def separate_scripts(text: str) -> str:
    """Put a space where Arabic letters touch English ones. Arabic writes "and" as a letter
    stuck to the next word, so "C# وASP.NET Core" hid ASP.NET from every whole-word match."""
    return _SCRIPT_CHANGE.sub(" ", text or "")


def _fold(text: str) -> str:
    """The form listings are matched in."""
    return separate_scripts(text).lower()


def _has_word(text: str, word: str) -> bool:
    """Whole-word match that also works for terms with punctuation, like 'c++' or 'node.js'."""
    return re.search(rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])", text) is not None


def _first_word_hit(text: str, words: Iterable[str]) -> Optional[str]:
    for word in words:
        if _has_word(text, word):
            return word
    return None


def _first_pattern_hit(text: str, patterns: Iterable[str]) -> Optional[str]:
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(0)
    return None


def _unique(items: Iterable[str]) -> List[str]:
    seen, out = set(), []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def _alternation(words: Iterable[str]) -> str:
    return "|".join(re.escape(w) for w in sorted(_unique(words), key=len, reverse=True))


# --------------------------------------------------------------------------- years

_YEARS = r"(?:years?|yrs?)"
_YEARS_PATTERNS = [
    # Ranges come first: once "3-5 years" is read as 3, its "5 years" must not be read again.
    rf"(\d{{1,2}})\s*(?:-|–|—|to)\s*\d{{1,2}}\s*\+?\s*{_YEARS}",                  # 3-5 years, 0 to 2 years
    rf"(\d{{1,2}})\s*\+\s*{_YEARS}",                                            # 5+ years
    rf"(?:minimum|min\.?|at least|more than)\s+(?:of\s+)?(\d{{1,2}})\s*{_YEARS}",  # at least 3 years
    rf"(\d{{1,2}})\s*{_YEARS}['’]?\s+(?:of\s+)?(?:[a-z#+./-]+\s+){{0,4}}?experience",  # 5 years of solid experience
    rf"experience\s*(?:needed|required|level)?\s*[:\-]?\s*(\d{{1,2}})\s*{_YEARS}",  # experience: 3 years
]

# The same in Arabic, where the number may be a word ("خمس سنوات") or part of the word for
# years ("سنتين"), and a range is written "من 5 إلى 10 سنوات".
_ARABIC_NUMBERS = {
    "ثلاث": 3, "أربع": 4, "اربع": 4, "خمس": 5, "ست": 6, "سبع": 7, "ثمان": 8, "ثماني": 8, "تسع": 9, "عشر": 10,
}
_ARABIC_ONE_OR_TWO = {"سنة": 1, "سنه": 1, "عام": 1, "سنتين": 2, "سنتان": 2, "عامين": 2, "عامان": 2}
_AR_COUNT = r"(?:\d{1,2}|(?:" + "|".join(sorted(_ARABIC_NUMBERS, key=len, reverse=True)) + r")[ةه]?)"
_AR_ONE_OR_TWO = r"(?:" + "|".join(sorted(_ARABIC_ONE_OR_TWO, key=len, reverse=True)) + r")\b(?!\s*\d)"
_AR_UNIT = r"(?:سنوات|سنين|سنة|سنه|أعوام|اعوام|عام)\b"
_AR_TO = r"\s*(?:-|–|—|إلى|الى|حتى|أو|او|لـ?)\s*"
_AR_EXPERIENCE = r"(?:ال)?خبر[ةه]"
# Up to a sentence's worth of words; the dot of "ASP.NET" does not end the sentence.
_AR_GAP = r"(?:[^.\d]|\.(?=[a-z])){0,80}?"
_AR_AMOUNT = rf"(?<!\d)({_AR_COUNT})(?:{_AR_TO}{_AR_COUNT})?\s*\+?\s*{_AR_UNIT}"
_AR_SHORT_AMOUNT = rf"\b({_AR_ONE_OR_TWO})"
_YEARS_PATTERNS += [
    # "5 سنوات خبرة" comes before the open-ended one: in "5 سنوات خبرة في C# و 3 سنوات في Angular"
    # the word for experience belongs to the 5.
    rf"{_AR_AMOUNT}\s+(?:من\s+)?{_AR_EXPERIENCE}",                     # 5 سنوات خبرة
    rf"{_AR_EXPERIENCE}\s+(?:عملية\s+)?(?:من\s+)?{_AR_SHORT_AMOUNT}{_AR_TO}{_AR_COUNT}\s*{_AR_UNIT}",  # خبرة من سنة إلى 3 سنوات
    rf"{_AR_EXPERIENCE}{_AR_GAP}{_AR_AMOUNT}",                         # خبرة عملية من 5 إلى 10 سنوات
    rf"سنوات\s+{_AR_EXPERIENCE}[^.\d]{{0,20}}(\d{{1,2}})(?!\d)",       # سنوات الخبرة: 5
    rf"{_AR_EXPERIENCE}\s+(?:عملية\s+)?(?:لا تقل عن\s+|من\s+)?{_AR_SHORT_AMOUNT}",  # خبرة سنتين
    rf"{_AR_SHORT_AMOUNT}\s+(?:من\s+)?{_AR_EXPERIENCE}",              # سنتين خبرة
]


def _years_value(token: str) -> int:
    """The number behind "5", "٥", "خمس", "خمسة" or "سنتين"."""
    if token.isdigit():
        return int(token)
    if token in _ARABIC_ONE_OR_TWO:
        return _ARABIC_ONE_OR_TWO[token]
    return _ARABIC_NUMBERS.get(token) or _ARABIC_NUMBERS[token[:-1]]


# "Over 20 years of experience in the market" describes the company, not the candidate.
_COMPANY_BLURB_AFTER = re.compile(
    r"^\W*(?:of\s+)?(?:experience\s+)?(?:in the (?:market|industry|field|business)|of excellence|serving|delivering|of history)"
)
_COMPANY_BLURB_BEFORE = re.compile(r"(?:we have|we've|we bring|company with|firm with|has been|our team has)\W*(?:over\W*|more than\W*)?$"
                                   r"|(?:لدينا|نمتلك|تمتلك|نملك|شركة ذات)\W*$")


def extract_min_years_required(description: str, junior_title: bool = False) -> Optional[int]:
    """Years of experience the job asks for, or None when it does not say.

    A description often lists several numbers ("5+ years overall, 2+ years of Angular").
    The largest one is the real bar, unless the title itself says junior, where the
    smallest is used ("0-2 years" next to a line about the senior track).
    """
    lowered = description.lower()
    found: List[int] = []
    read: List[Tuple[int, int]] = []  # spans already counted
    for pattern in _YEARS_PATTERNS:
        for match in re.finditer(pattern, lowered):
            if any(match.start() < end and start < match.end() for start, end in read):
                continue
            read.append(match.span())
            years = _years_value(match.group(1))
            if years > 10:  # almost always "20 years in the market"
                continue
            if _COMPANY_BLURB_AFTER.search(lowered[match.end():match.end() + 40]):
                continue
            if _COMPANY_BLURB_BEFORE.search(lowered[max(0, match.start() - 40):match.start()]):
                continue
            found.append(years)
    if not found:
        return None
    return min(found) if junior_title else max(found)


# --------------------------------------------------------------------------- the sieve

_DEVELOPER_TITLE = re.compile(
    r"\b(?:developer|engineer|programmer|programming|software|full[- ]?stack|back[- ]?end|backend|"
    r"front[- ]?end|frontend|mobile|application development|مطور|مبرمج)\b"
)

_FRESH_GRADUATE = re.compile(
    r"\b(?:fresh graduates?|fresh grads?|recent graduates?|new graduates?|graduate (?:development )?program|"
    r"entry[- ]level|no experience (?:required|needed))\b|حديث التخرج|حديثي التخرج"
)

# A role title that says it is tech work by itself: "IT Project Manager", "Scrum Master".
_TECH_TITLE = re.compile(
    r"\b(?:it|ict|software|technical|technology|tech|digital|scrum|agile|web|mobile|apps?|saas|cloud|data|"
    r"platform|product|systems?|e-?commerce|fintech|online)\b"
)

# The job itself is remote. "We make your remote work comfy" or "remote work options" is a benefit.
_REMOTE_JOB = re.compile(
    r"\b(?:fully|100 ?%|completely|entirely) remote\b"
    r"|(?<!not a )\bremote(?:ly)?[- ](?:role|position|job|opportunity|first|based)\b"
    r"|\bwork(?:ing)? (?:fully |entirely )?remotely (?:from|within|across|in)\b")
_ANYWHERE_FOR_A_WHILE = re.compile(wordlists.ANYWHERE_FOR_A_WHILE)
_JUNIOR_TITLE = re.compile(r"\b(?:junior|jr|entry|fresh|fresher|graduate|grad|trainee|intern|internship|associate)\b")

# A stack's names written side by side are one mention: "C#, .NET", "C#/.NET", ".NET Core (C#)".
_SAME_MENTION_GAP = 15
# How far around that mention the other stacks of a list are looked for.
_OTHER_STACK_WINDOW = 150


@dataclass
class Evaluation:
    accepted: bool
    reason: str = "Matched"
    score: int = 0
    region: Optional[str] = None
    min_years: Optional[int] = None
    junior: bool = False
    skills: List[str] = field(default_factory=list)
    # True when the job is an entry-level role at home that does not name your stack.
    stack_not_named: bool = False
    # False when the job was judged without its description: do not cache a rejection then.
    definitive: bool = True


class Sieve:
    """All the rules for one profile, with its word lists and patterns built once."""

    def __init__(self, profile: Profile, catalog: Catalog):
        self.profile = profile
        self.stack = profile.stack
        self.label = profile.stack.label
        self.home = profile.home
        self._skills = [(name, re.compile(pattern)) for name, pattern in self.stack.skills]
        # Your stack or role first, then the ones you also accept. Their families all count
        # when a title names "your" stack; a role's families are read in titles only.
        self._entries: List[Stack] = [self.stack] + [
            catalog.stacks[key] for key in profile.also_accept_stacks if key != self.stack.key]
        self._entry_families = {
            entry.key: [re.compile(pattern) for pattern in entry.families.values()] for entry in self._entries}
        self._context = {
            entry.key: [re.compile(pattern) for pattern in entry.context_patterns] for entry in self._entries}
        self._families = {name: re.compile(pattern) for name, pattern in self.stack.families.items()}

        accepted = {entry.key for entry in self._entries}
        own_words = {w for key in accepted for w in catalog.stacks[key].title_words}
        # A language in a role's title is not another job: "UI Automation Engineer with Python"
        # is still QA. Roles only skip the stacks no catalog entry covers (embedded, COBOL...).
        others = [] if self.stack.is_role else [s for s in catalog.stacks.values() if s.key not in accepted]
        self.other_stack_title_words = [
            w for w in _unique([w for s in others for w in s.title_words] + wordlists.OTHER_TITLE_WORDS)
            if w not in own_words
        ]
        own_description = {w for key in accepted for w in catalog.stacks[key].description_words}
        unblocked = {w for entry in self._entries for w in entry.unblock}
        # Per stack, so "Java, Spring" counts as one other stack and not as two.
        self._other_stack_words = {
            s.key: [w for w in s.description_words if w not in own_description] for s in others}
        self._non_web_words = [w for w in wordlists.NON_WEB_DESCRIPTION_WORDS
                               if w not in own_description and w not in unblocked]
        self.other_stack_description_words = _unique(
            [w for words in self._other_stack_words.values() for w in words] + self._non_web_words)
        self.seniority_words = [w for w in wordlists.SENIORITY_EXCLUDED[profile.level] if w not in unblocked]
        self.excluded_roles = [w for w in wordlists.EXCLUDED_ROLES if w not in unblocked]
        self.other_industry_words = list(self.stack.excluded_title_words)
        foreign_languages = [lang for lang, homes in wordlists.LANGUAGE_SPEAKER_COUNTRIES.items()
                             if self.home.code not in homes]
        self.foreign_title_patterns = [p for p, homes in wordlists.FOREIGN_TITLE_PATTERNS if self.home.code not in homes]
        self.foreign_title_patterns.append(
            rf"\b(?:{_alternation(foreign_languages)})[- ]?(?:speaker|speakers|speaking)\b")
        self.excluded_companies = wordlists.REPOSTING_AGENCIES + profile.exclude_companies

        # Location: the names of every other country, to keep "South Africa" from reading as
        # the region "Africa".
        self._other_countries = [c for c in catalog.countries.values() if c.code != self.home.code]
        self._other_country_names = [c.name.lower() for c in self._other_countries]
        self._based_abroad = re.compile(
            rf"\b(?:position|role|job|vacancy) is (?:based|located) in [^.]{{0,40}}\b(?:{_alternation(self._other_country_names)})\b")
        self.open_region_terms = _unique(wordlists.OPEN_ANYWHERE_TERMS + self.home.regions)
        self.restricted_patterns = self._restricted_patterns()
        self.open_remote_patterns = self._open_remote_patterns()
        self.home_named_patterns = self._home_named_patterns()
        self.local_only_patterns = self._local_only_patterns()

    # ----------------------------------------------------------------- patterns per profile

    def _home_words(self) -> List[str]:
        return _unique([self.home.name.lower(), *self.home.terms[:1], *self.home.regions])

    def _restricted_patterns(self) -> List[str]:
        mine = {w.lower() for w in self.home.terms + self.home.regions}
        places = [p for p in wordlists.RESTRICTABLE_PLACES if p not in mine]
        home_alt = _alternation(self._home_words() + ["the world", "the region"])
        patterns = [
            # "Fully remote from anywhere in Bangladesh": remote, but inside one other country.
            rf"anywhere in (?!(?:the )?(?:{home_alt})\b)[a-z]+",
            rf"\b(?:{_alternation(places)})[- ]only\b",
            rf"only (?:in|within|from) (?:the )?(?:{_alternation(places)})\b",
            # "in the" is inside the lookahead: outside it, "(?:the )?" could match nothing and
            # let "the United States" pass the lookahead for someone who lives there.
            rf"must (?:be|reside|live) (?:based |located |residing )?in (?!(?:the )?(?:{home_alt})\b)",
            rf"(?:authorized|authorised|eligible|legally (?:able|permitted)|right) to work in (?!(?:the )?(?:{home_alt})\b)",
            r"no visa sponsorship", r"unable to (?:offer|provide) (?:visa )?sponsorship",
        ]
        if self.home.code != "US":
            patterns += [r"(?:us|u\.s\.) (?:citizen|citizenship|person)", r"security clearance"]
        return patterns

    def _open_remote_patterns(self) -> List[str]:
        home_alt = _alternation(self._home_words())
        return wordlists.OPEN_ANYWHERE_PATTERNS + [
            rf"open to (?:candidates|applicants) (?:in|from|across) [^.]{{0,60}}(?:{home_alt}|anywhere|worldwide)",
            rf"remote (?:in|within|across|from) (?:the )?(?:{home_alt})",
        ]

    def _home_named_patterns(self) -> List[str]:
        """Your country, named anywhere in a text. Of the regions only "MENA": "customers across
        Africa" or "EMEA clients" say nothing about who can apply, unless people are based there."""
        named = _alternation([self.home.name.lower()] + [r for r in self.home.regions if r == "mena"])
        return [rf"(?:based|located|living) in [^.]{{0,40}}(?:{_alternation(self._home_words())})", rf"\b(?:{named})\b"]

    def _local_only_patterns(self) -> List[str]:
        places = [t for c in self.profile.relocate_to for t in c.terms if t.isascii()]
        if not places:
            return list(wordlists.VISA_ONLY_PATTERNS)
        alt = _alternation(places + ["kingdom"])
        return wordlists.VISA_ONLY_PATTERNS + [
            rf"(?:currently|already|must be) (?:based|residing|located|living|available) in (?:the )?(?:{alt})",
            rf"candidates (?:inside|within) (?:the )?(?:{alt}) only",
        ]

    # ----------------------------------------------------------------- relevance

    def stack_families(self, text: str) -> List[str]:
        lowered = _fold(text)
        return [name for name, pattern in self._families.items() if pattern.search(lowered)]

    def _families_found(self, entry: Stack, text: str) -> int:
        return sum(1 for pattern in self._entry_families[entry.key] if pattern.search(text))

    def title_entry(self, title: str) -> Optional[Stack]:
        """Your stack or role, or one you also accept, when the title names it."""
        lowered = _fold(title)
        return next((e for e in self._entries if self._families_found(e, lowered)), None)

    def title_names_stack(self, title: str) -> bool:
        return self.title_entry(title) is not None

    def mentions_stack(self, title: str, description: str) -> bool:
        """Cheap first cut for boards that list every kind of job. A role counts only in the
        title: "you will work with the project manager" is in half of all developer ads."""
        if self.title_names_stack(title):
            return True
        lowered = _fold(description)
        return any(self._families_found(e, lowered) for e in self._entries if not e.is_role)

    def is_developer_title(self, title: str) -> bool:
        """Names the stack or reads as a developer job: the cheap check before fetching a description."""
        if self.title_names_stack(title):
            return True
        return not self.stack.is_role and bool(_DEVELOPER_TITLE.search(_fold(title)))

    def is_tech_context(self, entry: Stack, title: str, description: str) -> bool:
        """A role's description has to read like a tech job. With no description, the title
        has to say so: a bare "Project Manager" is as often a building site as a software team."""
        patterns = self._context[entry.key]
        if not patterns:
            return True
        if not description:
            return bool(_TECH_TITLE.search(title.lower()))
        lowered = description.lower()
        return any(pattern.search(lowered) for pattern in patterns)

    def is_stack_role(self, title: str, description: str) -> Tuple[bool, str]:
        """A job for your stack names it in the title, or is a developer title whose description
        names enough of the stack's families. One passing mention is not enough for .NET.
        A role has to be named in the title."""
        entry = self.title_entry(title)
        if entry is not None:
            if not self.is_tech_context(entry, title, description):
                if not description:
                    return False, f"Not clearly a tech {entry.label} job, and there is no description to tell"
                return False, f"Not a tech {entry.label} job: the description names no software work"
            return True, "OK"
        if self.stack.is_role:
            return False, f"Title is not a {self.label} job"
        if not _DEVELOPER_TITLE.search(_fold(title)):
            return False, f"Not a developer title and {self.label} is not in the title"
        lowered = _fold(description)
        listed = None
        for stack in self._entries:
            if stack.is_role:
                continue
            found = self._families_found(stack, lowered)
            if found < stack.min_families:
                continue
            # Just enough names, all in one place, in a list of stacks: one option of several.
            if found == stack.min_families and self.named_once_among_other_stacks(stack, lowered):
                listed = listed or stack
                continue
            return True, "OK"
        if listed is not None:
            return False, f"{listed.label} is named once, in a list with other stacks"
        return False, f"No real {self.label} requirement in the description"

    def named_once_among_other_stacks(self, stack: Stack, description: str) -> bool:
        """True when a stack that needs more than one of its names to count has them in one
        place only, with at least two other stacks next to them: "some of the following: Java,
        C#, .NET, Node.js", or "Hadoop, Spark ... Scala or C#/.NET". That is one option in a
        list, not a job for the stack. One other stack beside it ("preferably with .NET, Golang
        or C#") still reads as a team that uses it."""
        if stack.min_families < 2:
            return False
        lowered = description.lower()
        spans = sorted(m.span() for pattern in self._entry_families[stack.key] for m in pattern.finditer(lowered))
        places: List[List[int]] = []
        for start, end in spans:
            if places and start - places[-1][1] <= _SAME_MENTION_GAP:
                places[-1][1] = max(places[-1][1], end)
            else:
                places.append([start, end])
        if len(places) != 1:
            return False
        start, end = places[0]
        nearby = lowered[max(0, start - _OTHER_STACK_WINDOW):end + _OTHER_STACK_WINDOW]
        others = sum(1 for words in self._other_stack_words.values() if _first_word_hit(nearby, words))
        others += sum(1 for word in self._non_web_words if _has_word(nearby, word))
        return others >= 2

    def other_stack_hits(self, description: str) -> List[str]:
        lowered = description.lower()
        return [word for word in self.other_stack_description_words if _has_word(lowered, word)]

    @staticmethod
    def general_dev_signals(description: str) -> List[str]:
        lowered = description.lower()
        return [name for name, pattern in wordlists.GENERAL_DEV_SIGNALS if re.search(pattern, lowered)]

    @staticmethod
    def is_junior_title(title: str) -> bool:
        return bool(_JUNIOR_TITLE.search(title.lower()))

    def is_entry_level(self, title: str, description: str) -> bool:
        """Junior by title, by asking for a year or less, or by saying "fresh graduates" in words."""
        if self.is_junior_title(title):
            return True
        years = extract_min_years_required(description, junior_title=False)
        if years is not None:
            return years <= 1
        return bool(_FRESH_GRADUATE.search(description.lower()))

    def is_open_entry_role(self, title: str, description: str) -> Tuple[bool, str]:
        """Second way in, at home only and for juniors: an entry-level developer job that names
        no stack ("Graduate program: REST APIs, databases, OOP") or lists yours among several."""
        if not _DEVELOPER_TITLE.search(title.lower()):
            return False, f"Not a developer title and {self.label} is not in the title"
        if not self.is_entry_level(title, description):
            return False, f"No real {self.label} requirement in the description"
        if self.stack_families(description):
            return True, "OK"
        hits = self.other_stack_hits(description)
        if len(hits) > 1:
            return False, f"Entry-level, but built on another stack: {', '.join(hits[:3])}"
        if len(self.general_dev_signals(description)) < 2:
            return False, "Entry-level, but the description does not read like web or backend development"
        return True, "OK"

    # ----------------------------------------------------------------- title and company

    def is_title_acceptable(self, title: str) -> Tuple[bool, str]:
        lowered = f" {_fold(title)} "

        hit = _first_pattern_hit(lowered, self.foreign_title_patterns)
        if hit:
            return False, f"Title written for another country's market: '{hit}'"

        hit = _first_word_hit(lowered, self.seniority_words)
        if hit:
            return False, f"Seniority in title: '{hit}'"

        return self.is_role_acceptable(title)

    def is_role_acceptable(self, title: str) -> Tuple[bool, str]:
        """The part of the title gate that is not about level: the kind of role, the industry
        and the stack. A senior job refused for its level may still be one of yours."""
        lowered = f" {_fold(title)} "

        hit = _first_word_hit(lowered, self.excluded_roles)
        if hit:
            return False, f"Different kind of role: '{hit}'"

        hit = _first_word_hit(lowered, self.other_industry_words)
        if hit:
            return False, f"Another industry in title: '{hit}'"

        hit = _first_word_hit(lowered, self.other_stack_title_words)
        if hit and not self.title_names_stack(title):
            return False, f"Different stack in title: '{hit}'"

        return True, "OK"

    def is_company_acceptable(self, company: str) -> Tuple[bool, str]:
        lowered = company.lower()
        for blocked in self.excluded_companies:
            if blocked in lowered:
                return False, f"Company you skip or a reposting agency: '{blocked}'"
        return True, "OK"

    # ----------------------------------------------------------------- location

    def _in_country(self, location: str, country: Country) -> bool:
        if _first_word_hit(location, country.terms):
            return True
        return any(re.search(pattern, location) for pattern in country.location_patterns)

    def _is_abroad(self, loc: str, text: str) -> bool:
        """The place is in another country, by its name or by "this position is based in Rennes, France"."""
        return any(self._in_country(loc, country) for country in self._other_countries) or bool(self._based_abroad.search(text))

    def is_home(self, location: str) -> bool:
        return self._in_country(location.lower(), self.home)

    def classify_location(self, location: str, description: str = "", remote_hint: bool = False) -> Tuple[Optional[str], str]:
        """Which group a job belongs to, or None when someone living at home cannot take it.

        `remote_hint` is True when the source only lists remote jobs (Remotive, RemoteOK, ...),
        so an empty location there means "remote", not "unknown". The other sources mark a job
        they know to be remote in its location: "Warsaw, Poland (remote)".
        """
        loc = location.lower()
        text = description.lower()

        if self._in_country(loc, self.home):
            return REGION_HOME, "OK"

        for country in self.profile.relocate_to:
            if self._in_country(loc, country):
                hit = _first_pattern_hit(f"{loc} {text}", wordlists.NATIONALS_ONLY_PATTERNS)
                if hit:
                    return None, f"Nationals only: '{hit}'"
                hit = _first_pattern_hit(text, self.local_only_patterns)
                if hit:
                    return None, f"Only for people already living there: '{hit}'"
                return REGION_RELOCATION, "OK"

        if not self.profile.remote:
            return None, f"Not in {self.home.name} or a country you would move to"

        # Anything else is another country or "remote": it has to be open to you.
        hit = _first_pattern_hit(f"{loc} {text}", self.restricted_patterns)
        if hit:
            return None, f"Restricted to another country: '{hit}'"

        region_loc = loc
        for name in self._other_country_names:
            region_loc = region_loc.replace(name, " ")
        if _first_word_hit(region_loc, self.open_region_terms):
            return REGION_REMOTE, "OK"

        bare_remote = loc.strip(" -,/") in ("", "remote", "remote job", "fully remote")
        if bare_remote and remote_hint:
            return REGION_REMOTE, "OK"

        lasting = _ANYWHERE_FOR_A_WHILE.sub(" ", text)
        if _first_pattern_hit(lasting, self.open_remote_patterns):
            return REGION_REMOTE, "OK"
        remote_job = remote_hint or "remote" in loc or _REMOTE_JOB.search(text)
        if remote_job and _first_pattern_hit(lasting, wordlists.ANYWHERE_IF_REMOTE_PATTERNS):
            return REGION_REMOTE, "OK"
        # Your country named in the text is enough for a remote job, and for a town no country in
        # the catalog knows (a board that writes "Ditzingen" and no country). An office job in
        # another country names yours in a list: "offices in Germany, Romania and France".
        if _first_pattern_hit(text, self.home_named_patterns) and (remote_job or not self._is_abroad(loc, text)):
            return REGION_REMOTE, "OK"

        shown = location or "unknown location"
        return None, f"Listed in '{shown}' and not stated as open to {self.home.name}"

    # ----------------------------------------------------------------- scoring

    def matched_skills(self, text: str) -> List[str]:
        lowered = text.lower()
        return [name for name, pattern in self._skills if pattern.search(lowered)]

    def compute_score(self, title: str, region: str, min_years: Optional[int], junior: bool, skills: List[str]) -> int:
        """0-100, built from things that actually separate a good lead from a weak one.

          30  passed every gate
         +25  your stack is in the title (the job is about it, not just touching it)
         +10  junior profile and an entry-level job (or a year or less asked)
          +5  asks for one year less than your maximum     -10  asks for your maximum
         +12  in your country             +6  remote and open to you
          +8  one of your highlight skills  +2  per other matching skill (at most +10)
        """
        maximum = self.profile.max_years_experience
        score = 30
        if self.title_names_stack(title):
            score += 25
        if self.profile.level == "junior" and (junior or (min_years is not None and min_years <= 1)):
            score += 10
        elif min_years is not None and maximum > 1 and min_years == maximum - 1:
            score += 5
        elif min_years is not None and min_years >= maximum:
            score -= 10
        if region == REGION_HOME:
            score += 12
        elif region == REGION_REMOTE:
            score += 6
        highlighted = [s for s in skills if s in self.profile.highlight_skills]
        if highlighted:
            score += 8
        score += min(10, 2 * len([s for s in skills if s not in highlighted]))
        return max(0, min(100, score))

    # ----------------------------------------------------------------- everything together

    def evaluate(self, title: str, company: str, location: str, description: str,
                 remote_hint: bool = False, description_missing: bool = False) -> Evaluation:
        """Run the four gates. `description_missing` marks a job whose description could not be
        fetched: it is judged on title and location only, and a rejection is not treated as final."""
        final = not description_missing
        title, description = separate_scripts(title), separate_scripts(description)

        ok, reason = self.is_title_acceptable(title)
        if not ok:
            return Evaluation(False, reason)
        ok, reason = self.is_company_acceptable(company)
        if not ok:
            return Evaluation(False, reason)
        # "| Saudi National" in the title: the location check reads the location and description.
        hit = _first_pattern_hit(title.lower(), wordlists.NATIONALS_ONLY_PATTERNS)
        if hit:
            return Evaluation(False, f"Nationals only: '{hit}'")

        region, location_reason = self.classify_location(location, description, remote_hint)

        stack_not_named = False
        ok, reason = self.is_stack_role(title, description)
        if not ok and region == REGION_HOME and self.profile.level == "junior" and not self.stack.is_role:
            ok, reason = self.is_open_entry_role(title, description)
            stack_not_named = ok
        if not ok:
            return Evaluation(False, reason, definitive=final)
        if region is None:
            return Evaluation(False, location_reason, definitive=final)

        min_years = extract_min_years_required(description, junior_title=self.is_junior_title(title)) if description else None
        if min_years is not None and min_years > self.profile.max_years_experience:
            return Evaluation(False, f"Asks for {min_years}+ years of experience")
        junior = self.is_entry_level(title, description)

        skills = self.matched_skills(f"{title} {description}")
        score = self.compute_score(title, region, min_years, junior, skills)
        if stack_not_named:
            score = min(score, STACK_NOT_NAMED_MAX_SCORE)
        return Evaluation(True, "Matched", score, region, min_years, junior, skills[:8],
                          stack_not_named=stack_not_named, definitive=final)
