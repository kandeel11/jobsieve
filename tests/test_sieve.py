"""Tests for the sieve. Most cases are real listings an earlier version got wrong.

They run against a junior .NET developer in Egypt (tests/helpers.py); the tests for other
stacks and countries are in tests/test_sieve_profiles.py.
"""

import pytest

from jobsieve.sieve import (REGION_HOME, REGION_RELOCATION, REGION_REMOTE, STACK_NOT_NAMED_MAX_SCORE,
                            extract_min_years_required, make_job_signature)
from tests.helpers import make_sieve

SIEVE = make_sieve()

DOTNET_DESC = "We build REST APIs with C# and ASP.NET Core, Entity Framework and SQL Server."


# ------------------------------------------------------------------ title

@pytest.mark.parametrize("title", [
    "Senior .NET Developer",
    "Sr. Backend Engineer (.NET)",
    ".NET Tech Lead",
    "Software Engineering IC5",
    "Principal Software Engineer",
    "Software Engineer III",
    "Engineering Manager",
])
def test_senior_titles_are_rejected(title):
    ok, reason = SIEVE.is_title_acceptable(title)
    assert not ok
    assert "Seniority" in reason


@pytest.mark.parametrize("title", [
    "Software Engineer - ASP.NET (m/w/d)",
    "Professional C# Backend Entwickler (m/w/d) - Plattformservices",
    "Desarrollador o Desarrolladora .Net",
    "Conseiller en ingénierie Angular /.Net",
    "Software Engineer (C#/.Net) (m/f/d)",
])
def test_titles_written_for_another_market_are_rejected(title):
    ok, reason = SIEVE.is_title_acceptable(title)
    assert not ok
    assert "another country" in reason


@pytest.mark.parametrize("title", [
    "PSD Business System Administrator",
    "ERP Developer",
    "CRM Developer",
    "Data Scientist - France",
    "GIS Software Engineer",
    "Dynamics 365 Customization Specialist",
    "SharePoint Developer",
    "QA Engineer",
])
def test_other_kinds_of_role_are_rejected(title):
    ok, _ = SIEVE.is_title_acceptable(title)
    assert not ok


@pytest.mark.parametrize("title", [
    "Junior Python Developer",
    "Java Developer",
    "Front End Developer",
    "React Native Developer",
])
def test_other_stacks_are_rejected(title):
    ok, reason = SIEVE.is_title_acceptable(title)
    assert not ok
    assert "stack" in reason


@pytest.mark.parametrize("title", [
    "Junior .NET Developer",
    "Full Stack Developer (Angular/ .net core)",
    "Software Engineer",
    "Backend Developer",
    "Software Engineer II - Backend",
    "Application Development Specialist",
    "Java or .NET Developer",          # another stack is fine when .NET is named too
    "JavaScript / C# Developer",       # "java" must not match "javascript"
    "Leading Fintech - .NET Developer",  # "lead" must not match "leading"
])
def test_good_titles_pass(title):
    ok, reason = SIEVE.is_title_acceptable(title)
    assert ok, reason


def test_reposting_agencies_are_rejected():
    assert not SIEVE.is_company_acceptable("remote quest jobs")[0]
    assert not SIEVE.is_company_acceptable("BairesDev")[0]
    assert SIEVE.is_company_acceptable("Advansys")[0]


# ------------------------------------------------------------------ relevance

def test_dotnet_in_title_is_enough():
    assert SIEVE.is_stack_role(".NET Developer", "")[0]
    assert SIEVE.is_stack_role("C# Backend Engineer", "")[0]
    assert SIEVE.is_stack_role("ASP.NET Core Developer", "")[0]


def test_generic_title_needs_two_dotnet_families_in_description():
    assert SIEVE.is_stack_role("Software Engineer", DOTNET_DESC)[0]
    # one passing mention is not a .NET job
    assert not SIEVE.is_stack_role("Software Engineer", "Python, Go, or C# are all welcome.")[0]
    assert not SIEVE.is_stack_role("Full Stack Engineer", "React, Node.js and PostgreSQL.")[0]


def test_domain_names_do_not_count_as_dotnet():
    desc = "Apply at careers.company.net or visit www.example.net for details. Stack: Python."
    assert SIEVE.stack_families(desc) == []


def test_non_developer_title_is_rejected_even_with_dotnet_description():
    assert not SIEVE.is_stack_role("Operations Specialist", DOTNET_DESC)[0]


# ------------------------------------------------------------------ years

@pytest.mark.parametrize("text, expected", [
    ("5+ years of experience in software development", 5),
    ("Minimum 5 years of professional experience in full-stack development.", 5),
    ("At least 3 years working with .NET", 3),
    ("3-5 years of experience", 3),
    ("2 to 4 years experience with C#", 2),
    ("5 years of experience with ASP.NET Core", 5),
    ("Experience: 0-2 years", 0),
    ("Experience Needed: 3 to 7 years", 3),
    ("1 year of experience", 1),
    ("خبرة لا تقل عن 3 سنوات في .NET", 3),
    ("5 سنوات خبرة", 5),
])
def test_years_are_extracted(text, expected):
    assert extract_min_years_required(text) == expected


