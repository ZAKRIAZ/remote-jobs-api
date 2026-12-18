# Remote Jobs API: remote job aggregator and remote job scraper for RemoteOK, We Work Remotely, Remotive, Himalayas and more

**One API call, nine remote job boards, one deduplicated feed.** The
[Remote Jobs Scraper & Aggregator](https://apify.com/flash_scraper/remote-job-aggregator) actor on Apify
(`flash_scraper/remote-job-aggregator`) sweeps **RemoteOK, We Work Remotely, Working Nomads,
DevITjobs US and UK, Remotive, Jobicy, Himalayas and the Hacker News "Who is hiring?" thread**,
merges the same role found on several boards into one row, and returns remote jobs as JSON or CSV:
title, company, location, salary where the board publishes one, posting date, tags, description
and the link to the posting. No API key, proxy or login is needed for the boards themselves.

This repository is the developer kit for that actor: a 10-line quick start, a `curl` example, a
dependency-free Python client and CLI, and a GitHub Actions recipe that saves only the *new*
remote jobs to a CSV every day.

> **Who pays for what:** the code here calls the actor with **your own Apify API token**
> (`APIFY_TOKEN`). Each run executes in your Apify account and **Apify bills your account**:
> $0.003 per delivered job on Apify's free plan ($3 per 1,000 jobs), less on paid plans, plus a
> $0.00005 start fee per run (read 2026-12-18). See [Pricing](#pricing).

**[Open the actor on Apify](https://apify.com/flash_scraper/remote-job-aggregator)** ·
[Quick start](#quick-start-python-10-lines) · [curl](#curl-run-it-synchronously) ·
[CLI and client](#command-line-and-python-client-this-repository) ·
[Daily alert](#daily-new-remote-jobs-on-github-actions) · [Inputs](#inputs) ·
[Output](#example-output) · [Pricing](#pricing) · [Limits](#limits) · [FAQ](#faq)

![Real run: 100 remote jobs from 9 job boards in 5.4 seconds](assets/demo.gif)

## Quick start (Python, 10 lines)

```bash
pip install apify-client               # apify-client 3.x needs Python 3.11+
export APIFY_TOKEN="<your Apify API token>"   # Apify Console -> Settings -> API & Integrations
```

```python
# pip install apify-client   then   export APIFY_TOKEN=<your Apify API token>
import os
from apify_client import ApifyClient

client = ApifyClient(os.environ["APIFY_TOKEN"])
run = client.actor("flash_scraper/remote-job-aggregator").call(
    run_input={"searchTerms": ["python"], "maxItems": 50}
)
for job in client.dataset(run.default_dataset_id).iterate_items():
    print(job["posted_at"], job["title"], "|", job["company"], "|", job["url"])
```

This run bills at most 50 jobs: $0.15 at the free-plan rate, plus the start fee. The same file is
[`examples/quickstart_apify_client.py`](examples/quickstart_apify_client.py).

In API calls `searchTerms` match job **titles** (any term matches; add `"matchDescriptions": true`
to also match tags and the first 500 characters of the description). Leave `searchTerms` out to
get every remote job the boards offer.

## curl: run it synchronously

```bash
curl -sS -X POST \
  "https://api.apify.com/v2/acts/flash_scraper~remote-job-aggregator/run-sync-get-dataset-items?timeout=240" \
  -H "Authorization: Bearer $APIFY_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"searchTerms": ["python"], "maxItems": 20, "boards": ["remoteok", "jobicy", "remotive", "working_nomads"]}'
```

The response body is the JSON array of jobs; add `&format=csv` to the URL for CSV. This input
reads only four boards that each answer in a single request, so it finishes in seconds, and it
bills at most 20 jobs ($0.06 on the free plan, plus the start fee). Keep `timeout=240`:
`run-sync` answers HTTP 408 once a run passes 300 seconds, and the Himalayas crawl alone may use
up to 300 seconds. For a full sweep of every board, start the run asynchronously, as the Python
examples do.

## Command line and Python client (this repository)

The client and CLI use only the Python standard library (Python 3.9+). From a clone or download
of this repository:

```bash
export APIFY_TOKEN="<your Apify API token>"

# 50 remote Python or data-engineer jobs from every live board, saved as CSV
python3 -m remote_jobs_api python "data engineer" --max-items 50 --csv remote-jobs.csv

# posted in the last 7 days, senior or lead, open to the US or Canada, at most $0.50 for the run
python3 -m remote_jobs_api python --posted-within-days 7 --seniority senior,lead \
  --countries US,Canada --max-charge-usd 0.50 --json remote-jobs.json

# job alert: only postings that earlier --only-new runs of this search did not deliver
python3 -m remote_jobs_api python --only-new --max-items 300 --csv new-remote-jobs.csv

# print the actor input and exit: nothing is sent, nothing is billed
python3 -m remote_jobs_api python --boards remoteok,himalayas --visa offered --dry-run
```

`pip install .` in the clone also installs a `remote-jobs-api` command. `python3 -m remote_jobs_api --help`
lists every flag.

Real output of the CLI on 2026-12-04, trimmed. The run went to a private copy of the actor built
from its live source, so the real command also had `--actor <copy>`, `--max-charge-usd 1` and
three more output files, left out here. Run IDs are replaced and the status message is shortened;
the job lines are verbatim:

```text
$ python3 -m remote_jobs_api python --max-items 5 --boards remoteok,weworkremotely --csv jobs.csv
Started run <run id>: https://console.apify.com/view/runs/<run id>
Waiting for it to finish (a Himalayas crawl can take a few minutes)...
Run SUCCEEDED: 4 job(s) in the dataset. https://console.apify.com/view/runs/<run id>
Actor status: Done — 4 remote job(s) delivered for “python” from 2/2 boards (remoteok 3/24 · weworkremotely 1/1941); 1 cross-board duplicate(s) merged. …
Wrote 4 job(s) to jobs.csv
2026-11-05  Operations Expert with Python for AI Supply Chain Task Design | Toptal | Anywhere in the World
            https://remoteOK.com/remote-jobs/remote-operations-expert-with-python-for-ai-supply-chain-task-design-toptal-1137690
2026-11-21  Backend Engineer (Python),AI Engineering: Agent Foundations | GitLab | Anywhere in the World
            https://weworkremotely.com/remote-jobs/gitlab-backend-engineer-python-ai-engineering-agent-foundations
2026-10-16  APAC Python | Kodland
            https://remoteOK.com/remote-jobs/remote-apac-python-kodland-1137534
2026-07-21  Python Developer | Astrolite Tech Solutions LLC | Saint-Python
            https://remoteOK.com/remote-jobs/remote-python-developer-astrolite-tech-solutions-llc-1135319
```

Exit codes: `0` the run SUCCEEDED (also when it delivered 0 jobs), `1` the run ended FAILED,
TIMED-OUT or ABORTED (or `--max-wait` passed first), `2` bad arguments or no token, `3` the Apify
API could not be reached or refused the request.

The same search from Python:

```python
from remote_jobs_api import RemoteJobsClient, write_csv

client = RemoteJobsClient()  # reads APIFY_TOKEN; Apify bills that token's account
result = client.search(
    ["python", "data engineer"],
    max_items=50,
    posted_within_days=30,      # drop postings older than 30 days (dropped rows are not billed)
    max_total_charge_usd=0.20,  # hard cap on what this run may charge
)
print(result.status, "-", result.status_message)
for job in result.items:
    print(job["posted_at"], job["title"], "|", job["company"], "|", job["url"])
write_csv(result.items, "remote-jobs.csv")
if result.summary:  # the actor's RUN_SUMMARY receipt
    print("delivered:", result.summary["delivered"], "charged:", result.summary["charged"])
```

What the client does: it POSTs your input to `/v2/acts/flash_scraper~remote-job-aggregator/runs`
with the token in the `Authorization` header (never in the URL), waits for the run with
`waitForFinish`, pages through the run's dataset and reads the `RUN_SUMMARY` record. A start
request is repeated only after HTTP 429 (rate limited, so no run started); any other start
failure is reported, not retried, because a second POST could start (and bill) a second run. Read
requests are retried on network errors, HTTP 429 and 5xx. Every input field has a keyword
argument; `extra={...}` passes any other field through unchanged.

## Daily new remote jobs on GitHub Actions

[`recipes/daily-new-remote-jobs.yml`](recipes/daily-new-remote-jobs.yml) runs the actor once a day
with `onlyNewJobs` on, uploads the new jobs as a CSV artifact (`new-remote-jobs-<date>.csv`, plus
the run's `RUN_SUMMARY` as JSON) and writes a table of them to the workflow run's summary page.

1. Fork this repository: the workflow runs `python3 -m remote_jobs_api` from it. Enable Actions
   in the fork if GitHub asks.
2. **Settings → Secrets and variables → Actions → New repository secret**: name `APIFY_TOKEN`,
   value your Apify API token.
3. Copy the file to `.github/workflows/daily-new-remote-jobs.yml` and set `SEARCH_TERMS`.
4. Run it once from the **Actions** tab. That first run is the baseline: it delivers every current
   match, up to `MAX_ITEMS` (300).

From then on each run delivers only postings that no earlier `onlyNewJobs` run of the same search
delivered (a 90-day memory kept in your Apify account, not in the repository). A day with nothing
new delivers 0 jobs and bills only the $0.00005 start fee. Changing the terms, the boards or a
filter starts a new search with its own baseline. GitHub can start scheduled runs late, and it
turns off schedules in a public repository after 60 days without repository activity.

No GitHub? Apify's own **Schedules** can run the actor daily with the same input, and the actor's
`webhookUrl` input posts a digest of each run's new jobs (the first 20) to Slack, Discord or any
webhook.

## Inputs

The actor's input fields as of build 0.1.74 (live on 2026-12-04), with this repository's Python
argument and CLI flag for each:

| Field | Python / CLI | Default (API) | What it does |
|---|---|---|---|
| `searchTerms` | `search_terms` / positional, `--terms` | `[]` (every job) | Keywords, case-insensitive. Any term matches (OR); a multi-word term needs every word. At most 10 terms. |
| `matchDescriptions` | `match_descriptions` / `--match-descriptions` | `false` | `true`: terms also match tags and the first 500 description characters. API calls that omit it match titles only. |
| `boards` | `boards` / `--boards` | every live board | `remoteok`, `weworkremotely`, `working_nomads`, `devitjobs_us`, `devitjobs_uk`, `remotive`, `jobicy`, `himalayas`, `hn_hiring`; opt-in `arbeitnow`. |
| `maxItems` | `max_items` / `--max-items` | `100` | Maximum deduplicated jobs per run, 1 to 4,000. (There is no `maxResults` field.) |
| `includeDescription` | `include_description` / `--include-description` | `false` | Full description text. Off: `description` holds the first 2,000 characters. |
| `onlyNewJobs` | `only_new` / `--only-new` | `false` | Deliver only postings that earlier `onlyNewJobs` runs of this exact search did not deliver. |
| `postedWithinDays` | `posted_within_days` / `--posted-within-days` | `0` (off) | Drop postings older than N days (0 to 365). |
| `salaryMinAnnual` | `salary_min_annual` / `--salary-min` | `0` (off) | Drop postings whose annualized salary is below N, compared as published (no currency conversion). |
| `countries` | `countries` / `--countries` | `[]` (off) | Keep jobs open to any listed ISO-2 code, country name or region (`EU`, `LATAM`, `APAC`, `EMEA`, `Americas`). Worldwide and "anywhere" postings match. |
| `seniority` | `seniority` / `--seniority` | `[]` (off) | `entry`, `junior`, `mid`, `senior`, `lead`, `staff`, `principal`, `manager`, `director`. |
| `jobTypes` | `job_types` / `--job-types` | `[]` (off) | `full-time`, `part-time`, `contract`, `internship`, `freelance`. |
| `excludeKeywords` | `exclude_keywords` / `--exclude-keywords` | `[]` (off) | Drop jobs whose title names any of these terms. |
| `excludeCompanies` | `exclude_companies` / `--exclude-companies` | `[]` (off) | Drop jobs whose company names any of these terms. |
| `visaSponsorship` | `visa_sponsorship` / `--visa` | `any` | `offered`: keep postings whose own text says they sponsor visas. `not_refused`: drop only postings that say they will not. |
| `relocationAssistance` | `relocation_assistance` / `--relocation` | `any` | `offered`: keep postings whose own text offers relocation help. |
| `strictFilters` | `strict_filters` / `--strict-filters` | `false` | Also drop rows that lack the data an active filter needs (no date, no salary, unreadable location, unknown seniority or job type). |
| `webhookUrl` | `webhook_url` / `--webhook-url` | none | When a run delivers jobs, POST a digest: a Slack or Discord message, or JSON with the first 20 rows for any other URL. |

Filters run after the boards answer and before billing, so a job a filter removes is never
charged. Without `strictFilters`, a row that lacks a filter's data (for example a posting with no
salary under `salaryMinAnnual`) is kept; `visaSponsorship` and `relocationAssistance` set to
`offered` are the exception and keep only postings that say so. With `onlyNewJobs`, the terms,
boards and filters together form the search whose memory is kept, so changing any of them starts
a new baseline.

## Example output

Every row has the same 31 columns: `title`, `company`, `location`, `remote`, `salary_min`,
`salary_max`, `salary_currency`, `salary_interval`, `salary_source`, `url`, `source_board`,
`posted_at`, `tags`, `description_snippet`, `description`, `scraped_at`, `actor_build`,
`actor_run_id`, `seniority`, `job_type`, `company_logo`, `apply_url`, `expires_at`,
`timezone_restrictions`, `also_on_boards`, `job_id`, `salary_text`, `visa_sponsorship`,
`visa_sponsorship_evidence`, `relocation_assistance`, `relocation_assistance_evidence`.

One of the 4 rows of the run shown above. This Remote OK posting was also listed on We Work
Remotely; the two copies were merged into one row, billed once, and `also_on_boards` names the
other board. On this page `description_snippet` and `description` are cut to their first
sentence and `actor_build` / `actor_run_id` are replaced, because they named the private test
copy. All 4 rows, with longer text, are in
[`examples/sample-output.json`](examples/sample-output.json) and
[`examples/sample-output.csv`](examples/sample-output.csv). They are company job postings and hold
no personal contact data.

```json
{
  "title": "Operations Expert with Python for AI Supply Chain Task Design",
  "company": "Toptal",
  "location": "Anywhere in the World",
  "remote": true,
  "salary_min": null,
  "salary_max": null,
  "salary_currency": null,
  "salary_interval": null,
  "salary_source": null,
  "url": "https://remoteOK.com/remote-jobs/remote-operations-expert-with-python-for-ai-supply-chain-task-design-toptal-1137690",
  "source_board": "remoteok",
  "posted_at": "2026-11-05",
  "tags": ["Docker", "Git", "Inventory Management", "Supply Chain", "Microsoft Excel", "Python", "SAP", "SAP Production Planning", "SQL", "Supply Chain Operations", "All Other Remote"],
  "description_snippet": "Overview A fast-growing AI data company is hiring supply chain practitioners to design expert-level Terminal-Bench tasks for evaluating AI agents. …",
  "description": "Overview A fast-growing AI data company is hiring supply chain practitioners to design expert-level Terminal-Bench tasks for evaluating AI agents. …",
  "scraped_at": "2026-12-04T16:28:52Z",
  "actor_build": "<build of the test copy>",
  "actor_run_id": "<run id>",
  "seniority": "unknown",
  "job_type": "unknown",
  "company_logo": null,
  "apply_url": null,
  "expires_at": "2026-12-04",
  "timezone_restrictions": null,
  "also_on_boards": ["weworkremotely"],
  "job_id": "d373487bbd3e4955",
  "salary_text": "",
  "visa_sponsorship": null,
  "visa_sponsorship_evidence": null,
  "relocation_assistance": null,
  "relocation_assistance_evidence": null
}
```

Columns worth knowing:

- `job_id` is a 16-hex fingerprint of the job's canonical URL, stable across runs: use it as the
  upsert key in a sheet or database. It is the same identity `onlyNewJobs` remembers.
- `salary_min` / `salary_max` are annualized (hourly ×2080, daily ×260, weekly ×52, fortnightly ×26,
  monthly ×12) and filled only when the board publishes a figure; `salary_text` is the same figure
  as one readable string, `""` when there is none.
- `seniority` and `job_type` are derived from the board's own fields, else from title keywords, and
  read `unknown` when neither says.
- `visa_sponsorship` and `relocation_assistance` are `true` or `false` only when the posting's own
  text says so, with that sentence in the `_evidence` column; otherwise `null`.

## Boards

| Board id | Source | Notes |
|---|---|---|
| `remoteok` | Remote OK public API | `url` links to the job's Remote OK page, as Remote OK's API terms ask. |
| `weworkremotely` | We Work Remotely all-jobs RSS feed plus 13 category feeds | `expires_at` comes from the feed. |
| `working_nomads` | Working Nomads jobs API | No salary data. |
| `devitjobs_us`, `devitjobs_uk` | DevITjobs job feeds | Remote rows only. Structured annual salaries on most rows; no description text. |
| `remotive` | Remotive remote-jobs API | One request per run reads the whole active feed. |
| `jobicy` | Jobicy API v2 | Up to 200 rows per request. |
| `himalayas` | Himalayas jobs API | The deepest source: a crawl of up to 750 pages of 20 rows inside a time budget of at most 300 seconds. |
| `hn_hiring` | Newest Hacker News "Ask HN: Who is hiring?" thread | Only posts that say "remote" are kept. |
| `arbeitnow` (opt-in) | Arbeitnow job board API | Germany-centric; remote rows only; no salary field. Joins only when you list it. |

`muse` is still accepted in `boards`, but The Muse closed its public jobs API in November 2026, so
it is never searched or billed.

## Pricing

Pay per delivered job, from the actor's live pricing record (read 2026-12-18 from the public Apify Store API; the
[Pricing tab](https://apify.com/flash_scraper/remote-job-aggregator/pricing) on the actor page is
always authoritative):

| Apify plan tier | Per delivered job | Per 1,000 jobs |
|---|---|---|
| Free | $0.003 | $3.00 |
| Bronze | $0.0027 | $2.70 |
| Silver | $0.0024 | $2.40 |
| Gold | $0.0021 | $2.10 |

Each run also bills one "Actor start" event of $0.00005 (one per GB of run memory, minimum one;
this actor's runs use at most 1 GB).

- Cross-board duplicates (the same URL, or the same title and company) are merged before billing
  and billed once.
- A row a filter removes is never billed, and a run that delivers no jobs bills no jobs.
- `max_total_charge_usd` / `--max-charge-usd` (Apify's `maxTotalChargeUsd`) caps a run's charge:
  the actor then delivers only as many jobs as the cap pays for.
- Apify's free plan includes $5 of platform usage every month and needs no credit card
  ([apify.com/pricing](https://apify.com/pricing), read 2026-12-04). Spent on this actor alone,
  that is about 1,600 jobs a month.

## Limits

- **Feed-limited depth.** A run reads what each board's public feed serves right now; it cannot
  page back through years of postings. In the 2026-12-04 test run, Remote OK offered 24 remote rows
  and We Work Remotely 1,941. Himalayas is the deep source (see [Boards](#boards)). One run
  delivers at most 4,000 jobs.
- **Run time** goes from seconds (single-request boards, as in the curl example) to several
  minutes when the Himalayas crawl runs; the two-board test run above took 22 seconds.
- **Keyword matching happens on the actor**, on the text you get back: titles only by default in
  API calls, tags and the first 500 description characters too with `matchDescriptions`. A Python
  job titled "Backend Engineer" does not match `python` in title-only mode.
- **Salary only where a board publishes one.** On the actor's measured default run of 100 jobs
  (2026-08-15) 35% of rows carried a salary. DevITjobs publishes one on most rows; Working Nomads
  and Arbeitnow publish none. Figures parsed from posting text are best-effort.
- **Boards change and sometimes fail.** A board that is down or blocked on a run is named in the
  run's log and in `RUN_SUMMARY.boards_status` (status `failed`), and it delivers and bills nothing.
  Whether devitjobs.uk serves its feed depends on the requesting IP; when it redirects instead,
  `devitjobs_uk` reads `failed` for that run.
- **Hacker News rows are parsed from free-form community posts**, so expect the occasional odd
  company or title split.
- **Visa and relocation flags read English phrasing**; an offer worded another way, or in another
  language, stays `null`.
- **Not LinkedIn, Indeed or Glassdoor.** This actor covers remote-first boards. The same publisher's
  [Job Scraper API](https://apify.com/flash_scraper/multi-jobboard-scraper) covers those
  three.
- **Fair use.** Jobicy asks for at most one automated poll an hour and Remotive advises at most four
  requests a day, so schedule this actor at most hourly; daily is the cadence the boards' own
  refresh cycles justify.

## FAQ

### Is there a remote jobs API that does not need an API key?

The boards this actor reads are public and keyless, and the actor needs no proxy or login. To run
it you need an Apify account and its API token, and Apify bills your account per delivered job:
$0.003 on the free plan, whose $5 monthly usage credit covers about 1,600 jobs.

### Which remote job boards does this remote job aggregator cover?

Nine boards by default: RemoteOK, We Work Remotely, Working Nomads, DevITjobs US, DevITjobs UK,
Remotive, Jobicy, Himalayas and the Hacker News "Who is hiring?" thread. Arbeitnow is opt-in. The
same role found on several boards is merged into one row by canonical URL and by title plus
company, and `also_on_boards` lists the other boards.

### How do I get only new remote jobs every day?

Set `onlyNewJobs: true` and run the same input on a schedule: the first run is the baseline, and
each later run delivers only postings that earlier `onlyNewJobs` runs of that search did not
deliver. A day with nothing new delivers 0 jobs and bills no jobs. Use
[the GitHub Actions recipe](#daily-new-remote-jobs-on-github-actions), an Apify schedule, or try
the ready-made
[daily new remote data analyst jobs alert](https://apify.com/flash_scraper/remote-job-aggregator/examples/remote-new-jobs-alert-data-analyst)
on Apify.

### Can I get remote job listings as a CSV or Excel file?

Yes. The CLI writes CSV (`--csv`) and JSON (`--json`); `write_csv` does the same in Python. On
Apify, the run's Output tab exports CSV, XLSX and JSON, and the dataset API takes `format=csv`.
Lists such as `tags` become `; `-separated text in this repository's CSV.

### Does it include salaries and visa sponsorship?

Salaries when a board publishes one, annualized so boards compare (35% of rows on the actor's
measured default run of 2026-08-15). Visa sponsorship and relocation help are flagged only when the posting's
own text says so; `visaSponsorship: "offered"` keeps just those postings, and the evidence
sentence ships with each flag.

### Can I republish these jobs on my own job board?

Not freely: each board's API terms apply to you. Remotive and Himalayas ask that their jobs are not
resubmitted to third-party job sites or aggregators, Jobicy asks you to keep it as the source with
its job URL, and Remote OK asks for a followed link back to the job's Remote OK page naming Remote
OK as the source. Every row links to its posting in `url` and names its board in `source_board`.

## Use it from an AI agent (MCP)

The [Apify MCP server](https://docs.apify.com/platform/integrations/mcp) at
`https://mcp.apify.com` exposes this actor to MCP clients such as Claude, ChatGPT or Cursor as the
tool `flash_scraper--remote-job-aggregator`; load only this actor with
`https://mcp.apify.com?tools=flash_scraper/remote-job-aggregator`. The agent's runs bill the Apify
account it connects with, at the same per-job price.

## Repository layout

| Path | What it is |
|---|---|
| `remote_jobs_api/client.py` | `RemoteJobsClient`: start a run, wait, read rows and `RUN_SUMMARY`; `build_run_input()` maps Python arguments to the actor's fields and checks them. |
| `remote_jobs_api/cli.py` | The `remote-jobs-api` command (`python3 -m remote_jobs_api`). |
| `remote_jobs_api/export.py` | CSV, JSON and Markdown-table writers in the actor's column order. |
| `examples/` | The 10-line quick start, a client example, and real output as JSON and CSV. |
| `recipes/daily-new-remote-jobs.yml` | GitHub Actions workflow: daily only-new remote jobs as a CSV artifact. |
| `tests/` | Unit tests against a local fake of the Apify API: no token, no network, no runs. |
| `.github/workflows/tests.yml` | Runs those tests on Python 3.9, 3.12 and 3.14 on every push and pull request. |
| `GITHUB_META.json` | The repository's description, homepage and topics for the GitHub About box. |

## Development

```bash
python3 -m unittest discover -s tests
```

The tests use only the standard library. HTTP goes to a small fake of the Apify API on
`127.0.0.1`, so they need no token and start no runs.

## Guides

- [Best Remote Job Scrapers on Apify in 2026, Compared](https://zakriaz.github.io/flash-scrape-blog/best-remote-job-scrapers-apify-2026/): a dated comparison of remote job scrapers on the Apify Store.

## License

The code in this repository is MIT licensed (see [LICENSE](LICENSE)). The job postings belong to
their employers and to the boards that publish them; this project is not affiliated with those
boards. Maintained by Flash Scrape, the publisher of the
[Remote Jobs Scraper](https://apify.com/flash_scraper/remote-job-aggregator) actor on Apify.
