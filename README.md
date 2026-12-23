# jobsieve

**Your own job alert, running free on GitHub Actions.** Every day jobsieve reads a dozen
job boards, throws away what does not fit you (wrong stack or role, too senior, too many
years asked, a remote job that is not open to your country, nationals only...) and sends
you the rest, scored and grouped: by email, on Telegram or on Discord.

No server, no account, no database. It all lives in a repository you own.

It works for developers (by stack) and for the other tech roles: project managers, product
managers, QA, DevOps, data and business analysts, and UI/UX designers.

[العربية](README.ar.md)

> [!WARNING]
> **For personal use only.** Every board has terms of its own. jobsieve sends few requests,
> never logs in and does not try to get around a block. Do not use it to collect or
> republish listings.
>
> **LinkedIn is off unless you turn it on** (`linkedin: true` in your profile). jobsieve
> can read LinkedIn's public job search without an account, but automated access to
> LinkedIn is against the [LinkedIn User Agreement](https://www.linkedin.com/legal/user-agreement).
> If you turn it on, you run it at your own risk, and LinkedIn may block it at any time.

## What you get

<img src="docs/email.png" alt="A jobsieve email: jobs grouped as Egypt, remote, relocation and worth a look, each with a score, the years asked for and the matching skills" width="320" align="right">

- One email when there is something new, grouped as **your country**, **remote and open to
  you**, and **countries you would move to**. Each job has a score out of 100, the years of
  experience it asks for, and the skills it mentions that you have.
- On a quiet day, one short "nothing new" email, so you know it ran (you can turn it off).
- For a junior: entry-level jobs in your country whose ad names no stack come in a group of
  their own, after the jobs for your stack, and are counted apart.
- About once a week, a list of **companies in your country that hire for your stack or role**.
  Their ads asked for another level, so you were not sent them, but they show who to send your
  CV to. Each comes with a search for its careers page and one for its recruiters.
- An alert when a source stops working, instead of silence.
- English or Arabic.
- By **email**, on **Telegram** or on **Discord**: pick one or more. The email is the full
  digest; Telegram and Discord get the same jobs as short messages, from a bot or a webhook
  that is yours alone.
- Jobs from sites that refuse jobsieve's requests (Indeed, Bayt, Tanqeeb, Wuzzuf, Glassdoor):
  through Google Jobs, and from the job alerts they email you, put through the same filter.

## Set it up (about 15 minutes)

1. **Create your copy.** Press **Use this template** → **Create a new repository**. Make it
   **private**: the list of jobs you were sent is saved in it.
2. **Write your profile.** Open the [setup page](https://kandeel11.github.io/jobsieve/).
   Let it read your CV (it is read in your browser and never uploaded) or fill in the
   choices by hand, type your repository's name, and press **Create profile.yml**. Or copy
   [`profile.example.yml`](profile.example.yml) to `profile.yml` and edit it by hand.

   <img src="docs/setup.png" alt="The setup page: pick a stack or role, level and skills, and see profile.yml written next to it" width="720">
3. **Choose how it reaches you.** `notify` in your profile names one or more of `email`,
   `telegram` and `discord`; the setup page writes it for you and shows the steps of the
   ones you picked. Each has its own secrets, added in your repository under **Settings →
   Secrets and variables → Actions → New repository secret**.

   **Email (Gmail)**
   1. Turn on [2-Step Verification](https://myaccount.google.com/signinoptions/two-step-verification)
      for your Google account (App Passwords need it).
   2. Create an [App Password](https://myaccount.google.com/apppasswords). Google shows 16
      letters.
   3. Add the secrets `GMAIL_USER` (your Gmail address) and `GMAIL_APP_PASSWORD` (the 16
      letters; spaces between them do no harm).

   **Telegram**
   1. In Telegram, open [@BotFather](https://t.me/BotFather) and send `/newbot`. Choose a
      name, then a username that ends in `bot`. BotFather replies with the bot's token.
   2. Open your new bot and press **Start**: a bot cannot write to you before you write to
      it.
   3. Find your chat ID. On the setup page, paste the token and press **Find my chat ID**
      (the token goes from the page straight to Telegram, and is not saved). By hand: open
      `https://api.telegram.org/bot<token>/getUpdates` in your browser and read the number
      after `"chat":{"id":`.
   4. Add the secrets `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`.

   **Discord**
   1. In a server you manage, open the channel's settings, then **Integrations**, then
      **Webhooks**. Create a webhook and copy its URL (you need the Manage Webhooks
      permission; a server you made yourself has it).
   2. Add the secret `DISCORD_WEBHOOK_URL`. Whoever has that address can post in the
      channel, so keep it nowhere else.

4. **Add the sites that block jobsieve.** Indeed, Bayt, Tanqeeb, Wuzzuf and Glassdoor refuse
   its requests. There are two ways to their jobs. Neither is required, but use both to get
   more jobs, above all with LinkedIn off:

   **Google Jobs**, read once a day through
   [JSearch](https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch) on RapidAPI
   1. Make a free RapidAPI account and choose JSearch's
      [Basic plan](https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch/pricing): $0, no
      card, 200 requests a month and then it stops. jobsieve uses at most 3 a day.
   2. Open its [playground](https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch/playground).
      Your key is in the code example, as the value of `X-RapidAPI-Key`.
   3. Add it as the secret `JSEARCH_RAPIDAPI_KEY`.

   **Job alerts from your inbox**: sign up for them on those sites with your Gmail address, and
   turn on `inbox_alerts` in your profile. See
   [Job alerts from your inbox](#job-alerts-from-your-inbox-optional).

   All the secrets:

   | Secret | Value |
   |---|---|
   | `GMAIL_USER` | email and inbox alerts: your Gmail address |
   | `GMAIL_APP_PASSWORD` | email and inbox alerts: the 16 letters |
   | `RECIPIENT_EMAIL` | email, optional: send it to another address |
   | `TELEGRAM_BOT_TOKEN` | Telegram: the token from @BotFather |
   | `TELEGRAM_CHAT_ID` | Telegram: your chat ID, a number |
   | `DISCORD_WEBHOOK_URL` | Discord: the webhook URL |
   | `JSEARCH_RAPIDAPI_KEY` | Google Jobs: your RapidAPI key |

5. **Start it.** Open the **Actions** tab, enable workflows if GitHub asks, pick
   **jobsieve → Run workflow**. The first message arrives a few minutes later and covers the
   last 7 days. After that it checks by itself every day, and installs new releases once a
   week: see [Updates](#updates).

If you change your Google password, Google revokes every App Password: create a new one
and update `GMAIL_APP_PASSWORD`.

With more than one channel, a job counts as sent once it reached you on any of them, so it
is never sent twice; a channel that failed is named in the run's log and summary.

Each run first checks that your channels take their secrets. When none does, it stops before
reading any job, and the top of its page on GitHub says which secret to check.

### Exact times (optional)

GitHub starts scheduled runs late, sometimes hours late, and on a quiet repository it skips
some. Nothing is lost, since every run looks back 24 hours, but a job can reach you hours after
it was posted. A free Google Apps Script in your Google account can start the runs on time
instead: at 7:17, 10:17, 13:17, 16:17, 19:17 and 22:17 your time. There is no server to run.

The setup page does most of it under **Optional: start it at exact times** in step 3:

1. **Create the token.** The link opens GitHub's form already filled in: Actions read and
   write, for one year. Under **Repository access**, pick your jobsieve repository, then
   **Generate token**.
2. **Paste it on the page.** It stays in your browser. The page writes your script, with your
   repository, token and time zone in it. Press **Copy the script**.
3. **Start it from Google.** Open <https://script.new>, replace what is there with your script
   and save. Choose `setup` next to **Debug** and press **Run**. Google says the app is not
   verified, because the script is yours and not published: **Advanced**, then **Go to**, then
   **Allow**. A run then starts in your Actions tab.

By hand instead: copy [`site/apps_script.gs`](site/apps_script.gs) and fill in `OWNER`, `REPO`,
`TOKEN` and `TIME_ZONE` at the top.

The token can start workflows in that one repository only. It cannot read your code or your
secrets. When it expires, Google emails you the error: make a new token and put it in the
script. The scheduled runs in the workflow stay as a backup.

### Job alerts from your inbox (optional)

Indeed, Bayt, Tanqeeb, Wuzzuf and Glassdoor refuse requests from GitHub's servers, but each of
them emails job alerts to the people who sign up. With `inbox_alerts: true` (on the setup page:
**Sites that block jobsieve → Job alerts from your inbox**), every run reads those emails in
your Gmail and puts their jobs through the same filter as the rest.

1. **Sign up for job alerts** on the sites that cover your country, with the Gmail address of
   `GMAIL_USER`. Search for your stack or role by name: only titles that name it get through.
2. **Turn it on** in your profile: `inbox_alerts: true`.
3. **Add the Gmail secrets** `GMAIL_USER` and `GMAIL_APP_PASSWORD` (step 3 above), even if your
   jobs come on Telegram or Discord: the alerts are read with them.

What it reads: only mail sent from those five sites' own addresses in the last two days, at
most 15 emails per site. The inbox is opened read-only, so nothing is marked as read, moved or
deleted. The code is in [`jobsieve/sources/inbox_alerts.py`](jobsieve/sources/inbox_alerts.py).

What to expect:

- An alert has a title, a company and a place, but no description, and the job pages are
  blocked. So a job from an alert is sent only when its title names your stack or role:
  "Junior .NET Developer" gets through, a bare "Software Engineer" does not.
- It was built on English alerts from Egypt, the Gulf and the US. Alerts from other countries
  or in other languages may be laid out differently. If yours give no jobs, open an issue with
  one alert saved as a file, your address taken out.
- An App Password gives full access to your Gmail account. It is kept in your repository's
  secrets either way; with this switch on, jobsieve also uses it to read the alerts.

## Your profile

`profile.yml` is the only file you edit. Every field but two (`stack` or `role`, and
`home_country`) has a default.

| Field | What it does | Default |
|---|---|---|
| `stack` | for developers: `dotnet`, `java`, `python`, `node`, `php`, `go`, `ruby`, `frontend` or `mobile` | `stack` or `role` |
| `role` | for everyone else in tech: `project_manager`, `product_manager`, `qa`, `devops`, `data_analyst`, `business_analyst` or `designer` | `stack` or `role` |
| `home_country` | where you live, a two-letter code | required |
| `level` | `junior`, `mid` or `senior`: decides which titles are skipped | `junior` |
| `max_years_experience` | jobs asking for more are skipped | `3` |
| `relocate_to` | countries you would move to, e.g. `[SA, AE, DE]` | `[]` |
| `remote` | also send remote jobs open to your country | `true` |
| `highlight_skills` | skills that earn extra points (names from your stack's or role's list) | `[]` |
| `email_language` | language of the messages: `en` or `ar` | `en` |
| `notify` | where the jobs are sent: any of `email`, `telegram`, `discord`, e.g. `[email, telegram]` | `[email]` |
| `daily_report` | the short "nothing new" message on a quiet day | `true` |
| `linkedin` | also read LinkedIn's public job search. Read the warning at the top first | `false` |
| `inbox_alerts` | also read the job alerts that Indeed, Bayt, Tanqeeb, Wuzzuf and Glassdoor email you: see [Job alerts from your inbox](#job-alerts-from-your-inbox-optional) | `false` |
| `quiet_hours` | no "nothing new" message at night: a scheduled run that starts between 00:00 and 07:00 your time and finds nothing sends nothing. Jobs that match are sent at any hour. `false` turns it off | `true` |
| `company_list` | about once a week, end a message with companies in your country that hire for your stack or role at another level. It needs three new ones, and never comes as a message of its own | `true` |
| `extra_search_terms` | more searches in your country, e.g. `["Blazor"]` | `[]` |
| `exclude_companies` | companies you never want to see | `[]` |
| `also_accept_stacks` | other stacks or roles whose jobs you accept, e.g. `[frontend]` or `[qa]` | `[]` |
| `companies` | more company hiring pages to read (Greenhouse, Ashby, SmartRecruiters) | none |

**Countries:** Egypt, Saudi Arabia, UAE, Qatar, Kuwait, Bahrain, Oman, Jordan, Lebanon,
Morocco, Tunisia, Algeria, Türkiye, Nigeria, Kenya, South Africa, Pakistan, India, United
Kingdom, Ireland, Germany, Netherlands, Poland, Spain, Portugal, France, Italy, United
States, Canada. The codes are in [`catalog/countries.json`](catalog/countries.json).

## Updates

A copy made with **Use this template** has no link to this repository, so a fix made here does
not reach it by itself. The **Update jobsieve** workflow in your copy brings it: every Monday,
and whenever you press its button, it installs the
[latest release](https://github.com/kandeel11/jobsieve/releases).

> [!IMPORTANT]
> **The weekly update runs new code with your secrets without asking you first.** Your Gmail
> App Password and your bot's token are given to that code, so you trust whoever can publish a
> release here.
>
> To decide yourself, open `.github/workflows/update.yml` in your copy, delete the line
> `schedule:` and the `- cron:` line under it, and commit. The button stays: read what a
> release changed on its page, then press it.

- **Press it yourself:** **Actions → Update jobsieve → Run workflow**.
- **What it changes:** each update is one commit in your repository, so you can see every line.
  `profile.yml`, `data/` and the files in `.github/workflows` are left alone. A release that
  does not accept your `profile.yml` is not installed.
- **Go back:** press the button and type an older release's name, such as `v1.0.0`. The weekly
  update then waits for the next release.
- **If you changed the code:** your edits stay. When a release changes the same lines, nothing
  is installed and an issue in your repository names the files. To take the release's version
  of those lines, press the button and tick the box for it.
- **Workflow files are changed by hand:** GitHub does not let a workflow change the files in
  `.github/workflows`. When a release has a new version of one, the rest is installed, and an
  issue in your repository gives you the text to paste.

## Where the jobs come from

| Source | Notes |
|---|---|
| LinkedIn (off unless `linkedin: true`) | public guest search; read the warning above. LinkedIn refuses some searches in most runs, so jobsieve learns which searches find the jobs it sends and runs those first |
| Talent.com | one country site per country (Egypt, the Gulf, Europe, US...). Since 22 December 2026 it has answered jobsieve with a bot check, which jobsieve does not try to pass: your message then says that Talent.com failed |
| Workable | one search across every company hosted on Workable |
| Greenhouse, Ashby, SmartRecruiters | company hiring pages listed per country in the catalog, plus your own |
| Himalayas, Remotive, RemoteOK, WeWorkRemotely | remote jobs |
| Arbeitnow | mostly Germany |
| Your inbox (off unless `inbox_alerts: true`) | the job alerts that Indeed, Bayt, Tanqeeb, Wuzzuf and Glassdoor email you, judged on the title alone |
| Google Jobs (needs `JSEARCH_RAPIDAPI_KEY`) | through [JSearch](https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch) on RapidAPI. The free plan is small, so it is read once a day, on the first run. It brings in boards that block servers (Indeed, Glassdoor, Wuzzuf, Bayt) |

Sites that block GitHub's servers are not read directly, and jobsieve does not try to get
around their blocks. The job alerts they email you can be read from your own inbox instead.

## How a job is judged

Four gates, then a score.

1. **Title.** Skips titles above or below your level, other kinds of roles (QA, ERP, data,
   DevOps, support...), other stacks, and titles written for another country's market,
   such as `(m/w/d)` or `Entwickler` when you do not live in Germany.
2. **Stack.** Your stack in the title, or a developer title whose description really
   asks for it: your stack named once in a list of several ("Java, C#, .NET or Node.js")
   does not count. For a junior, an entry-level developer job in your country that names
   no stack is kept as a low-score lead, in the "Worth a look" group.
3. **Location.** In your country; in a country you would move to, unless it is for
   nationals or people already living there; remote only when the text says it is open
   to your country, your region or anywhere. "Remote, US only", "anywhere in Brazil" and
   an office job with "work from anywhere for 4 weeks a year" do not count.
4. **Years.** A job asking for more than `max_years_experience` is skipped. Years are read in
   English and Arabic.

**Roles** are judged on the title. "Scrum Master" or "Junior QA Engineer" passes;
"Construction Project Manager", "QC Engineer - Food Production" or a drug company's brand
"Product Manager" does not. When the description is there, it has to read like tech work
(software, agile, Jira, test cases...). The seniority words a role needs, such as
"manager" for a project manager, are not counted as seniority for it.

The score (0-100) goes up when your stack is in the title, the job is entry level (for
juniors), it is in your country, and it mentions your highlight skills. There is no
minimum: everything that passes the gates is sent.

**One job, once.** Companies list a job again under a longer title, or under the name of
another of their legal entities. Such a listing is compared with what you were sent in the
last 30 days, by title, company name and the wording of the description, and is not sent
again. The run log marks it `[SAME]`.

## Run it on your computer

```bash
python -m venv .venv
.venv/bin/pip install -r requirements-dev.txt     # Windows: .venv\Scripts\pip
cp profile.example.yml profile.yml                # then edit it
.venv/bin/python -m jobsieve --dry-run            # nothing is sent
```

`--dry-run` writes the email to `data/latest_digest.html` so you can open it in a browser.
The first run looks back 7 days, later ones 24 hours; `--lookback-hours 72` sets it yourself.
Other options: `--recheck` (judge again the jobs turned down
before), `--skip-google-jobs`. For a real run on your computer, put the secrets in a
`.env` file, which git ignores:

```
GMAIL_USER=you@gmail.com
GMAIL_APP_PASSWORD=abcdabcdabcdabcd
```

(or `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`, or `DISCORD_WEBHOOK_URL`, for the channels
your profile names).

Run the tests with `.venv/bin/python -m pytest -q`.

## Add a stack, a role, a country or a company

Stacks, roles and countries are data, not code: [`catalog/stacks.json`](catalog/stacks.json),
[`catalog/roles.json`](catalog/roles.json) and [`catalog/countries.json`](catalog/countries.json).
The setup page reads the same files. A role needs the title patterns that name it, the
words to take off the seniority lists (`unblock`), the title words of other industries and
the words a tech description has.
A new country needs its name, time zone, the words that name it in a location (cities,
local spellings) and its regions. A company is added by its board name on Greenhouse,
Ashby or SmartRecruiters; check first that
`https://boards-api.greenhouse.io/v1/boards/<name>/jobs` (or
`https://api.ashbyhq.com/posting-api/job-board/<name>`) answers.

## When it gets a job wrong

A job it should not have sent, or a good one it missed:
[report it here](https://github.com/kandeel11/jobsieve/issues/new/choose), not in your own copy.
Paste what the ad says: it becomes a test, so the same mistake does not come back. Issues are
public, so leave your CV and your secrets out.

## Cost

GitHub Actions is free for public repositories. A private repository gets 2,000 free
minutes a month. A run takes 3 to 5 minutes and there are six a day, so expect 550 to 900
minutes a month. With exact times on, the scheduled runs that GitHub still starts come on top:
if that is too much for a private repository, delete the `schedule:` lines in
`.github/workflows/jobsieve.yml`. The weekly update adds a few minutes a month.

## License

[MIT](LICENSE)