def test_no_years_stated_returns_none():
    assert extract_min_years_required("We value curiosity and clean code.") is None


def test_largest_number_wins_for_a_normal_title():
    text = "1+ years of Docker. 6+ years of experience building backend systems."
    assert extract_min_years_required(text) == 6


def test_smallest_number_wins_for_a_junior_title():
    text = "Junior track: 0-2 years of experience. Senior track: 5+ years of experience."
    assert extract_min_years_required(text, junior_title=True) == 0


def test_company_age_is_not_a_requirement():
    text = "We have over 10 years of experience in the market. You need 2+ years of experience."
    assert extract_min_years_required(text) == 2
    assert extract_min_years_required("A firm with 20 years of experience in the industry.") is None


# ------------------------------------------------------------------ location

@pytest.mark.parametrize("location", [
    "Cairo, Egypt", "Giza, Al Jizah, Egypt", "Egypt", "New Cairo, Cairo, Egypt", "Qesm El Maadi, Cairo, Egypt",
])
def test_egypt_locations(location):
    assert SIEVE.classify_location(location)[0] == REGION_HOME


@pytest.mark.parametrize("location", [
    "Riyadh, Saudi Arabia", "Dubai, United Arab Emirates", "Doha, Qatar", "Manama, Bahrain",
])
def test_gulf_locations(location):
    assert SIEVE.classify_location(location)[0] == REGION_RELOCATION


def test_gulf_roles_for_nationals_are_rejected():
    region, reason = SIEVE.classify_location("Abu Dhabi, United Arab Emirates", "Graduate Trainee - open to UAE Nationals.")
    assert region is None and "Nationals" in reason


def test_gulf_roles_for_local_residents_are_rejected():
    region, _ = SIEVE.classify_location("Dubai, United Arab Emirates", "Candidates must be based in UAE with a valid residence visa.")
    assert region is None


@pytest.mark.parametrize("location", [
    "Germany", "Lisbon, Portugal", "Madrid, Spain", "Amsterdam, Netherlands", "Jakarta, Indonesia",
    "European Union", "United Kingdom", "South Africa", "Romania",
])
def test_remote_job_in_another_country_is_rejected(location):
    region, reason = SIEVE.classify_location(location, "Remote role. " + DOTNET_DESC)
    assert region is None
    assert "not stated as open to Egypt" in reason


def test_customers_worldwide_does_not_open_a_job():
    desc = "We serve customers worldwide from our Berlin office. " + DOTNET_DESC
    assert SIEVE.classify_location("Germany", desc)[0] is None


@pytest.mark.parametrize("location, desc", [
    ("Worldwide", ""),
    ("Anywhere in the World", ""),
    ("EMEA", ""),
    ("Europe, Middle East and Africa", ""),
    ("Poland", "Fully remote: work from anywhere in the world."),
    ("United Kingdom", "This remote role is open to candidates in Egypt and Jordan."),
])
def test_open_remote_jobs_are_kept(location, desc):
    assert SIEVE.classify_location(location, desc)[0] == REGION_REMOTE


@pytest.mark.parametrize("location, desc", [
    ("USA Only", ""),
    ("Europe Only", ""),
    ("Worldwide", "You must be authorized to work in the United States."),
    ("Remote", "US citizens only due to security clearance."),
])
def test_restricted_remote_jobs_are_rejected(location, desc):
    region, reason = SIEVE.classify_location(location, desc, remote_hint=True)
    assert region is None
    assert "Restricted" in reason


def test_empty_location_is_remote_only_for_remote_boards():
    assert SIEVE.classify_location("", "", remote_hint=True)[0] == REGION_REMOTE
    assert SIEVE.classify_location("", "", remote_hint=False)[0] is None


# ------------------------------------------------------------------ whole evaluation

def test_first_cloud_run_mistakes_are_now_rejected():
    """The four jobs emailed by the first cloud run. None of them was a real lead."""
    sent = [
        ("Software Engineer - ASP.NET (m/w/d)", "Rocken®", "Germany"),
        ("Software Engineer", "Gama Aviation", "United Kingdom"),
        ("ERP Developer", "Arab Paper Manufacturing Co (WARAQ)", "Saudi Arabia"),
        ("PSD Business System Administrator", "SLB", "United Arab Emirates"),
    ]
    for title, company, location in sent:
        result = SIEVE.evaluate(title, company, location, DOTNET_DESC)
        assert not result.accepted, title


def test_good_egypt_job_is_accepted_and_scored():
    desc = DOTNET_DESC + " Angular on the front end. 1-2 years of experience. Docker and Azure are a plus."
    result = SIEVE.evaluate("Junior .NET Developer", "Advansys", "Giza, Egypt", desc)
    assert result.accepted
    assert result.region == REGION_HOME
    assert result.junior and result.min_years == 1
    assert "Angular" in result.skills
    assert result.score >= 85


def test_job_asking_for_too_many_years_is_rejected():
    result = SIEVE.evaluate(".NET Developer", "Xceed", "Cairo, Egypt", DOTNET_DESC + " 5+ years of experience.")
    assert not result.accepted
    assert "5+ years" in result.reason


