"""Source parsers, run on real pages and API answers saved in tests/fixtures/."""

import datetime

from jobsieve.profile import Secrets
from jobsieve.sieve import REGION_HOME, REGION_RELOCATION, REGION_REMOTE
from jobsieve.sources import base, collect, company_boards, google_jobs, linkedin, remote_boards, talent
from jobsieve.sources.base import STATUS_FAILED, STATUS_OK, STATUS_PARTIAL, STATUS_SKIPPED, SourceHealth
from tests.helpers import fixture_json, fixture_text, make_context, make_sieve

CTX = make_context()


def context_from(cutoff: datetime.datetime, **overrides):
    ctx = make_context(lookback_hours=0, **overrides)
    ctx.now = cutoff
    return ctx


class _Resp:
    def __init__(self, data=None, text=""):
        self._data = data
        self.text = text

    def json(self):
        return self._data


# ------------------------------------------------------------------ source health

def test_health_separates_partial_from_failed():
    health = SourceHealth()
    health.record("LinkedIn", STATUS_PARTIAL, 63, "63 jobs, 1 of 10 searches failed")
    health.record("Remotive", STATUS_OK, 1)
    assert [e["name"] for e in health.problems] == ["LinkedIn"]
    assert health.failures == []  # a partial result must not trigger the alert email
    assert not health.all_failed


def test_all_failed_ignores_skipped_sources():
    health = SourceHealth()
    health.record("LinkedIn", STATUS_FAILED, 0, "HTTP 429")
    health.record("Google Jobs", STATUS_SKIPPED, note="no API key")
    assert health.all_failed
    assert [e["name"] for e in health.failures] == ["LinkedIn"]


def test_health_text_shows_counts_and_reasons():
    health = SourceHealth()
    health.record("LinkedIn", STATUS_OK, 40)
    health.record("RemoteOK", STATUS_FAILED, 0, "HTTP 403")
    text = health.as_text()
    assert "LinkedIn: 40" in text
    assert "RemoteOK: HTTP 403" in text


def test_record_requests_picks_the_status():
    health = SourceHealth()
    health.record_requests("A", 5, [], 3)
    health.record_requests("B", 2, ["x / Egypt: HTTP 503"], 3)
    health.record_requests("C", 0, ["x: HTTP 403", "y: HTTP 403"], 2)
    health.record_requests("D", 0, [], 3, empty_note="returned no jobs")
    assert [(e["name"], e["status"]) for e in health.entries] == [
        ("A", STATUS_OK), ("B", STATUS_PARTIAL), ("C", STATUS_FAILED), ("D", STATUS_PARTIAL)]
    assert health.entries[2]["note"] == "HTTP 403"


# ------------------------------------------------------------------ LinkedIn

LINKEDIN_CARD = """
<li><div class="base-card" data-entity-urn="urn:li:jobPosting:4012345678">
  <h3 class="base-search-card__title"> Junior .NET Developer </h3>
  <h4 class="base-search-card__subtitle"><a>Acme</a></h4>
  <span class="job-search-card__location">Cairo, Egypt</span>
  <time datetime="2026-12-03">1 day ago</time>
</div></li>
<li><div class="base-card"><h3 class="base-search-card__title">No id</h3></div></li>
"""


def test_linkedin_search_card_becomes_a_candidate():
    [job] = linkedin.parse_search_page(LINKEDIN_CARD)
    assert job["id"] == "linkedin:4012345678"
    assert job["title"] == "Junior .NET Developer"
    assert job["company"] == "Acme"
    assert job["location"] == "Cairo, Egypt"
    assert job["posted_date"] == "2026-12-03"
    assert job["url"] == "https://www.linkedin.com/jobs/view/4012345678/"
    assert "description" not in job


def test_linkedin_posting_description():
    page = '<div class="show-more-less-html__markup"><p>Build APIs</p><ul><li>C#</li></ul></div>'
    assert linkedin.parse_posting(page) == "Build APIs C#"
    assert linkedin.parse_posting("<html>blocked</html>") == ""


