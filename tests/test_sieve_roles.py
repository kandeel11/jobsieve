"""Roles that are not programming: project manager, product manager, QA, DevOps, analysts,
designers. A role is recognised by its title, and its description has to read like tech work."""

import pytest

from jobsieve.texts import rejection_group
from tests.helpers import make_sieve


def role_sieve(role, **overrides):
    return make_sieve(stack=None, role=role, highlight_skills=[], **overrides)


PM = role_sieve("project_manager")
SOFTWARE_PM = ("We are looking for a project manager to run our agile software team: sprint planning, "
               "Jira, stakeholder updates and delivery of our web and mobile apps. 1-2 years of experience.")
BUILDING_PM = ("Manage the construction of residential villas, follow up with contractors and consultants, "
               "control the site budget and handover schedule. 2 years of experience.")


@pytest.mark.parametrize("title", [
    "Project Manager", "Junior Project Manager", "IT Project Manager", "Scrum Master",
    "Technical Project Manager", "Project Coordinator",
])
def test_project_manager_titles_pass(title):
    result = PM.evaluate(title, "Acme", "Cairo, Egypt", SOFTWARE_PM)
    assert result.accepted, result.reason
    assert "Agile" in result.skills and "Jira" in result.skills


@pytest.mark.parametrize("title, group", [
    ("Senior Project Manager", "seniority"),
    ("Project Manager - Construction", "role"),
    ("MEP Project Manager", "role"),
    ("Sales Manager", "role"),
    ("Account Manager", "not_stack"),
    ("Engineering Manager", "not_stack"),
    (".NET Developer", "not_stack"),
])
def test_project_manager_rejects_other_jobs(title, group):
    result = PM.evaluate(title, "Acme", "Cairo, Egypt", SOFTWARE_PM)
    assert not result.accepted
    assert rejection_group(result.reason) == group, result.reason


def test_a_project_manager_job_that_is_not_tech_work_is_rejected():
    result = PM.evaluate("Project Manager", "Acme Developments", "Cairo, Egypt", BUILDING_PM)
    assert not result.accepted
    assert rejection_group(result.reason) == "not_stack"


def test_without_a_description_only_a_title_that_says_tech_passes():
    """Live run: ae.talent.com gave no descriptions, and "Project Manager" at a tent maker and
    an insulation factory got through on the title alone."""
    assert PM.evaluate("IT Project Manager", "Acme", "Cairo, Egypt", "", description_missing=True).accepted
    assert PM.evaluate("Scrum Master", "Acme", "Cairo, Egypt", "", description_missing=True).accepted
    result = PM.evaluate("Project Manager", "Al Fares International Tents & Construction Metal LLC",
                         "Dubai, United Arab Emirates", "", description_missing=True)
    assert not result.accepted and not result.definitive  # tried again on the next run
    assert rejection_group(result.reason) == "not_stack"
    # A role with no context rule (DevOps) is clear from its title.
    assert role_sieve("devops").evaluate("DevOps Engineer", "Acme", "Cairo, Egypt", "").accepted


def test_a_role_named_only_in_the_description_does_not_count():
    """"You will work with the project manager" is in half of all developer ads."""
    dev_ad = "You will work closely with the project manager and the QA engineer on our .NET APIs."
    assert not PM.mentions_stack("Backend Developer", dev_ad)
    assert PM.mentions_stack("Scrum Master", "")
    assert not PM.is_developer_title("Backend Developer")
    assert PM.is_developer_title("IT Project Manager")


def test_seniority_still_applies_for_a_mid_level_project_manager():
    mid = role_sieve("project_manager", level="mid", max_years_experience=6)
    assert mid.evaluate("Project Manager", "Acme", "Cairo, Egypt", SOFTWARE_PM).accepted
    assert not mid.evaluate("Head of Projects", "Acme", "Cairo, Egypt", SOFTWARE_PM).accepted


QA = role_sieve("qa")
QA_AD = "Write test cases, report bugs in Jira, automate web tests with Selenium and Postman. 1 year of experience."


@pytest.mark.parametrize("title", ["QA Engineer", "Software Tester", "Test Automation Engineer", "Junior SDET",
                                   "Quality Assurance Engineer", "Manual Tester",
                                   # Live run: dropped as "another stack" for the word Python.
                                   "UI Automation Engineer with Python and Networking"])
def test_qa_titles_pass(title):
    result = QA.evaluate(title, "Acme", "Cairo, Egypt", QA_AD)
    assert result.accepted, result.reason
    assert "Selenium" in result.skills