def test_three_years_passes_with_a_lower_score():
    two = SIEVE.evaluate(".NET Developer", "A", "Cairo, Egypt", DOTNET_DESC + " 2+ years of experience.")
    three = SIEVE.evaluate(".NET Developer", "A", "Cairo, Egypt", DOTNET_DESC + " 3+ years of experience.")
    assert two.accepted and three.accepted
    assert three.score < two.score


def test_egypt_scores_above_gulf_for_the_same_job():
    egypt = SIEVE.evaluate(".NET Developer", "A", "Cairo, Egypt", DOTNET_DESC)
    gulf = SIEVE.evaluate(".NET Developer", "A", "Riyadh, Saudi Arabia", DOTNET_DESC)
    assert egypt.score > gulf.score


def test_rejection_without_a_description_is_not_final():
    # A generic title cannot be judged until its description is available.
    result = SIEVE.evaluate("Software Engineer", "A", "Cairo, Egypt", "", description_missing=True)
    assert not result.accepted
    assert not result.definitive


def test_scores_are_not_all_high():
    weak = SIEVE.evaluate("Software Engineer", "A", "Riyadh, Saudi Arabia", DOTNET_DESC + " 3+ years of experience.")
    assert weak.accepted
    assert weak.score < 50


def test_signature_ignores_punctuation_and_case():
    assert make_job_signature("Advansys", "Junior .NET Developer") == \
        make_job_signature("ADVANSYS ", "Junior  .Net  Developer")


def test_signature_ignores_company_legal_suffixes():
    # Real pair from Talent.com (Dubai, 2026-12-04): the same job under two company names.
    assert make_job_signature("Smart Hatch Technologies FZE", ".NET Full Stack Engineer") == \
        make_job_signature("Smart Hatch", ".NET Full Stack Engineer")
    assert make_job_signature("Tech", "Developer") != make_job_signature("Group", "Developer")


def test_uaen_only_title_is_nationals_only():
    # Real listing (Talent.com, Abu Dhabi, 2026-12-04).
    result = SIEVE.evaluate(".NET Developer (UAEN only)", "Core42",
                            "Abu Dhabi, Abu Dhabi Emirate, United Arab Emirates", DOTNET_DESC)
    assert not result.accepted and "Nationals only" in result.reason


def test_test_automation_title_is_another_kind_of_role():
    # Real listing (LinkedIn, Cairo, 2026-12-04): kept as an entry-level lead with no stack.
    ok, reason = SIEVE.is_title_acceptable("Software Engineer - Test Automation, POWER")
    assert not ok and "test automation" in reason


# ------------------------------------------------------------------ entry-level roles without a named stack

GRADUATE_DESC = (
    "Graduate Development Program for graduates with 0-2 years of experience. "
    "You will build RESTful APIs, work with databases, and apply OOP, SOLID and design patterns. "
    "JWT and role-based access control."
)


def test_egypt_graduate_role_without_a_stack_is_kept_as_a_possible_lead():
    result = SIEVE.evaluate("Application Development Specialist", "ELSEWEDY ELECTRIC",
                                  "New Cairo, Cairo, Egypt", GRADUATE_DESC)
    assert result.accepted
    assert result.stack_not_named
    assert result.score <= STACK_NOT_NAMED_MAX_SCORE


def test_the_same_role_outside_egypt_is_not_kept():
    result = SIEVE.evaluate("Application Development Specialist", "A", "Riyadh, Saudi Arabia", GRADUATE_DESC)
    assert not result.accepted


def test_entry_level_role_on_another_stack_is_rejected():
    desc = "0-3 years of relevant experience. Embedded C++ with MATLAB and Simulink, AUTOSAR is a plus."
    result = SIEVE.evaluate("Junior Software Engineer", "Valeo", "Cairo, Egypt", desc)
    assert not result.accepted
    assert "another stack" in result.reason


def test_entry_level_role_listing_csharp_among_languages_is_kept():
    desc = "Fresh graduates welcome. Strong OOP in Java, Python or C#. SQL and Git."
    result = SIEVE.evaluate("Software Engineer", "A", "Cairo, Egypt", desc)
    assert result.accepted and result.stack_not_named


def test_generic_role_that_is_not_entry_level_is_rejected():
    desc = "3+ years of experience building REST APIs and databases."
    result = SIEVE.evaluate("Software Engineer", "A", "Cairo, Egypt", desc)
    assert not result.accepted


def test_a_real_dotnet_job_is_not_marked_stack_not_named():
    result = SIEVE.evaluate("Junior .NET Developer", "A", "Cairo, Egypt", DOTNET_DESC)
    assert result.accepted and not result.stack_not_named


def test_one_small_number_does_not_make_a_senior_job_junior():
    desc = DOTNET_DESC + " 1+ years of Docker. 6+ years of experience building backend systems."
    result = SIEVE.evaluate(".NET Developer", "A", "Cairo, Egypt", desc)
    assert not result.accepted
    assert "6+ years" in result.reason


def test_language_speaker_titles_are_rejected():
    ok, _ = SIEVE.is_title_acceptable("Full stack Developer (German Speaker) - Graduate Program")
    assert not ok