def test_linkedin_reports_a_block_page_that_answers_200(monkeypatch):
    monkeypatch.setattr(base, "http_get", lambda url, **kw: (_Resp(text="<html></html>"), ""))
    monkeypatch.setattr(base, "pause", lambda seconds: None)
    ctx = make_context()
    assert linkedin.scrape(ctx, session=None) == []
    assert ctx.health.entries[0]["status"] == STATUS_PARTIAL


# ------------------------------------------------------------------ Talent.com

def _talent_cards(ctx=CTX):
    return talent.parse_search(fixture_text("talent_search.html"), "eg", ctx)


def test_talent_search_page_becomes_candidates():
    jobs = _talent_cards()
    assert [j["title"] for j in jobs] == [
        "IBM BPM Developer", "Creative Frontend Developer", "Senior Oracle PaaS Developer Technical Consultant"]
    first = jobs[0]
    assert first["id"] == "talent:648935540663910643"
    assert first["source"] == "Talent.com"
    assert first["company"] == "MigrationIT"
    assert first["posted_date"] == "2026-12-04T05:59:34Z"
    assert first["url"] == "https://eg.talent.com/view?id=648935540663910643"
    assert "description" not in first


def test_talent_country_codes_are_spelled_out_in_any_case():
    # Real locations from the page: "Cairo, C, eg" and a bare "EG".
    assert [j["location"] for j in _talent_cards()] == ["Cairo, C, Egypt", "Egypt", "Cairo, Egypt"]
    assert talent.location("Riyadh, Riyadh Region, SA", CTX) == "Riyadh, Riyadh Region, Saudi Arabia"
    assert talent.location("Berlin, BE, de", CTX) == "Berlin, BE, Germany"


def test_talent_unknown_country_code_never_reads_as_home():
    location = talent.location("Springfield, XY, ZZ", CTX)
    assert location == "Springfield, XY, ZZ"
    assert CTX.sieve.classify_location(location)[0] is None


def test_talent_loose_search_matches_are_dropped_by_the_title_gate():
    titles = {j["title"]: CTX.sieve.is_title_acceptable(j["title"])[0] for j in _talent_cards()}
    assert titles["IBM BPM Developer"] is False
    assert titles["Senior Oracle PaaS Developer Technical Consultant"] is False


def test_talent_job_page_gives_the_full_description():
    description = talent.parse_job_page(fixture_text("talent_job.html"))
    assert description.startswith("Key Responsibilities:")
    assert "C#/.NET" in description
    assert "<" not in description


def test_talent_uae_job_page_has_no_job_data_but_still_gives_the_description():
    """ae.talent.com pages carry no schema.org JobPosting. Every UAE job used to be judged on
    its title alone, so "Project Manager" at a construction firm got through."""
    description = talent.parse_job_page(fixture_text("talent_ae_job_page.html"))
    assert description.startswith("AIQU in Dubai is seeking an experienced IT Project Manager")
    assert "الوصف" not in description  # the label above the text
    pm = make_sieve(stack=None, role="project_manager", highlight_skills=[])
    result = pm.evaluate("Dubai IT Project Manager - Software Dev & Govt", "AIQU", "United Arab Emirates", description)
    assert not result.accepted and result.reason == "Asks for 8+ years of experience"


def test_talent_job_page_without_job_data_gives_nothing():
    assert talent.parse_job_page("<html><body>Just a moment...</body></html>") == ""
    assert talent.parse_job_page('<script type="application/ld+json">{bad json</script>') == ""


def test_talent_job_with_full_description_passes_the_filters():
    description = talent.parse_job_page(fixture_text("talent_job.html"))
    result = CTX.sieve.evaluate("Full Stack Developer (.Net)", "RayaCX", "Cairo, Egypt", description)
    assert result.accepted, result.reason
    assert result.region == REGION_HOME


def test_talent_is_skipped_when_no_country_has_a_site(monkeypatch):
    ctx = make_context(home_country="JO", relocate_to=[])
    assert talent.scrape(ctx) == []
    assert ctx.health.entries[0]["status"] == STATUS_SKIPPED


# ------------------------------------------------------------------ remote boards

