"""The sieve for profiles other than a junior .NET developer in Egypt.

Each test checks that a rule written for one country or stack follows the profile instead of
being fixed to Egypt or .NET.
"""

from jobsieve.sieve import REGION_HOME, REGION_RELOCATION, REGION_REMOTE
from tests.helpers import make_sieve

JAVA_DESC = "We build our backend in Java with Spring Boot, Hibernate and Maven. 1-2 years of experience."
PYTHON_DESC = "You will write Python services with Django and PostgreSQL, tested with pytest."

GERMANY_JAVA = make_sieve(stack="java", home_country="DE", relocate_to=["NL"], highlight_skills=[])
US_PYTHON = make_sieve(stack="python", home_country="US", relocate_to=[], highlight_skills=[])


# ------------------------------------------------------------------ stack

def test_java_profile_keeps_java_jobs_and_skips_dotnet_titles():
    assert GERMANY_JAVA.evaluate("Junior Java Developer", "Acme", "Berlin, Germany", JAVA_DESC).accepted
    ok, reason = GERMANY_JAVA.is_title_acceptable("Junior .NET Developer")
    assert not ok and "Different stack" in reason


def test_dotnet_profile_skips_java_titles():
    ok, reason = make_sieve().is_title_acceptable("Junior Java Developer")
    assert not ok and "Different stack" in reason


def test_java_needs_two_families_when_the_title_does_not_name_it():
    ok, _ = GERMANY_JAVA.is_stack_role("Backend Developer", "Some Java knowledge is a plus.")
    assert not ok
    ok, _ = GERMANY_JAVA.is_stack_role("Backend Developer", JAVA_DESC)
    assert ok


def test_javascript_is_not_java():
    ok, _ = GERMANY_JAVA.is_stack_role("Software Developer", "JavaScript, TypeScript and React. JavaScript everywhere.")
    assert not ok


def test_python_needs_one_family():
    ok, _ = US_PYTHON.is_stack_role("Backend Engineer", PYTHON_DESC)
    assert ok


def test_also_accept_stacks_lets_another_stack_title_through():
    full_stack = make_sieve(also_accept_stacks=["frontend"])
    assert full_stack.is_title_acceptable("Junior React Developer")[0]
    assert not make_sieve().is_title_acceptable("Junior React Developer")[0]


def test_frontend_words_in_a_description_do_not_count_as_another_stack():
    # A .NET entry job at home that also mentions React and Angular is still a web job.
    sieve = make_sieve()
    assert sieve.other_stack_hits("You will work with React and Angular on our web apps.") == []


def test_skills_come_from_the_profile_stack():
    assert "Django" in US_PYTHON.matched_skills(PYTHON_DESC)
    assert "PostgreSQL" in US_PYTHON.matched_skills(PYTHON_DESC)


# ------------------------------------------------------------------ titles for a local market

def test_german_title_is_local_in_germany_but_foreign_in_egypt():
    title = "Junior Java Entwickler (m/w/d)"
    assert GERMANY_JAVA.is_title_acceptable(title)[0]
    ok, reason = make_sieve(stack="java").is_title_acceptable(title)
    assert not ok and "another country's market" in reason


def test_language_speaker_title_is_fine_where_the_language_is_spoken():
    assert GERMANY_JAVA.is_title_acceptable("Java Developer - German speaker")[0]
    assert not GERMANY_JAVA.is_title_acceptable("Java Developer - French speaker")[0]


def test_cyrillic_title_is_foreign_everywhere():
    assert not GERMANY_JAVA.is_title_acceptable("Java разработчик")[0]


# ------------------------------------------------------------------ location

def test_home_and_relocation_follow_the_profile():
    assert GERMANY_JAVA.classify_location("Munich, Bavaria, Germany")[0] == REGION_HOME
    assert GERMANY_JAVA.classify_location("Amsterdam, North Holland, Netherlands")[0] == REGION_RELOCATION
    assert GERMANY_JAVA.classify_location("Cairo, Egypt")[0] is None


def test_eu_only_remote_job_is_open_to_someone_in_germany():
    region, _ = GERMANY_JAVA.classify_location("Remote", "Remote, EU-only. Must be based in Europe.")
    assert region == REGION_REMOTE
    region, reason = make_sieve(stack="java").classify_location("Remote", "Remote, EU-only.")
    assert region is None and "Restricted" in reason


def test_us_profile_reads_us_states_as_home():
    assert US_PYTHON.classify_location("Austin, TX")[0] == REGION_HOME
    assert US_PYTHON.classify_location("Remote, United States")[0] == REGION_HOME


def test_us_citizenship_closes_a_job_only_outside_the_us():
    text = "Remote role. US citizenship required."
    assert US_PYTHON.classify_location("Remote", text, remote_hint=True)[0] == REGION_REMOTE
    region, reason = make_sieve(stack="python", highlight_skills=[]).classify_location("Remote", text, remote_hint=True)
    assert region is None and "Restricted" in reason