def test_entry_level_role_that_is_not_software_development_is_rejected():
    # Real listing: "Junior Software Engineer, BRAIN" at an automotive supplier.
    desc = ("Assist senior engineers in the execution of engineering projects. Create and maintain "
            "technical documentation, including design specifications and test reports.")
    result = SIEVE.evaluate("Junior Software Engineer, BRAIN", "Valeo", "Cairo, Egypt", desc)
    assert not result.accepted
    assert "does not read like" in result.reason


def test_entry_level_low_code_role_is_rejected():
    # Real listing: "Solutions Developer" building bots with Power Automate and Copilot Studio.
    desc = ("Fresh graduates welcome. Design and implement automation solutions using Power Automate "
            "and Copilot Studio. Maintain RPA bots and workflows through APIs.")
    result = SIEVE.evaluate("Solutions Developer", "MedNet Egypt", "Cairo, Egypt", desc)
    assert not result.accepted
    assert "another stack" in result.reason


def test_cyrillic_titles_are_rejected():
    ok, reason = SIEVE.is_title_acceptable("Разработчик .Net / Проектная работа")
    assert not ok and "another country" in reason


def test_remote_inside_one_other_country_is_rejected():
    # Real listing (Room24.com, 2026-11-15): sent by mistake because "work from anywhere" matched.
    desc = ("Fully remote work from anywhere in Bangladesh. Flexible hours with 3-4 hours overlapping "
            "Central European Time. Expected monthly salary in BDT. " + DOTNET_DESC)
    region, reason = SIEVE.classify_location("Bangladesh", desc)
    assert region is None
    assert "Restricted" in reason
    result = SIEVE.evaluate("Associate Software Engineer - Full-Stack (.NET / Angular)", "Room24.com", "Bangladesh", desc)
    assert not result.accepted


@pytest.mark.parametrize("phrase", [
    "Work from anywhere in the world.",
    "You can work from anywhere.",
    "Remote: anywhere in the MENA region.",
    "Open to candidates anywhere in Egypt.",
])
def test_anywhere_still_opens_a_job_when_egypt_is_included(phrase):
    assert SIEVE.classify_location("Remote", phrase, remote_hint=True)[0] == REGION_REMOTE


def test_security_roles_are_a_different_kind_of_role():
    # Real Talent.com titles (UAE, 2026-12-04) that name .NET but are security jobs.
    for title in ["DevSecOps&App Security Engineer|Java/.NET, Microservices",
                  "DevSecOps App Security Engineer - Java/.NET, Microservices"]:
        ok, reason = SIEVE.is_title_acceptable(title)
        assert not ok, title
        assert "Different kind of role" in reason
    assert SIEVE.is_title_acceptable("Full-Stack Deployment Engineer |.NET, Angular & Kubernetes")[0]


def test_ai_training_gigs_are_a_different_kind_of_role():
    # Real Himalayas titles (2026-12-04): data-annotation work at Rise Data Labs, not a developer job.
    for title in ["C# AI Training Specialist", "C# AI Trainer and Data Specialist"]:
        ok, reason = SIEVE.is_title_acceptable(title)
        assert not ok, title
        assert "Different kind of role" in reason
    assert SIEVE.is_title_acceptable("C# developer")[0]


def test_developer_title_check_before_fetching_a_description():
    # Real SmartRecruiters titles (Delivery Hero, Egypt and UAE, 2026-12-04).
    assert SIEVE.is_developer_title("Software Engineer l - Backend (DMarts Network Management)")
    assert SIEVE.is_developer_title("ASP.NET Specialist")
    assert not SIEVE.is_developer_title("Associate People Solutions")
    assert not SIEVE.is_developer_title("Maintenance Supervisor")


def test_nationals_only_in_the_title_is_rejected():
    # Real LinkedIn listing (Astek Middle East, 2026-12-04): the restriction is only in the title.
    result = SIEVE.evaluate("Software Engineer – Backend (.NET) | Saudi National", "Astek Middle East",
                                  "Al Qasim, Saudi Arabia", "We are hiring a backend engineer with C# and ASP.NET Core.")
    assert not result.accepted
    assert "Nationals only" in result.reason



# Real LinkedIn listing (NOK Human Capital, 10th of Ramadan, 2026-12-06), emailed by the private
# tool as an entry-level Egypt lead: Oracle E-Business Suite is an ERP, built on PL/SQL.
ORACLE_EBS_DESC = (
    "Job Title: Junior Oracle EBS Developer Job Description Develop, customize, and maintain Oracle "
    "E-Business Suite (EBS) applications based on business requirements. Develop and maintain SQL "
    "queries, PL/SQL scripts, stored procedures, packages, functions, and triggers. Create and maintain "
    "Oracle Reports, Forms, and XML Publisher reports. Build interactive dashboards and reports using "
    "Microsoft Power BI to support business decision-making. Customize and enhance Oracle EBS modules and "
    "support existing applications. Optimize SQL queries and PL/SQL code to improve system performance. "
    "Support integrations between Oracle EBS and other systems using APIs, Open Interface Tables, and Web "
    "ADI. Job Requirements 2–3 years of hands-on experience in Oracle Applications Development. Strong "
    "knowledge of SQL and PL/SQL, including queries, stored procedures, packages, functions, and triggers. "
    "Hands-on experience with Oracle E-Business Suite (EBS) customization, development, and support. "
    "Practical experience with Oracle Forms, Oracle Reports, and XML Publisher. Knowledge of Oracle APEX "
    "is a plus. Work Location: 10th of Ramadan"
)