def _himalayas_jobs(cutoff=datetime.datetime(2020, 1, 1, tzinfo=datetime.timezone.utc), home="Egypt"):
    return remote_boards.parse_himalayas(fixture_json("himalayas_search.json"), cutoff, home)


def test_himalayas_response_becomes_candidates():
    job = {j["title"]: j for j in _himalayas_jobs()}["C# developer"]
    assert job["id"] == "himalayas:hivex/c-developer-5324365700"
    assert job["company"] == "Hivex"
    assert job["remote_hint"] is True
    assert job["url"].startswith("https://himalayas.app/companies/hivex/jobs/")
    assert job["posted_date"].startswith("2026-")
    assert "<p>" not in job["description"] and len(job["description"]) > 200


def test_himalayas_job_not_open_to_your_country_is_dropped():
    # Real listing: "Senior .Net Developer" at Baufest, open to Argentina only.
    assert "Senior .Net Developer" not in {j["title"] for j in _himalayas_jobs()}


def test_himalayas_country_list_never_reads_as_home_or_relocation():
    # Real listings: Honeycomb is open to 148 countries, Lamdax to Egypt and Saudi Arabia.
    jobs = {j["title"]: j for j in _himalayas_jobs()}
    for title in ("Forward Deploy Engineer - EMEA", "AI Engineer"):
        region, _ = CTX.sieve.classify_location(jobs[title]["location"], "", remote_hint=True)
        assert region == REGION_REMOTE, title


def test_himalayas_home_only_and_worldwide_jobs_are_placed():
    jobs = {j["title"]: j for j in _himalayas_jobs()}
    assert CTX.sieve.classify_location(jobs["Software Engineer (Remotely)"]["location"])[0] == REGION_HOME
    assert CTX.sieve.classify_location(jobs["C# developer"]["location"], "", remote_hint=True)[0] == REGION_REMOTE


def test_himalayas_follows_the_home_country():
    assert remote_boards.himalayas_location(["Egypt", "Germany"], "Germany") == "Remote"
    assert remote_boards.himalayas_location(["Germany"], "Germany") == "Germany (remote)"
    assert remote_boards.himalayas_location(["Egypt"], "Germany") is None


def test_himalayas_old_jobs_are_dropped():
    newest = max(j["pubDate"] for j in fixture_json("himalayas_search.json")["jobs"])
    cutoff = datetime.datetime.fromtimestamp(newest + 1, datetime.timezone.utc)
    assert _himalayas_jobs(cutoff) == []


def test_himalayas_worldwide_csharp_job_passes_the_filters():
    job = {j["title"]: j for j in _himalayas_jobs()}["C# developer"]
    result = CTX.sieve.evaluate(job["title"], job["company"], job["location"], job["description"], remote_hint=True)
    assert result.accepted, result.reason
    assert result.region == REGION_REMOTE


def test_remotive_and_remoteok_keep_recent_jobs():
    cutoff = datetime.datetime(2026, 12, 1, tzinfo=datetime.timezone.utc)
    remotive = remote_boards.parse_remotive({"jobs": [
        {"id": 1, "title": "C# Developer", "company_name": "A", "candidate_required_location": "Worldwide",
         "publication_date": "2026-12-03T10:00:00", "url": "https://remotive.com/1", "description": "<p>.NET</p>"},
        {"id": 2, "title": "Old", "publication_date": "2026-11-01T10:00:00"},
    ]}, cutoff)
    assert [j["id"] for j in remotive] == ["remotive:1"]
    assert remotive[0]["description"] == ".NET" and remotive[0]["remote_hint"]
    remoteok = remote_boards.parse_remoteok([
        {"legal": "notice"},
        {"id": 7, "epoch": cutoff.timestamp() + 60, "position": "Backend .NET", "company": "B",
         "tags": ["c#", "dotnet"], "url": "https://remoteok.com/7"},
        {"id": 8, "epoch": cutoff.timestamp() - 60, "position": "Old"},
    ], cutoff)
    assert [j["id"] for j in remoteok] == ["remoteok:7"]
    assert remoteok[0]["description"].endswith("c# dotnet")


