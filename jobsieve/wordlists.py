"""Word lists the sieve uses for every stack and country.

Stack- and country-specific words live in catalog/*.json. What is here holds for everyone:
titles that are a different career, the seniority words for each level, phrases that make
a remote job closed or open, and so on. Matched on lower-cased text.
"""

# Seniority words skipped in a title, per profile level.
SENIORITY_EXCLUDED = {
    "junior": [
        # "principle" is how some ads spell principal.
        "senior", "sr", "snr", "lead", "leader", "principal", "principle", "staff", "architect",
        "manager", "director", "head", "vp", "vice president", "chief", "expert",
        "ic4", "ic5", "ic6", "iii", "iv",
    ],
    "mid": [
        "lead", "leader", "principal", "principle", "staff", "architect", "manager", "director", "head",
        "vp", "vice president", "chief", "ic5", "ic6", "intern", "internship", "trainee",
    ],
    "senior": [
        "intern", "internship", "trainee", "junior", "jr", "graduate", "fresh", "entry level",
        "director", "vp", "vice president", "chief",
    ],
}

# Roles and products that are a different career even when the stack is mentioned.
EXCLUDED_ROLES = [
    "dynamics", "d365", "crm", "erp", "sharepoint", "sitecore", "power platform",
    "power apps", "rpa", "uipath", "salesforce", "sap", "odoo", "servicenow",
    "administrator", "admin", "support", "helpdesk", "data scientist", "data engineer",
    "data analyst", "business analyst", "analyst", "qa", "tester", "test engineer", "test automation",
    "devops", "devsecops", "security engineer", "sre", "designer", "instructor", "trainer",
    "ai training", "sales", "recruiter", "consultant", "gis", "unity", "game", "bpm", "baw",
    "mainframe",
    # Oracle's ERP ("Junior Oracle EBS Developer", LinkedIn Egypt, 2026-12-06).
    "ebs", "e-business suite", "oracle apps", "oracle applications",
    # Scientific computing in an engineering office ("Graduate Computational Engineer",
    # LinkedIn Egypt, 2026-12-10).
    "computational",
    # Testing ("Software Engineer - QC", LinkedIn Egypt, 2026-12-07).
    "qc", "quality control", "quality assurance", "sdet",
    # Low-code ("Copilot Studio Engineer", LinkedIn Egypt, 2026-12-10).
    "copilot studio", "power automate", "low-code", "low code",
    # Security ("Cyber Security I Identity and Access Management Engineer", LinkedIn Egypt,
    # 2026-11-19).
    "cyber security", "cybersecurity", "information security", "identity and access",
]

# Stacks that are not in the catalog but still mean "not your stack" in a title.
OTHER_TITLE_WORDS = ["c++", "rust", "embedded", "cobol", "shopify", "scala", "elixir", "perl", "abap"]

# Platforms that mean an entry-level job with no named stack is not web or backend work.
NON_WEB_DESCRIPTION_WORDS = [
    "c++", "embedded", "autosar", "matlab", "simulink", "abap", "odoo", "salesforce", "fpga",
    "verilog", "plc", "power automate", "copilot studio", "rpa", "uipath", "low-code", "no-code",
    "pl/sql", "plsql", "oracle forms", "oracle reports", "oracle apex", "e-business suite",
    # Scientific computing: simulations and numerical methods, not web or backend development.
    "numerical analysis", "numerical methods", "scientific computing", "finite element",
    "computational fluid dynamics", "cfd", "fea", "high-performance computing", "hpc",
    # Low-code on Microsoft's platform.
    "power platform", "power apps",
    # Software testing (the QA role takes these back: "unblock" in catalog/roles.json).
    "test cases", "manual testing", "selenium", "appium", "istqb", "stlc",
    # Data engineering.
    "scala", "hadoop", "pyspark", "databricks",
]

# Signs that a job with no named stack is still web / backend development: (name, regex).
# An entry-level job at home needs at least two of these to be kept without naming the stack.
GENERAL_DEV_SIGNALS = [
    ("rest", r"\brest(?:ful)?\b|\bapis?\b"),
    ("sql", r"\bsql\b|\bdatabases?\b"),
    ("oop", r"\boop\b|\bobject[- ]oriented\b"),
    ("patterns", r"\bsolid\b|\bdesign patterns\b|\bclean code\b"),
    ("git", r"\bgit\b|\bversion control\b"),
    ("web", r"\bweb (?:applications?|development|apps?)\b|\bfull[- ]?stack\b|\bback[- ]?end\b"),
    ("frontend", r"\bjavascript\b|\btypescript\b|\bangular\b|\breact\b|\bhtml\b"),
    ("fundamentals", r"\bdata structures\b|\balgorithms\b"),
    ("auth", r"\bjwt\b|\boauth\b|\bauthentication\b"),
]