def test_oracle_ebs_is_an_erp_role():
    ok, reason = SIEVE.is_title_acceptable("Junior Oracle EBS Developer")
    assert not ok
    assert "Different kind of role" in reason


def test_an_oracle_stack_entry_job_is_another_stack():
    ok, reason = SIEVE.is_open_entry_role("Junior Software Developer", ORACLE_EBS_DESC)
    assert not ok
    assert "another stack" in reason


# Real LinkedIn listing (Egis in Africa, Cairo, 2026-12-10), emailed by the private tool as an
# entry-level Egypt lead: scientific computing in an engineering consultancy (simulations, numerical analysis,
# CFD / FEA), not web or backend development. Only Python is named.
COMPUTATIONAL_ENGINEER_DESC = (
    "Job Description We are seeking a talented Graduate Computational Engineer to join our "
    "organization in Cairo, Egypt. In this role, you will apply your computational expertise to "
    "develop, implement, and optimize algorithms and simulations that solve complex engineering "
    "problems. You will work with cutting-edge tools and technologies to model physical systems, "
    "analyze data, and contribute to innovative projects that drive our organization forward. "
    "Develop and implement computational models and simulations using industry-standard programming "
    "languages and scientific computing frameworks Analyze complex engineering problems and design "
    "efficient algorithms to solve them Perform numerical analysis and validation of computational "
    "results against theoretical predictions and experimental data Optimize code performance and "
    "ensure computational efficiency across various platforms and architectures Participate in code "
    "reviews and contribute to maintaining high standards of code quality and best practices "
    "Qualifications Strong proficiency in Python Proficiency in at least one programming language "
    "such as CSS, HTML and JavaScript Strong understanding of numerical analysis, algorithms, and "
    "computational mathematics Experience with computational modeling and simulation techniques "
    "Familiarity with version control systems, particularly Git Solid grasp of data analysis and "
    "visualization tools Ability to write clean, well-organized, and documented code "
    "**Preferred Qualifications:** Experience with high-performance computing (HPC) or parallel "
    "computing Knowledge of computational fluid dynamics (CFD) or finite element analysis (FEA) "
    "Familiarity with cloud computing platforms and distributed computing environments Previous "
    "internship or research experience in computational engineering or related fields Experience "
    "with scientific computing libraries and frameworks Understanding of software development best "
    "practices and agile methodologies"
)


def test_a_computational_engineer_is_another_kind_of_role():
    result = SIEVE.evaluate("Graduate Computational Engineer", "Egis in Africa",
                                  "Cairo, Cairo, Egypt", COMPUTATIONAL_ENGINEER_DESC)
    assert not result.accepted
    assert "Different kind of role" in result.reason
    assert SIEVE.is_title_acceptable("Graduate Software Engineer")[0]


def test_a_scientific_computing_entry_job_with_a_plain_title_is_not_a_lead():
    ok, reason = SIEVE.is_open_entry_role("Graduate Software Engineer", COMPUTATIONAL_ENGINEER_DESC)
    assert not ok
    assert "another stack" in reason


def test_one_other_language_alone_does_not_drop_an_entry_lead():
    description = ("Graduate program for fresh graduates. You will build REST APIs and web applications, "
                   "work with SQL databases and Git. Knowledge of any language such as Python is welcome.")
    assert SIEVE.is_open_entry_role("Graduate Software Engineer", description)[0]

# Real LinkedIn listing (Areeb Technology, Cairo, 2026-12-07), emailed by the private tool as an
# entry-level Egypt lead: a software testing job. "QC" was not a title word, and the description reads like web
# development (APIs, web applications, Git, SQL, JavaScript).
QC_ENGINEER_DESC = (
    "Role Overview: We are seeking a Software QC Engineer with hands-on experience in manual and "
    "automated testing across web and mobile applications. In this role, you will design and execute "
    "test cases, identify and report defects, and ensure software quality before release. You will also "
    "contribute to test automation and use AI-assisted tools to improve testing workflows. Job "
    "Responsibilities: Analyze requirements and user stories, then design clear test cases and test "
    "scenarios that cover positive, negative and edge cases. Execute manual functional, regression, "
    "smoke and exploratory testing on web and mobile apps and Report defects. Requirements Bachelor's "
    "degree in Computer Science, Information Technology, Engineering or a related field (or equivalent "
    "practical experience). 1–3 years of hands-on experience testing for different platform API, web "
    "applications and mobile apps. Solid understanding of the software testing life cycle (STLC), the "
    "SDLC and Agile/Scrum. Strong knowledge of testing types and techniques. Basic programming language "
    "knowledge in JavaScript or TypeScript. Experience with test automation frameworks such as "
    "Playwright or Selenium for web, or Appium for mobile. Experience with Git. Familiarity with CI/CD "
    "like (GitHub Actions, Azure DevOps). Understanding of SQL for data validation. Nice to Have "
    "Experience testing on real devices, cloud device farms (BrowserStack, LambdaTest or similar), "
    "emulators and simulators. ISTQB Foundation Level certification."
)