WWR_FEED = """<?xml version="1.0"?><rss><channel>
<item><title>Acme: C# Backend Developer</title><link>https://weworkremotely.com/remote-jobs/acme-c</link>
<pubDate>Thu, 03 Dec 2026 10:00:00 +0000</pubDate><region>Anywhere in the World</region>
<description>&lt;p&gt;ASP.NET Core and C#&lt;/p&gt;</description></item>
<item><title>Beta: Rails Developer</title><link>https://weworkremotely.com/remote-jobs/beta</link>
<pubDate>Thu, 03 Dec 2026 10:00:00 +0000</pubDate><description>Ruby on Rails</description></item>
</channel></rss>"""


def test_weworkremotely_splits_company_and_keeps_your_stack():
    ctx = context_from(datetime.datetime(2026, 12, 1, tzinfo=datetime.timezone.utc))
    [job] = remote_boards.parse_wwr_feed(WWR_FEED, ctx)
    assert job["company"] == "Acme" and job["title"] == "C# Backend Developer"
    assert job["location"] == "Anywhere in the World"
    assert job["id"].startswith("wwr:")


def test_markup_escaped_twice_is_read_as_text():
    # Arbeitnow passes some companies' descriptions on escaped (IDnow, 2026-12-22). A tag left
    # between the number and the word would hide the years from the filter.
    escaped = "&lt;p&gt;You bring &lt;strong&gt;5+&lt;/strong&gt; years of experience &amp;amp; React.&lt;/p&gt;"
    assert base.html_to_text(escaped) == "You bring 5+ years of experience & React."
    assert base.html_to_text("<p>Use List&lt;T&gt; and 5 &lt; 6.</p>") == "Use List<T> and 5 < 6."


def test_arbeitnow_keeps_only_your_stack():
    data = {"data": [
        {"slug": "a", "title": "Junior .NET Developer", "company_name": "A", "location": "Berlin",
         "description": "C# and ASP.NET Core", "tags": [], "created_at": 0, "url": "https://arbeitnow.com/a"},
        {"slug": "b", "title": "Lagerhelfer", "description": "Warehouse", "tags": [], "created_at": 0},
    ]}
    assert [j["id"] for j in remote_boards.parse_arbeitnow(data, CTX)] == ["arbeitnow:a"]


# ------------------------------------------------------------------ company boards

def test_workable_search_becomes_candidates():
    jobs = {j["title"]: j for j in company_boards.parse_workable(fixture_json("workable_search.json"), CTX)}
    job = jobs["Senior Software Developer"]
    assert job["id"] == "workable:d5ba6efe-95b5-47e4-b850-a598d7875f83"
    assert job["company"] == "Arpu Telecommunication Services"
    assert job["location"] == "Cairo, Egypt"
    assert job["url"].startswith("https://jobs.workable.com/view/")
    assert "<" not in job["description"] and len(job["description"]) > 200


def test_workable_loose_matches_outside_home_are_dropped():
    # Real result for ".net" in the UAE: a cardiac surgeon. The .NET job next to it stays.
    titles = {j["title"] for j in company_boards.parse_workable(fixture_json("workable_search.json"), CTX)}
    assert not any("Surgeon" in title for title in titles)
    assert "Senior .NET AI Developer" in titles


def test_workable_remote_new_grad_job_at_home_is_a_possible_lead():
    # Real listing: Bask Health, remote in Egypt, names no stack.
    jobs = {j["title"]: j for j in company_boards.parse_workable(fixture_json("workable_search.json"), CTX)}
    job = jobs["Backend Engineer, New Grad"]
    assert job["location"] == "Egypt (remote)"
    result = CTX.sieve.evaluate(job["title"], job["company"], job["location"], job["description"])
    assert result.accepted, result.reason
    assert result.region == REGION_HOME
    assert result.stack_not_named


def test_workable_old_jobs_are_dropped():
    ctx = context_from(datetime.datetime(2026, 12, 1, tzinfo=datetime.timezone.utc))
    titles = {j["title"] for j in company_boards.parse_workable(fixture_json("workable_search.json"), ctx)}
    assert titles == {"Senior Software Developer", "Backend Engineer, New Grad"}


