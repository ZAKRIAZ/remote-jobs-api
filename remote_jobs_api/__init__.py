"""Remote jobs API for Python: run the Remote Jobs Scraper actor on Apify and read the jobs.

One run sweeps RemoteOK, We Work Remotely, Working Nomads, DevITjobs US and UK, Remotive,
Jobicy, Himalayas and the Hacker News "Who is hiring?" thread (Arbeitnow on request) into
one deduplicated feed. The client uses your own Apify API token (``APIFY_TOKEN``); the run
executes in your Apify account and Apify bills it per delivered job.

    from remote_jobs_api import RemoteJobsClient

    result = RemoteJobsClient().search(["python"], max_items=50)
    for job in result.items:
        print(job["posted_at"], job["title"], job["company"], job["url"])
"""

from ._version import __version__
from .client import (
    ACTOR_ID,
    ACTOR_URL,
    BOARDS,
    DEFAULT_BOARDS,
    JOB_TYPES,
    OPT_IN_BOARDS,
    SENIORITY_LEVELS,
    ApifyApiError,
    ApifyConnectionError,
    MissingTokenError,
    RemoteJobsClient,
    RemoteJobsError,
    RunResult,
    WaitTimeoutError,
    build_run_input,
)
from .export import COLUMNS, markdown_table, to_csv_string, write_csv, write_json

__all__ = [
    "__version__",
    "ACTOR_ID",
    "ACTOR_URL",
    "BOARDS",
    "COLUMNS",
    "DEFAULT_BOARDS",
    "JOB_TYPES",
    "OPT_IN_BOARDS",
    "SENIORITY_LEVELS",
    "ApifyApiError",
    "ApifyConnectionError",
    "MissingTokenError",
    "RemoteJobsClient",
    "RemoteJobsError",
    "RunResult",
    "WaitTimeoutError",
    "build_run_input",
    "markdown_table",
    "to_csv_string",
    "write_csv",
    "write_json",
]