def test_a_qc_engineer_is_a_testing_role():
    result = SIEVE.evaluate("Software Engineer - QC", "Areeb Technology", "Cairo, Cairo, Egypt",
                                  QC_ENGINEER_DESC)
    assert not result.accepted
    assert "Different kind of role" in result.reason
    assert not SIEVE.is_title_acceptable("Quality Control Engineer")[0]
    assert not SIEVE.is_title_acceptable("Junior SDET")[0]


def test_a_testing_entry_job_with_a_plain_title_is_not_a_lead():
    ok, reason = SIEVE.is_open_entry_role("Junior Software Engineer", QC_ENGINEER_DESC)
    assert not ok
    assert "another stack" in reason


# Real LinkedIn listing (Henkel, Cairo, 2026-12-10), emailed by the private tool as an entry-level Egypt lead:
# low-code AI agents in Microsoft Copilot Studio and Power Platform.
COPILOT_STUDIO_DESC = (
    "About this Position Design, develop, and maintain enterprise AI agents using Microsoft Copilot "
    "Studio while providing technical guidance and support to business functions developing their own "
    "AI agents. What You´ll Do Design, develop, and implement AI agents using Microsoft Copilot Studio, "
    "including advanced agent capabilities, tools, actions, workflows, and orchestration patterns. "
    "Implement integrations with enterprise applications, knowledge sources, and backend services using "
    "connectors, APIs, and custom integrations. What makes you a good fit Bachelor’s degree in computer "
    "science, Information Systems, Engineering, Data Analytics, Business, or a related field. 1–3 years "
    "of experience in AI, business intelligence, or related data roles. Hands-on experience with "
    "Microsoft Copilot Studio and AI agent development, Familiarity with pro-code agent development, "
    "Microsoft 365 Agents SDK, and Visual Studio Code. Experience with Microsoft Power Platform and "
    "familiarity with Microsoft Azure services. Understanding of APIs, connectors, authentication "
    "mechanisms, and enterprise integrations."
)


def test_a_copilot_studio_engineer_is_a_low_code_role():
    result = SIEVE.evaluate("Copilot Studio Engineer", "Henkel", "Cairo, Cairo, Egypt",
                                  COPILOT_STUDIO_DESC)
    assert not result.accepted
    assert "Different kind of role" in result.reason
    assert not SIEVE.is_title_acceptable("Power Automate Developer")[0]


def test_a_copilot_studio_entry_job_with_a_plain_title_is_not_a_lead():
    ok, reason = SIEVE.is_open_entry_role("Junior Software Engineer", COPILOT_STUDIO_DESC)
    assert not ok
    assert "another stack" in reason


# Real LinkedIn listing (QuantumBlack, AI by McKinsey, Cairo, 2026-12-08), emailed by the private tool as a .NET job:
# C# and .NET sit side by side once, in a list of twenty technologies to pick "some of".
LANGUAGE_LIST_DESC = (
    "You will be part of the QuantumBlack Studio team in Cairo. This group brings together the best of "
    "McKinsey’s Tech & AI capabilities to help our clients use digital technology to transform their "
    "businesses. Your Qualifications and Skills Undergraduate or master’s degree; or equivalent "
    "experience Professional experience in software development, with significant full-stack web "
    "application development experience strongly preferred Demonstrated knowledge and hands-on "
    "experience across the full application stack with some of the following languages/frameworks: "
    "JavaScript, TypeScript, React, Angular, Vue, jQuery, Java, Sprint, C#, .NET, Node.js, SQL, MySQL, "
    "SQL Server, MongoDB, cloud-native databases, AWS, Azure, GCP, Jenkins, Docker, Circle CI, Travis"
)

# Real Talent.com listing (Coca-Cola Hellenic, New Cairo, 2026-12-04), emailed by the private tool as a .NET job:
# data engineering on Azure Databricks; .NET appears once, as an alternative to Scala.
AZURE_DATA_DESC = (
    "We are looking for a skilled Azure Developer with solid technical skills in Azure and good business "
    "acumen to join Coca-Cola Hellenic Digital & Technology Platform Services (DTPS) and be part of the "
    "Reporting Factory team. Build and maintain scalable ELT/ETL pipelines using Azure Data Factory and "
    "Azure Databricks. Develop data transformation logic and business rules using Python (PySpark) and "
    "Spark SQL. 3+ years of experience in data engineering with hands-on Azure experience (Azure Data "
    "Factory, Azure Data Lake Storage, Fabric). Preferred Skills & Experience Exposure to real-time or "
    "near-real-time streaming (Azure Event Hubs, Apache Kafka, Spark Streaming). Exposure to big data "
    "technologies such as Hadoop, Spark and Hive. Working knowledge of Scala or C#/.NET. Experience with "
    "Power BI and DAX for building analytical models and connecting to enterprise data."
)