def test_greenhouse_board_keeps_stack_jobs_and_jobs_at_home():
    # Real Tamara and Bitwarden listings: an accountant in Dubai is dropped, a Cairo job and
    # a job that names .NET are kept for the sieve to judge.
    jobs = company_boards.parse_greenhouse(fixture_json("greenhouse_board.json"), "tamara", CTX)
    assert [j["title"] for j in jobs] == ["Collections Advisor", "Engineer - SDET ( Regression Testing)"]
    cairo = jobs[0]
    assert cairo["id"].startswith("greenhouse:tamara:")
    assert cairo["company"] == "Tamara"
    assert CTX.sieve.classify_location(cairo["location"])[0] == REGION_HOME
    assert "&lt;" not in cairo["description"] and "<p>" not in cairo["description"]
    assert not CTX.sieve.evaluate(cairo["title"], cairo["company"], cairo["location"], cairo["description"]).accepted


def test_ashby_office_name_is_read_from_the_postal_address():
    jobs = {j["title"]: j for j in company_boards.parse_ashby(fixture_json("ashby_board.json"), "thndr", CTX)}
    assert "Head of Brokerage - KSA" not in jobs
    job = jobs["Senior Backend Engineer - Feed Squad"]
    assert job["location"] == "Cairo, Egypt"
    assert job["company"] == "Thndr"
    assert job["url"].startswith("https://jobs.ashbyhq.com/thndr/")


def test_company_boards_report_each_source(monkeypatch):
    def fake_get(url, **kwargs):
        if "workable" in url:
            return _Resp(fixture_json("workable_search.json")), ""
        if "greenhouse" in url:
            return None, "HTTP 503"
        if "smartrecruiters" in url:
            return _Resp({"content": []}), ""
        return (_Resp(fixture_json("ashby_board.json")), "") if "thndr" in url else (None, "HTTP 404")

    monkeypatch.setattr(base, "http_get", fake_get)
    monkeypatch.setattr(base, "pause", lambda seconds: None)
    ctx = make_context()
    jobs = [job for _, scrape in company_boards.BOARDS for job in scrape(ctx)]
    assert len({j["id"] for j in jobs}) == len(jobs)
    statuses = {entry["name"]: entry["status"] for entry in ctx.health.entries}
    assert statuses == {"Workable": STATUS_OK, "Greenhouse": STATUS_FAILED, "Ashby": STATUS_PARTIAL,
                        "SmartRecruiters": STATUS_OK}


def test_smartrecruiters_list_keeps_recent_developer_titles():
    # Real Delivery Hero (talabat) postings in the UAE: senior and non-developer titles are
    # dropped before any description is fetched.
    data = fixture_json("smartrecruiters_postings.json")
    jobs = company_boards.parse_smartrecruiters_postings(data, "deliveryhero", CTX)
    assert [j["title"] for j in jobs] == ["Software Engineer l - Backend (DMarts Network Management)",
                                         "Software Engineer ll - Backend (DMarts Network Management)"]
    job = jobs[0]
    assert job["id"] == "smartrecruiters:deliveryhero:744000162723199"
    assert job["company"] == "Delivery Hero"
    assert job["location"] == "Dubai, United Arab Emirates"
    assert job["ref"].startswith("https://api.smartrecruiters.com/")
    ctx = context_from(datetime.datetime(2026, 11, 20, tzinfo=datetime.timezone.utc))
    assert len(company_boards.parse_smartrecruiters_postings(data, "deliveryhero", ctx)) == 1


def test_smartrecruiters_location_is_tidied():
    assert company_boards.smartrecruiters_location({"fullLocation": "Maadi, , Egypt", "country": "eg"}, CTX) == "Maadi, Egypt"
    assert company_boards.smartrecruiters_location({"fullLocation": "", "country": "eg", "remote": True}, CTX) == "Egypt (remote)"


def test_smartrecruiters_detail_gives_description_and_public_link():
    description, url = company_boards.parse_smartrecruiters_detail(fixture_json("smartrecruiters_posting.json"))
    assert url.startswith("https://jobs.smartrecruiters.com/DeliveryHero/744000162723199")
    assert "<" not in description and len(description) > 300


