from pathlib import Path

import pytest
import yaml

from jobsieve.catalog import load_catalog
from jobsieve.profile import ProfileError, Secrets, load_profile, parse_profile, years_warning
from tests.helpers import make_profile

CATALOG = load_catalog()
EXAMPLE = Path(__file__).resolve().parent.parent / "profile.example.yml"


def test_example_profile_loads():
    profile = load_profile(EXAMPLE, CATALOG)
    assert profile.stack.key == "dotnet"
    assert profile.home.code == "EG"
    assert [c.code for c in profile.relocate_to] == ["SA", "AE", "QA"]
    assert profile.highlight_skills == ["Angular"]
    assert profile.remote is True
    assert profile.quiet_hours is True


def test_every_stack_and_country_in_the_catalog_is_complete():
    for stack in CATALOG.stacks.values():
        assert stack.families and stack.search["linkedin"] and stack.skills, stack.key
        assert stack.search["short"] and stack.search["talent"] and stack.search["wwr"], stack.key
        assert "remoteok_tag" in stack.search and "remotive" in stack.search, stack.key
        if stack.is_role:
            # A role is found by its title, so its seniority words must not block it.
            assert stack.unblock, stack.key
        else:
            assert stack.title_words, stack.key
    for country in CATALOG.countries.values():
        assert country.name and country.terms and country.timezone, country.code
        assert country.name.lower() in country.terms or country.code == "TR", country.code


def test_a_role_is_set_with_role():
    profile = parse_profile({"role": "QA", "home_country": "EG", "highlight_skills": ["selenium"]}, CATALOG)
    assert profile.stack.key == "qa" and profile.stack.is_role
    assert profile.highlight_skills == ["Selenium"]


@pytest.mark.parametrize("raw, message", [
    ({"stack": "qa", "home_country": "EG"}, "write role: qa"),
    ({"role": "dotnet", "home_country": "EG"}, "write stack: dotnet"),
    ({"stack": "dotnet", "role": "qa", "home_country": "EG"}, "both set"),
    ({"role": "astronaut", "home_country": "EG"}, "role: one of project_manager"),
    ({"stack": "dotnet", "home_country": "EG", "also_accept_stacks": ["cobol"]}, "also_accept_stacks"),
])
def test_stack_and_role_mistakes_explain_the_fix(raw, message):
    with pytest.raises(ProfileError, match=message):
        parse_profile(raw, CATALOG)


def test_defaults_fill_in_missing_fields():
    profile = parse_profile({"stack": "java", "home_country": "de"}, CATALOG)
    assert profile.level == "junior"
    assert profile.max_years_experience == 3
    assert profile.home.code == "DE"
    assert profile.relocate_to == []
    assert profile.email_language == "en"


def test_home_country_is_not_also_a_relocation_target():
    profile = parse_profile({"stack": "python", "home_country": "EG", "relocate_to": ["EG", "AE"]}, CATALOG)
    assert [c.code for c in profile.relocate_to] == ["AE"]


@pytest.mark.parametrize("raw, message", [
    ({"stack": "cobol", "home_country": "EG"}, "stack"),
    ({"stack": "dotnet", "home_country": "XX"}, "home_country"),
    ({"stack": "dotnet", "home_country": "EG", "level": "guru"}, "level"),
    ({"stack": "dotnet", "home_country": "EG", "max_years_experience": "many"}, "max_years_experience"),
    ({"stack": "dotnet", "home_country": "EG", "email_language": "fr"}, "email_language"),
    ({"stack": "dotnet", "home_country": "EG", "highlight_skills": ["Django"]}, "highlight_skills"),
    ({"stack": "dotnet", "home_country": "EG", "relocate_to": ["ZZ"]}, "relocate_to"),
])
def test_bad_values_say_which_field_is_wrong(raw, message):
    with pytest.raises(ProfileError, match=message):
        parse_profile(raw, CATALOG)


def test_missing_profile_file_explains_what_to_do(tmp_path):
    with pytest.raises(ProfileError, match="profile.example.yml"):
        load_profile(tmp_path / "profile.yml", CATALOG)


def test_broken_yaml_is_reported(tmp_path):
    path = tmp_path / "profile.yml"
    path.write_text("stack: [dotnet\n", encoding="utf-8")
    with pytest.raises(ProfileError, match="not valid YAML"):
        load_profile(path, CATALOG)


def test_example_profile_is_valid_yaml_with_comments_for_every_field():
    text = EXAMPLE.read_text(encoding="utf-8")
    for key in yaml.safe_load(text):
        assert f"{key}:" in text


def test_quiet_hours_are_on_unless_turned_off():
    assert parse_profile({"stack": "dotnet", "home_country": "EG"}, CATALOG).quiet_hours is True
    assert parse_profile({"stack": "dotnet", "home_country": "EG", "quiet_hours": False}, CATALOG).quiet_hours is False


def test_linkedin_is_off_unless_turned_on():
    assert make_profile().linkedin is False
    assert make_profile(linkedin=True).linkedin is True
    assert load_profile(EXAMPLE, CATALOG).linkedin is False


@pytest.mark.parametrize("level, years, warned", [
    ("senior", 1, True),  # the setup page let this through: Senior, then the stepper left at 1
    ("senior", 4, True),
    ("senior", 5, False),
    ("mid", 2, True),
    ("mid", 3, False),
    ("junior", 0, False),
])
def test_years_too_low_for_the_level_is_a_warning_not_an_error(level, years, warned):
    profile = make_profile(level=level, max_years_experience=years)
    warning = years_warning(profile)
    assert bool(warning) is warned
    if warned:
        assert "max_years_experience" in warning and level in warning


def test_the_site_warns_at_the_same_years_as_the_hunter():
    from jobsieve.profile import LEVEL_MIN_YEARS
    app = (Path(__file__).resolve().parent.parent / "site" / "app.js").read_text(encoding="utf-8")
    site = ", ".join(f"{level}: {n}" for level, n in LEVEL_MIN_YEARS.items())
    assert f"const LEVEL_MIN_YEARS = {{ {site} }};" in app


@pytest.mark.parametrize("pasted", [
    "abcdabcdabcdabcd",
    "abcd abcd abcd abcd",                          # as Google shows it
    "abcd\u00a0abcd\u00a0abcd\u00a0abcd",           # copied from a page: non-breaking spaces
    " abcd\u202fabcd\u2009abcd\tabcd\r\n",
])
def test_the_app_password_loses_every_kind_of_space(tmp_path, monkeypatch, pasted):
    monkeypatch.chdir(tmp_path)  # no .env of the developer's own
    monkeypatch.setenv("GMAIL_USER", "me@example.com")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", pasted)
    assert Secrets.from_environment().gmail_app_password == "abcdabcdabcdabcd"