@pytest.mark.parametrize("title, description", [
    ("Software Engineer II - QuantumBlack", LANGUAGE_LIST_DESC),
    ("Software Engineer I - QuantumBlack", LANGUAGE_LIST_DESC),
    ("Azure Developer", AZURE_DATA_DESC),
])
def test_dotnet_named_once_in_a_list_of_other_stacks_is_not_a_dotnet_role(title, description):
    ok, reason = SIEVE.is_stack_role(title, description)
    assert not ok
    assert "named once" in reason
    assert not SIEVE.evaluate(title, "Company", "Cairo, Cairo, Egypt", description).accepted


@pytest.mark.parametrize("description", [
    # one mention, no other stack beside it
    "Requirements: 2 years of experience with C#/.NET, SQL Server and REST APIs.",
    # other stacks in the same line, but .NET is named in two places
    "We build our services in C# and .NET. Experience with Java or Python is a plus. "
    "You will maintain .NET microservices and review code.",
    # a third family: real listing (Cigna, Dubai, 2026-12-11)
    "In-depth understanding of modern software development technologies like .Net 6, Angular, JQuery, "
    "Blazor. Good command in programming languages C# and PL/SQL is a must.",
])
def test_a_real_dotnet_requirement_still_counts(description):
    assert SIEVE.is_stack_role("Software Engineer", description)[0]


def test_one_other_stack_beside_it_still_counts():
    # Real listing (talabat, Dubai).
    description = "Solid backend experience, preferably with .NET, Golang or C#, and SQL databases."
    assert SIEVE.is_stack_role("Software Engineer", description)[0]


def test_two_names_of_one_other_stack_count_once():
    assert SIEVE.is_stack_role("Software Engineer", "Backend experience in C#/.NET; Java with Spring is fine too.")[0]
    # Android and iOS are one stack (mobile): a .NET MAUI job is still a .NET job.
    assert SIEVE.is_stack_role("Software Engineer", "You will build apps in C# and .NET MAUI for Android and iOS.")[0]


def test_the_list_rule_holds_for_any_stack_that_needs_two_names():
    java = make_sieve(stack="java", highlight_skills=[])
    ok, reason = java.is_stack_role("Software Engineer", "Experience in one of: Java, Spring, C#, .NET, Node.js or Python.")
    assert not ok and "Java is named once" in reason
    assert java.is_stack_role("Software Engineer", "We use Java and Spring Boot. Hibernate, Maven. Python is a plus.")[0]
    # One mention is enough for Python (min_families 1 in the catalog), list or not.
    python = make_sieve(stack="python", highlight_skills=[])
    assert python.is_stack_role("Software Engineer", "Experience in one of: Java, Spring, C#, .NET, Node.js or Python.")[0]


def test_the_new_reason_is_grouped_as_not_your_stack():
    from jobsieve.texts import rejection_group
    assert rejection_group(SIEVE.is_stack_role("Software Engineer II", LANGUAGE_LIST_DESC)[1]) == "not_stack"


def test_a_qa_profile_still_gets_testing_jobs():
    qa = make_sieve(stack=None, role="qa", highlight_skills=[])
    assert qa.is_title_acceptable("Quality Assurance Engineer")[0]
    assert qa.is_title_acceptable("Junior SDET")[0]
    assert qa.evaluate("QA Engineer", "Areeb Technology", "Cairo, Cairo, Egypt", QC_ENGINEER_DESC).accepted
    # "QC" alone is as often a factory as a test team: the QA role leaves it out.
    assert not qa.is_title_acceptable("QC Inspector")[0]


def test_a_developer_who_also_takes_qa_keeps_a_testing_entry_lead():
    both = make_sieve(also_accept_stacks=["qa"])
    assert both.is_open_entry_role("Junior Software Engineer", QC_ENGINEER_DESC)[0]
    assert both.is_title_acceptable("Junior SDET")[0]


# ------------------------------------------------------------------ Arabic listings

# Real listing (Riyadh, LinkedIn, 2026-12-15), refused for the wrong reason: the Arabic "and" is
# stuck to ASP.NET, and the years are a range.
ARABIC_BACKEND_DESC = (
    "المسؤوليات تطوير الخدمات الخلفية باستخدام C# وASP.NET Core. تصميم وتطوير واجهات REST APIs وضمان "
    "تكاملها مع الأنظمة الأخرى. تصميم وإدارة قواعد البيانات وتحسين أدائها باستخدام PostgreSQL. "
    "المؤهلات المطلوبة بكالوريوس في علوم الحاسب أو هندسة البرمجيات أو تخصص ذي صلة. "
    "خبرة عملية من 5 إلى 10 سنوات في تطوير الواجهات الخلفية. إجادة C# وASP.NET Core وEntity Framework "
    "Core وSQL وPostgreSQL. خبرة في Git وDocker وCI/CD والاختبارات الآلية."
)
ARABIC_BACKEND_TITLE = "مطور الواجهات الخلفية Backend Developer"


def test_arabic_and_stuck_to_a_technology_does_not_hide_it():
    sieve = make_sieve()
    assert set(sieve.stack_families(ARABIC_BACKEND_DESC)) == {"csharp", "aspnet", "efcore"}
    assert sieve.is_stack_role(ARABIC_BACKEND_TITLE, ARABIC_BACKEND_DESC)[0]
    assert sieve.mentions_stack("مطور برمجيات", "خبرة في SQL وC# وGit")
    assert sieve.title_names_stack("مطور ويب وASP.NET")
    # The same letter hides every stack, not only .NET.
    python = make_sieve(stack="python", highlight_skills=[])
    assert python.stack_families("إجادة SQL وPython وGit")