def test_authorized_to_work_in_your_own_country_is_no_restriction():
    text = "Fully remote. You must be authorized to work in the United States."
    assert US_PYTHON.classify_location("Remote", text, remote_hint=True)[0] == REGION_REMOTE


def test_remote_off_rejects_jobs_outside_home_and_relocation():
    sieve = make_sieve(remote=False)
    region, reason = sieve.classify_location("Remote", "Work from anywhere in the world.", remote_hint=True)
    assert region is None and "would move to" in reason
    assert sieve.classify_location("Cairo, Egypt")[0] == REGION_HOME


def test_no_relocation_countries_means_gulf_jobs_are_not_kept():
    sieve = make_sieve(relocate_to=[], remote=False)
    assert sieve.classify_location("Dubai, United Arab Emirates")[0] is None


# ------------------------------------------------------------------ level and years

def test_mid_level_profile_keeps_senior_titles_and_drops_internships():
    mid = make_sieve(level="mid", max_years_experience=6)
    assert mid.is_title_acceptable("Senior .NET Developer")[0]
    assert not mid.is_title_acceptable(".NET Intern")[0]
    assert not mid.is_title_acceptable("Lead .NET Developer")[0]


def test_senior_profile_skips_junior_titles():
    senior = make_sieve(level="senior", max_years_experience=12)
    assert senior.is_title_acceptable("Lead .NET Developer")[0]
    assert not senior.is_title_acceptable("Junior .NET Developer")[0]


def test_max_years_follows_the_profile():
    desc = "Backend role in C# and ASP.NET Core. 5+ years of experience required."
    assert not make_sieve().evaluate(".NET Developer", "Acme", "Cairo, Egypt", desc).accepted
    mid = make_sieve(level="mid", max_years_experience=6)
    assert mid.evaluate(".NET Developer", "Acme", "Cairo, Egypt", desc).accepted


def test_stack_not_named_entry_jobs_are_only_for_junior_profiles():
    desc = "Graduate program for fresh graduates: REST APIs, SQL databases, OOP and Git."
    assert make_sieve().evaluate("Graduate Software Engineer", "Acme", "Cairo, Egypt", desc).stack_not_named
    mid = make_sieve(level="mid", max_years_experience=6)
    assert not mid.evaluate("Software Engineer", "Acme", "Cairo, Egypt", desc).accepted


# ------------------------------------------------------------------ companies

def test_profile_can_skip_companies():
    sieve = make_sieve(exclude_companies=["Acme"])
    ok, reason = sieve.is_company_acceptable("ACME Corp")
    assert not ok and "skip" in reason


# ------------------------------------------------------------------ your country in a list of offices

GERMANY_FRONTEND = make_sieve(stack="frontend", level="mid", max_years_experience=5, home_country="DE", relocate_to=[],
                              highlight_skills=[])
# From a real listing on Arbeitnow (IDnow, 2026-12-22), sent to a front-end developer in Germany.
RENNES_DESC = (
    "The company has offices in Germany, United Kingdom, Romania and France, and is backed by renowned institutional "
    "investors. This position is based in Rennes, France. Our team is split between Rennes and Berlin, and we work "
    "together in English. Strong experience using TypeScript, Node.js, React, and PostgreSQL to build applications "
    "deployed to production. We make your remote work comfy: we provide support on equipment and offer flexible hours.")


def test_an_office_job_abroad_that_lists_your_country_among_its_offices_is_rejected():
    result = GERMANY_FRONTEND.evaluate("Product Engineer (f/m/d)", "IDnow", "Rennes, Ille-et-Vilaine", RENNES_DESC)
    assert not result.accepted and "not stated as open to Germany" in result.reason
    # The same with a city the catalog knows, and nothing said about where the job is.
    offices = "We have offices in Paris, Germany and Spain. You will build our web app with React and TypeScript."
    assert GERMANY_FRONTEND.classify_location("Paris", offices)[0] is None


def test_a_remote_job_that_names_your_country_is_still_open_to_you():
    text = "This is a remote role. We hire in France, Germany and Spain."
    assert GERMANY_FRONTEND.classify_location("Paris", text)[0] == REGION_REMOTE
    assert GERMANY_FRONTEND.classify_location("Paris (remote)", "Our team is in France, Germany and Spain.")[0] == REGION_REMOTE
    assert GERMANY_FRONTEND.classify_location("France", "Our team is in Germany.", remote_hint=True)[0] == REGION_REMOTE


def test_a_town_the_catalog_does_not_know_is_not_taken_for_a_place_abroad():
    # Arbeitnow writes the town and no country: "Ditzingen" is near Stuttgart.
    assert GERMANY_FRONTEND.classify_location("Ditzingen", "We are a software company in the south of Germany.")[0] == REGION_REMOTE
