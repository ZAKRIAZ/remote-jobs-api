"""Search remote jobs with this repository's client (standard library only) and save a CSV.

    export APIFY_TOKEN=<your Apify API token>
    python3 examples/search_with_client.py

The run executes in your Apify account and Apify bills it per delivered job.
"""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))  # run from a clone, no install needed

from remote_jobs_api import RemoteJobsClient, write_csv  # noqa: E402

client = RemoteJobsClient()  # reads APIFY_TOKEN
result = client.search(
    ["python", "data engineer"],  # any term matches; titles only unless match_descriptions=True
    max_items=50,  # at most 50 jobs: $0.15 at the free-plan rate
    posted_within_days=30,  # drop postings older than 30 days (removed rows are not billed)
    max_total_charge_usd=0.20,  # hard cap on what this run may charge
)

print(result.status, "-", result.status_message)
for job in result.items[:10]:
    print(job["posted_at"], job["title"], "|", job["company"], "|", job["url"])

write_csv(result.items, "remote-jobs.csv")
print("Saved %d jobs to remote-jobs.csv. Run: %s" % (len(result.items), result.console_url))
if result.summary:  # the actor's RUN_SUMMARY receipt
    print("delivered:", result.summary.get("delivered"), "charged:", result.summary.get("charged"))