def test_smartrecruiters_reads_descriptions_within_the_budget(monkeypatch):
    calls = []

    def fake_get(url, **kwargs):
        calls.append(url)
        if "/postings?" in url:
            return _Resp(fixture_json("smartrecruiters_postings.json") if "country=ae" in url else {"content": []}), ""
        return _Resp(fixture_json("smartrecruiters_posting.json")), ""

    monkeypatch.setattr(base, "http_get", fake_get)
    monkeypatch.setattr(base, "pause", lambda seconds: None)
    monkeypatch.setattr(company_boards, "SMARTRECRUITERS_MAX_DETAILS", 1)
    ctx = make_context(relocate_to=["AE"])
    jobs = company_boards.scrape_smartrecruiters(ctx)
    assert sum("/postings/" in url for url in calls) == 1
    assert [j["title"] for j in jobs] == ["Software Engineer l - Backend (DMarts Network Management)"]
    assert jobs[0]["url"].startswith("https://jobs.smartrecruiters.com/DeliveryHero/")
    assert ctx.health.entries[0]["status"] == STATUS_OK


def test_smartrecruiters_talabat_junior_job_open_to_dotnet_passes():
    # Real listing (talabat, Dubai): "preferably with .NET, Golang or C#".
    description, _ = company_boards.parse_smartrecruiters_detail(fixture_json("smartrecruiters_posting.json"))
    result = CTX.sieve.evaluate("Software Engineer l - Backend (DMarts Network Management)", "Delivery Hero",
                                "Dubai, United Arab Emirates", description)
    assert result.accepted, result.reason
    assert result.region == REGION_RELOCATION


# ------------------------------------------------------------------ Google Jobs

def test_city_in_arabic_with_site_suffix_is_read_as_home():
    # Real result: no country, and the site name glued to the city.
    location = google_jobs.location({"job_location": "مدينة ٦ أكتوبر • عبر Wuzzuf"}, CTX, assume_country="Egypt")
    assert "Wuzzuf" not in location
    assert CTX.sieve.classify_location(location)[0] == REGION_HOME


def test_google_country_code_is_expanded():
    assert google_jobs.location({"job_location": "Cairo", "job_country": "EG"}, CTX) == "Cairo, Egypt"


def test_unknown_city_falls_back_to_the_country_the_query_asked_for():
    assert google_jobs.location({"job_city": "Obour"}, CTX, assume_country="Egypt") == "Obour, Egypt"


def test_a_relocation_result_is_not_relabelled_as_home():
    location = google_jobs.location({"job_location": "Riyadh", "job_country": "SA"}, CTX, assume_country="Egypt")
    assert location == "Riyadh, Saudi Arabia"


def test_no_assumed_country_leaves_an_unknown_location_alone():
    assert google_jobs.location({"job_location": "Lisbon"}, CTX) == "Lisbon"


def test_google_jobs_is_read_on_the_first_run_of_the_day_only():
    assert google_jobs.due({}, "2026-11-14")
    assert not google_jobs.due({"last_google_jobs_date": "2026-11-14"}, "2026-11-14")
    assert google_jobs.due({"last_google_jobs_date": "2026-11-13"}, "2026-11-14")


def test_google_jobs_without_a_key_is_skipped():
    ctx = make_context()
    assert google_jobs.scrape(ctx) == []
    assert ctx.health.entries[0]["status"] == STATUS_SKIPPED


def test_google_jobs_asks_for_the_week_on_a_first_run(monkeypatch):
    # The API takes all, today, 3days, week or month.
    def asked(hours):
        params = []
        monkeypatch.setattr(base, "http_get", lambda url, **kw: params.append(kw["params"]) or (_Resp({"data": {"jobs": []}}), ""))
        ctx = make_context(lookback_hours=hours)
        ctx.secrets = Secrets(jsearch_key="not-a-real-key")
        google_jobs.scrape(ctx)
        return {p["date_posted"] for p in params}
    assert asked(24) == {"3days"}
    assert asked(168) == {"week"}


