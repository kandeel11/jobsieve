"""The searches each source runs, built from the profile."""

from jobsieve.sources import plan
from tests.helpers import make_profile

EGYPT = make_profile()


def test_linkedin_searches_home_first_then_remote_then_relocation():
    searches = plan.linkedin_searches(EGYPT)
    locations = [s.location for s in searches]
    assert locations[0] == "Egypt" and searches[0].pages == 2
    assert "Junior Software Engineer" in [s.keywords for s in searches if s.location == "Egypt"]
    remote = [s for s in searches if s.remote_only]
    assert [s.location for s in remote] == ["Europe, Middle East and Africa", "Worldwide"]
    assert remote[1].keywords.startswith("Junior ")
    assert locations.index("Saudi Arabia") > locations.index("Worldwide")
    assert len(searches) <= plan.MAX_LINKEDIN_SEARCHES


def test_linkedin_searches_follow_stack_level_and_remote():
    profile = make_profile(stack="java", home_country="DE", relocate_to=[], remote=False, level="mid",
                           max_years_experience=6, highlight_skills=[])
    searches = plan.linkedin_searches(profile)
    assert {s.location for s in searches} == {"Germany"}
    assert not any("Junior" in s.keywords for s in searches)
    assert any("Java" in s.keywords for s in searches)


def test_extra_search_terms_are_searched_at_home():
    searches = plan.linkedin_searches(make_profile(extra_search_terms=["Blazor"]))
    assert ("Blazor", "Egypt") in [(s.keywords, s.location) for s in searches]


def test_a_role_has_no_catch_all_software_engineer_search():
    profile = make_profile(stack=None, role="project_manager", highlight_skills=[])
    keywords = [s.keywords for s in plan.linkedin_searches(profile)]
    assert keywords[0] == "IT Project Manager" and "Junior Software Engineer" not in keywords
    assert "Junior IT Project Manager" in keywords  # the worldwide remote search
    assert "software engineer" not in [s.keywords for s in plan.workable_searches(profile)]


def test_talent_searches_use_the_country_sites():
    searches = plan.talent_searches(EGYPT)
    assert [s.country.talent_site for s in searches] == ["eg", "eg", "eg", "sa", "ae", "qa", "bh", "om"]
    # "c# developer" finds jobs the ".net developer" page misses (tried on real pages, 2026-12-11).
    assert [s.keywords for s in searches[:3]] == [".net developer", "asp.net", "c# developer"]
    # Jordan has no Talent.com site: nothing to search there. Kuwait had one, and all of it
    # answers 404 since 2026-12-21.
    assert plan.talent_searches(make_profile(home_country="JO", relocate_to=[])) == []
    assert plan.talent_searches(make_profile(home_country="KW", relocate_to=[])) == []


def test_workable_searches():
    searches = [(s.keywords, s.country.code) for s in plan.workable_searches(EGYPT)]
    assert searches[:3] == [(".net", "EG"), ("c#", "EG"), ("software engineer", "EG")]
    assert (".net", "SA") in searches


def test_company_boards_merge_catalog_remote_and_profile():
    boards = plan.company_boards(make_profile(companies={"greenhouse": ["mycompany"], "ashby": []}))
    assert "tamara" in boards["greenhouse"]  # catalog, Egypt
    assert "bitwarden" in boards["greenhouse"]  # remote .NET company
    assert "mycompany" in boards["greenhouse"]  # profile
    no_remote = plan.company_boards(make_profile(remote=False))
    assert "bitwarden" not in no_remote["greenhouse"]


def test_smartrecruiters_boards_read_each_company_in_its_countries():
    boards = plan.smartrecruiters_boards(make_profile(relocate_to=["AE"], companies={"smartrecruiters": ["acme"]}))
    assert boards["brimore"] == ["eg"]
    assert "ae" in boards["deliveryhero"] and "eg" in boards["deliveryhero"]
    assert boards["acme"] == ["eg", "ae"]


def test_google_queries():
    queries = plan.google_queries(EGYPT)
    assert queries[0].query == ".NET Developer in Egypt"
    assert queries[0].country == "eg" and queries[0].assume_country == "Egypt"
    assert queries[-1].query.endswith("Remote") and queries[-1].assume_country == ""
    assert len(queries) <= plan.MAX_GOOGLE_QUERIES


def test_every_country_and_stack_makes_a_plan():
    from tests.helpers import CATALOG
    for key, stack in CATALOG.stacks.items():
        kind = {"stack": None, "role": key} if stack.is_role else {"stack": key}
        for code in CATALOG.countries:
            profile = make_profile(**kind, home_country=code, relocate_to=[], highlight_skills=[])
            assert plan.linkedin_searches(profile)
            assert plan.workable_searches(profile)
            assert plan.google_queries(profile)
            assert plan.describe(profile)
