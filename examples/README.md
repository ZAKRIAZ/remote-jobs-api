# Examples

| File | What it is |
|---|---|
| [`quickstart_apify_client.py`](quickstart_apify_client.py) | The 10-line quick start with the official `apify-client` package (`pip install apify-client`; apify-client 3.x needs Python 3.11+). |
| [`search_with_client.py`](search_with_client.py) | A search with this repository's client (standard library only, Python 3.9+): two terms, a 30-day date filter, a spend cap and a CSV export. |
| [`sample-output.json`](sample-output.json) | Real rows returned by the actor, as JSON. |
| [`sample-output.csv`](sample-output.csv) | The same rows as written by `remote_jobs_api.write_csv` (the CLI's `--csv`). |

Both scripts start a real run of the actor in your Apify account, and Apify bills it: each one asks
for at most 50 jobs, which is at most $0.15 at the free-plan rate of $0.003 per job, plus the
$0.00005 start fee.

## Where the sample rows come from

They are the 4 rows one run returned on 2026-12-04 for this input:

```json
{ "searchTerms": ["python"], "maxItems": 5, "boards": ["remoteok", "weworkremotely"] }
```

The run was started with this repository's CLI against a private copy of the actor built from its
live source. Its status message began:

> Done — 4 remote job(s) delivered for “python” from 2/2 boards (remoteok 3/24 · weworkremotely 1/1941); 1 cross-board duplicate(s) merged.

That merge is visible in the first row: a Remote OK posting whose `also_on_boards` is
`["weworkremotely"]`.

Only these changes were made to the rows:

- `description` is cut to its first 500 characters (the same text as `description_snippet`).
  The actor ships the first 2,000 characters, or the full text with `includeDescription`.
- `actor_build` and `actor_run_id` are replaced with placeholders, because they identified the
  private test copy.

No other value was changed, and the rows hold no personal contact data: they are company job
postings. The postings belong to their employers and boards; every row links to its source in `url`.