def test_boards_keep_jobs_up_to_a_day_older_than_the_look_back():
    def days_kept(hours):
        ctx = make_context(lookback_hours=hours)
        return (ctx.now - ctx.cutoff) / datetime.timedelta(days=1)
    assert days_kept(24) == 2
    assert days_kept(168) == 8  # a first run, not two weeks


# ------------------------------------------------------------------ one source that breaks

def test_a_source_that_breaks_does_not_cost_you_the_others(monkeypatch, capsys):
    """A site that changes its answer can break its reader. The run goes on without it, and it
    is reported by name, with the place in the code and not the error's text."""
    def breaks(ctx, *args):
        raise KeyError("https://example.com/?key=not-a-real-secret")

    def works(name):
        def scrape(ctx, *args):
            ctx.health.record(name, STATUS_OK, 1)
            return [base.job(name, f"{name}:1", "1", ".NET Developer", "Acme", "Cairo, Egypt", "https://example.com/1")]
        return scrape

    monkeypatch.setattr(talent, "scrape", breaks)
    monkeypatch.setattr(remote_boards, "REMOTE_ONLY", [("Remotive", breaks), ("Himalayas", works("Himalayas"))])
    monkeypatch.setattr(remote_boards, "scrape_arbeitnow", works("Arbeitnow"))
    monkeypatch.setattr(company_boards, "BOARDS", [("Workable", breaks), ("Ashby", works("Ashby"))])
    ctx = make_context()
    jobs = collect(ctx, session=None, google_skip_reason="skipped this run")
    assert [job["source"] for job in jobs] == ["Himalayas", "Arbeitnow", "Ashby"]
    assert [entry["name"] for entry in ctx.health.failures] == ["Talent.com", "Remotive", "Workable"]
    assert ctx.health.failures[0]["note"].startswith("KeyError in test_sources.py:")
    assert "not-a-real-secret" not in capsys.readouterr().out
    assert not ctx.health.all_failed


def test_every_source_is_reported_once_and_by_its_own_name(monkeypatch):
    """Each real reader runs against a site that answers nothing."""
    monkeypatch.setattr(base, "http_get", lambda url, **kwargs: (None, "HTTP 503"))
    monkeypatch.setattr(base, "pause", lambda seconds: None)
    ctx = make_context()
    assert collect(ctx, session=None) == []
    names = [entry["name"] for entry in ctx.health.entries]
    assert names == ["LinkedIn", "Talent.com", "Remotive", "RemoteOK", "WeWorkRemotely", "Himalayas", "Arbeitnow",
                     "Workable", "Greenhouse", "Ashby", "SmartRecruiters", "Inbox alerts", "Google Jobs"]
    assert not any("Error in" in entry["note"] for entry in ctx.health.entries)


# ------------------------------------------------------------------ remote marks

def test_a_job_its_source_calls_remote_says_so_in_its_place():
    """The text of a remote job often never says that it is remote: the source did."""
    assert base.mark_remote("Warsaw, Poland", True) == "Warsaw, Poland (remote)"
    assert base.mark_remote("Warsaw, Poland", False) == "Warsaw, Poland"
    # Never twice, and an unknown place stays unknown.
    assert base.mark_remote("Remote, Poland", True) == "Remote, Poland"
    assert base.mark_remote("", True) == ""


def test_ashby_marks_a_remote_job_and_not_a_hybrid_one():
    """`isRemote` is true for hybrid jobs as well."""
    data = fixture_json("ashby_board.json")
    hybrid = [job["location"] for job in company_boards.parse_ashby(data, "thndr", CTX)]
    assert hybrid and not any("(remote)" in place for place in hybrid)
    for item in data["jobs"]:
        item["workplaceType"] = "Remote"
    remote = [job["location"] for job in company_boards.parse_ashby(data, "thndr", CTX)]
    assert remote == [f"{place} (remote)" for place in hybrid]


def test_google_jobs_marks_a_remote_job():
    item = {"job_title": ".NET Developer", "job_city": "Warsaw", "job_country": "PL", "job_id": "x", "job_is_remote": True}
    [job] = google_jobs.parse([item], CTX)
    assert job["location"].startswith("Warsaw") and job["location"].endswith("(remote)")