def test_arabic_listing_is_refused_for_its_years_not_for_its_stack():
    result = make_sieve().evaluate(ARABIC_BACKEND_TITLE, "Acme", "Riyadh, Saudi Arabia", ARABIC_BACKEND_DESC)
    assert not result.accepted
    assert result.reason == "Asks for 5+ years of experience"


def test_the_same_arabic_listing_for_a_junior_passes_with_its_skills():
    junior = ARABIC_BACKEND_DESC.replace("من 5 إلى 10 سنوات", "من سنة إلى 3 سنوات") + " معرفة بـAngular."
    result = make_sieve().evaluate(ARABIC_BACKEND_TITLE, "Acme", "Riyadh, Saudi Arabia", junior)
    assert result.accepted
    assert result.min_years == 1
    assert "Angular" in result.skills


@pytest.mark.parametrize("text, years", [
    ("خبرة من 10 إلى 15 سنة", 10),
    ("خبرة 5-7 سنوات", 5),
    ("خبرة خمس سنوات", 5),
    ("خبرة ثلاثة أعوام", 3),
    ("خبرة ثمانية سنوات", 8),
    ("خبرة ٥ سنوات", 5),
    ("الخبرة المطلوبة: 3 - 5 سنوات", 3),
    ("سنوات الخبرة: 5", 5),
    ("خبرة في ASP.NET Core لا تقل عن أربع سنوات", 4),
    ("خبرة سنتين", 2),
    ("سنة خبرة على الأقل", 1),
    ("5 سنوات خبرة في C# و 3 سنوات في Angular", 5),
])
def test_arabic_years_are_read(text, years):
    assert extract_min_years_required(text) == years


@pytest.mark.parametrize("text", [
    "خبرة في البرمجة. العمر من 22 إلى 30 سنة",  # an age
    "لدينا خبرة 8 سنوات في السوق",               # the company's own
    "خبرة في 4 مشاريع",
    "خبرة عامة في البرمجة",
    "خبرة من عام 2020",
    "لا يشترط خبرة",
])
def test_arabic_text_that_asks_for_no_years(text):
    assert extract_min_years_required(text) is None


def test_a_security_role_is_not_an_entry_level_lead():
    """Sent on 2026-11-19 to a junior .NET developer in Egypt."""
    ok, reason = make_sieve().is_title_acceptable("Cyber Security I Identity and Access Management Engineer, Cairo, Egypt")
    assert not ok
    assert reason == "Different kind of role: 'cyber security'"


# ------------------------------------------------------------------ office jobs abroad

# The wording of real listings on Arbeitnow, 2026-12-22, each an office or hybrid job: working from
# anywhere is a benefit of a few weeks a year, or a word in passing.
@pytest.mark.parametrize("location, description", [
    ("Rotterdam", "Flexible Work: Benefit from our hybrid work environment and the option to work from anywhere "
                  "for up to 4 weeks per year."),
    ("Berlin", "Work from anywhere in the world for 30 days per year. A hybrid setup."),
    ("London", "Work from Anywhere in the world - up to 15 days. Hybrid home/office."),
    ("London", "Come into the office 1 day per month. Plus 10 days a year to work from anywhere."),
    ("Amsterdam", "Up to 20 \u201cWork From Anywhere\u201d days annually to explore the world."),
    ("Paris", "Work from anywhere: Want to spend a month in Italy while working? You can."),
    ("Berlin", "Experience working with remote, worldwide teams."),
    ("London", "For certain roles, we can help with relocation from anywhere in the world."),
    ("Paris", "Our teams are located in Paris, Berlin and Egypt."),
    ("Paris", "This is not a remote role. Our offices are in Paris and Egypt."),
])
def test_an_office_job_abroad_is_not_opened_by_a_benefit(location, description):
    region, reason = SIEVE.classify_location(location, f"{description} {DOTNET_DESC}")
    assert region is None and "not stated as open to Egypt" in reason


@pytest.mark.parametrize("location, description", [
    ("Europe", "Work from anywhere: We're a remote-first company, so you can work from where you like."),
    ("Warsaw, Poland (remote)", "Work from anywhere, with the setup that suits you."),
    ("Paris", "This is a remote role. We hire globally."),
    ("Poland (remote)", "Candidates based in the MENA region are welcome."),
])
def test_a_remote_job_abroad_open_to_anyone_is_kept(location, description):
    assert SIEVE.classify_location(location, description)[0] == REGION_REMOTE


@pytest.mark.parametrize("benefit", [
    "Work from anywhere for 4 weeks a year.",
    "3 week work from anywhere policy.",
    "Plus 10 days a year to work from anywhere.",
])
def test_a_remote_job_abroad_is_not_opened_by_weeks_from_anywhere(benefit):
    assert SIEVE.classify_location("Germany (remote)", f"Fully remote in Germany. {benefit}")[0] is None
