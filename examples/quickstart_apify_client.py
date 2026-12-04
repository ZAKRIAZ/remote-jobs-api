# pip install apify-client   then   export APIFY_TOKEN=<your Apify API token>
import os
from apify_client import ApifyClient

client = ApifyClient(os.environ["APIFY_TOKEN"])
run = client.actor("flash_scraper/remote-job-aggregator").call(
    run_input={"searchTerms": ["python"], "maxItems": 50}
)
for job in client.dataset(run.default_dataset_id).iterate_items():
    print(job["posted_at"], job["title"], "|", job["company"], "|", job["url"])
