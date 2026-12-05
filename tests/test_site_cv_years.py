"""site/cv_years.js: years of experience from the dates in a CV, run with node.

The CVs here are made up; their layout follows real ones (a CV that lists dated internships
and training and never says "N years of experience" got no level from the setup page).
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

MODULE = (Path(__file__).resolve().parent.parent / "site" / "cv_years.js").as_uri()
NODE = shutil.which("node")

pytestmark = pytest.mark.skipif(NODE is None, reason="node is not installed")

EARLY_CAREER = """Sara Ahmed
Tanta, Egypt | sara@example.com
Profile
Backend developer. ITI Full Stack .NET graduate with Angular experience.
Experience & Training
Backend .NET Developer (Intern) Nile Apps Sep 2026 – Present
Built REST APIs with ASP.NET Core.
Full Stack .NET Trainee ITI Jan 2026 – Jun 2026
Freelance Developer Nov 2024 – Dec 2025
Software Intern Delta Soft May 2024 – Oct 2024
Summer Intern Gamma Jul 2023 – Aug 2023
Education
B.Sc. Computer and Control Engineering, Tanta University Aug 2019 – Jul 2024
Skills
C#, .NET, SQL Server
"""

SENIOR = """Omar Hassan
Work Experience
Engineering Lead, Acme 03/2020 - present
Senior Developer, Beta 2015 - 2020
Education
B.Sc., graduate of Cairo University 2010 - 2014
"""


def run(raw: str, now=(2026, 12, 5)):
    script = (f"import {{ fromDates }} from {json.dumps(MODULE)};"
              f"const raw = {json.dumps(raw)};"
              f"console.log(JSON.stringify(fromDates(raw, new Date({now[0]}, {now[1] - 1}, {now[2]}))));")
    out = subprocess.run([NODE, "--input-type=module", "-e", script], capture_output=True, text=True,
                         check=True, encoding="utf-8")
    return json.loads(out.stdout)


def test_dated_internships_add_up_and_set_junior():
    found = run(EARLY_CAREER)
    # Sep-Dec 2026 (4) + Jan-Jun 2026 (6) + Nov 2024-Dec 2025 (14) + May-Oct 2024 (6) + Jul-Aug 2023 (2)
    assert found == {"months": 32, "years": 2, "juniorWord": "graduate"}


def test_education_dates_are_not_experience():
    without_jobs = EARLY_CAREER.split("Experience & Training")[0] + EARLY_CAREER.split("Education")[1]
    assert run("Education\n" + without_jobs) is None


def test_overlapping_jobs_count_once_and_a_senior_graduate_stays_senior():
    found = run(SENIOR)
    assert found["months"] == 144  # Jan 2015 to Dec 2026, the overlap in 2020 counted once
    assert found["years"] == 12
    assert found["juniorWord"] is None


@pytest.mark.parametrize("line, months", [
    ("Developer 09/2024 - 12/2025", 16),
    ("Developer 2023-01 – 2023-06", 6),
    ("Developer Sept. 2025 to Feb 2026", 6),
    ("Developer March 2026 – current", 10),
    ("Developer 2025 – 2025", 12),
])
def test_date_formats(line, months):
    assert run(f"Experience\n{line}\nSkills\nC#")["months"] == months


def test_no_experience_heading_or_no_dates_gives_nothing():
    assert run("Profile\nDeveloper Jan 2020 - Present") is None
    assert run("Experience\nDeveloper at Acme\nSkills\nC#") is None


def test_a_start_in_the_future_is_ignored_and_present_ends_today():
    found = run("Experience\nDeveloper Jan 2030 - Present\nIntern Nov 2026 - Present", now=(2026, 12, 5))
    assert found == {"months": 2, "years": 0, "juniorWord": "Intern"}