# Titles written for a local market in another language: (pattern, home countries where it
# is the local market and so not foreign). A German title is foreign in Egypt, not in Germany.
FOREIGN_TITLE_PATTERNS = [
    (r"[Ѐ-ӿ]", []),  # Cyrillic: Russian / Ukrainian outstaffing listings
    # (m/w/d), (m/f/d), (h/f), (m/v): gender tags that European job ads must carry.
    (r"\((?:[mwfdhvkx]/){1,3}[mwfdhvkx]\)", ["DE", "NL", "FR", "ES", "PT", "IT", "PL"]),
    (r"\b(?:entwickler|entwicklerin|softwareentwickler)\b", ["DE"]),
    (r"\b(?:desarrollador|desarrolladora|ingeniero)\b", ["ES"]),
    (r"\bprogramador\b", ["ES", "PT"]),
    (r"\b(?:développeur|developpeur|ingénieur|conseiller)\b", ["FR"]),
    (r"\bsviluppatore\b", ["IT"]),
    (r"\bontwikkelaar\b", ["NL"]),
    (r"\bprogramista\b", ["PL"]),
    (r"\butvecklare\b", []),
    (r"\banalista\b", ["ES", "PT", "IT", "PL"]),
]

# "German speaker" and the like: a job for speakers of a language. Not foreign where that
# language is spoken.
LANGUAGE_SPEAKER_COUNTRIES = {
    "german": ["DE"], "french": ["FR"], "italian": ["IT"], "spanish": ["ES"], "dutch": ["NL"],
    "turkish": ["TR"], "portuguese": ["PT"], "polish": ["PL"], "russian": [], "chinese": [],
    "japanese": [],
}

# Job boards and agencies that repost generic listings with no real employer behind them.
REPOSTING_AGENCIES = [
    "remote quest jobs", "the elite job", "jobgether", "joblet-ai", "crossing hurdles",
    "bairesdev", "turing", "lemon.io", "alignerr", "mercor", "micro1",
]

# A location field that says the job has no single country.
OPEN_ANYWHERE_TERMS = ["worldwide", "anywhere", "global"]

# Phrases that open a job in another country to everyone, whatever else it says.
# Deliberately strict: "customers worldwide" must not count.
OPEN_ANYWHERE_PATTERNS = [
    r"remote[, ]+worldwide(?! teams?\b)", r"worldwide remote",
    r"fully remote[^.]{0,40}(?:worldwide|globally|anywhere)",
]

# These open it only when the job itself is remote. An office job says them too: "we can help
# with relocation from anywhere in the world".
ANYWHERE_IF_REMOTE_PATTERNS = [
    # "work from anywhere" counts only when no country follows: "anywhere in Bangladesh" does not.
    r"work from anywhere(?! in (?!the world))", r"anywhere in the world",
    r"(?:hire|hiring|recruit\w*) (?:globally|worldwide|internationally|from anywhere)",
]

# A few weeks a year from anywhere is a benefit. Taken out of the text before the patterns above.
ANYWHERE_FOR_A_WHILE = (
    r"anywhere(?: in the world)?[\s\W]{1,4}(?:for |up to ){1,2}(?:\w+ ){1,2}(?:days?|weeks?|months?)\b"
    r"|anywhere(?: in the world)? ?\((?:up to )?\d+ (?:days|weeks|months)\b"
    r"|\b(?:days?|weeks?|months?)(?:(?: \w+){0,3} (?:to|of))? work(?:ing)? from anywhere\b"
    r"|\bwork from anywhere\W{0,3} days\b"
)

# Places a remote job can be limited to. One that is your home or your region does not
# close a job to you, so the sieve removes those before building its patterns.
RESTRICTABLE_PLACES = [
    "us", "usa", "u.s.", "united states", "uk", "eu", "europe", "canada", "latam", "india",
    "north america", "apac", "australia", "germany", "brazil",
]

# Jobs reserved for citizens of the country they are in (mostly the Gulf).
NATIONALS_ONLY_PATTERNS = [
    r"(?:uae|saudi|emirati|kuwaiti|qatari|omani|bahraini|gcc) nationals?",
    r"\buaen\b",  # "UAEN only": UAE nationals
    r"nationals? only", r"saudization", r"emiratization", r"emiratisation",
    r"للسعوديين فقط", r"سعودي الجنسية", r"للمواطنين فقط",
]

# Relocation jobs open only to people who already have a visa there.
VISA_ONLY_PATTERNS = [
    r"(?:valid|transferable) (?:[a-z]+ )?(?:residence |residency |work )?(?:visa|iqama|qid|permit)",
    r"local candidates only",
]