@pytest.mark.parametrize("title", ["QC Engineer - Food Production", "Quality Assurance Specialist - Pharmaceutical",
                                   # Live run, WeWorkRemotely: a nursing job reached a QA digest.
                                   "Registered Nurse (RN) Medicare Quality Assurance Reviewer",
                                   "QA/QC Civil Engineer", "Textile Quality Inspector"])
def test_factory_quality_jobs_are_not_software_qa(title):
    assert not QA.evaluate(title, "Acme", "Cairo, Egypt", QA_AD).accepted


def test_a_qa_ad_about_a_factory_line_is_rejected():
    factory = "Inspect raw materials and finished goods on the production line, apply GMP and ISO standards."
    result = QA.evaluate("Quality Assurance Engineer", "Acme Foods", "Cairo, Egypt", factory)
    assert not result.accepted and rejection_group(result.reason) == "not_stack"


@pytest.mark.parametrize("role, title, accepted", [
    ("devops", "DevOps Engineer", True),
    ("devops", "Junior Cloud Engineer", True),
    ("devops", "Site Reliability Engineer (SRE)", True),
    ("devops", "Senior DevOps Engineer", False),
    ("devops", "Cloud Security Engineer", False),
    ("data_analyst", "Data Analyst", True),
    ("data_analyst", "Power BI Developer", True),
    ("data_analyst", "Business Analyst", False),
    ("data_analyst", "Financial Analyst", False),
    ("business_analyst", "Business Analyst", True),
    ("business_analyst", "IT Business Analyst", True),
    ("business_analyst", "Financial Business Analyst", False),
    ("business_analyst", "Data Analyst", False),
    ("designer", "UI/UX Designer", True),
    ("designer", "Product Designer", True),
    ("designer", "Interior Designer", False),
    ("designer", "Graphic Designer", False),
    ("product_manager", "Product Manager", True),
    ("product_manager", "Associate Product Manager", True),
    ("product_manager", "Product Owner", True),
    ("product_manager", "Product Manager - Pharma", False),
    # Live run: a bank's financial products are not tech products.
    ("product_manager", "Product Manager - Fixed Income", False),
    ("product_manager", "Product Manager - Home Finance", False),
    ("product_manager", "Product Manager - Fintech", True),
    ("product_manager", "Principle Product Manager, Casino", False),  # live run, Talent.com UAE
    ("product_manager", "Project Manager", False),
])
def test_each_role_knows_its_titles(role, title, accepted):
    ad = ("Join our digital product team building a SaaS platform and mobile app: requirements, user stories, "
          "Jira, SQL and dashboards, working with developers in agile sprints. 1 year of experience.")
    result = role_sieve(role).evaluate(title, "Acme", "Cairo, Egypt", ad)
    assert result.accepted is accepted, result.reason


def test_a_brand_product_manager_at_a_drug_company_is_not_a_tech_job():
    pharma = "Plan the marketing of our cardiology brands, train medical reps and track market share."
    result = role_sieve("product_manager").evaluate("Product Manager", "Acme Pharma", "Cairo, Egypt", pharma)
    assert not result.accepted


def test_a_role_has_no_entry_level_catch_all():
    """The "entry-level job naming no stack" path is for developers: a role must be in the title."""
    result = PM.evaluate("Graduate Trainee", "Acme", "Cairo, Egypt", "Fresh graduates welcome. Agile software team.")
    assert not result.accepted


# --------------------------------------------------------------------------- developers

DOTNET = make_sieve()


@pytest.mark.parametrize("title", ["QA Engineer", "Project Manager", "UI/UX Designer", "DevOps Engineer"])
def test_a_developer_profile_still_skips_roles(title):
    assert not DOTNET.evaluate(title, "Acme", "Cairo, Egypt", QA_AD).accepted


def test_also_accept_stacks_counts_the_other_stack_in_the_title():
    """A .NET developer who also takes React jobs: "React Developer" used to pass the title
    gate and then fail for not naming .NET."""
    full_stack = make_sieve(also_accept_stacks=["frontend"])
    react_ad = "Build our dashboard with React, TypeScript and REST APIs. 1 year of experience."
    assert full_stack.evaluate("React Developer", "Acme", "Cairo, Egypt", react_ad).accepted
    assert not DOTNET.evaluate("React Developer", "Acme", "Cairo, Egypt", react_ad).accepted


def test_a_developer_can_also_accept_a_role():
    with_qa = make_sieve(also_accept_stacks=["qa"])
    assert with_qa.evaluate("QA Engineer", "Acme", "Cairo, Egypt", QA_AD).accepted
    assert with_qa.evaluate("Junior .NET Developer", "Acme", "Cairo, Egypt",
                            "C#, ASP.NET Core and SQL Server. 1 year of experience.").accepted
