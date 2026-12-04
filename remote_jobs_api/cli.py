"""Command line for the remote jobs API: run the actor, then save the jobs as CSV / JSON / Markdown.

    export APIFY_TOKEN=...          # your own Apify API token; Apify bills your account
    python -m remote_jobs_api python "data engineer" --max-items 50 --csv jobs.csv

Exit codes: 0 the run SUCCEEDED (also when it delivered 0 rows), 1 the run ended FAILED,
TIMED-OUT or ABORTED (or --max-wait passed first), 2 bad arguments or no token,
3 the Apify API could not be reached or refused the request.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Callable, Dict, List, Optional, Sequence

from ._version import __version__
from .client import (
    ACTOR_ID,
    ACTOR_URL,
    DEFAULT_BOARDS,
    JOB_TYPES,
    MAX_ITEMS_LIMIT,
    OPT_IN_BOARDS,
    RELOCATION_OPTIONS,
    SENIORITY_LEVELS,
    VISA_OPTIONS,
    ApifyApiError,
    ApifyConnectionError,
    MissingTokenError,
    RemoteJobsClient,
    RunResult,
    WaitTimeoutError,
    build_run_input,
)
from .export import markdown_table, write_csv, write_json

EXIT_OK = 0
EXIT_RUN_NOT_SUCCEEDED = 1
EXIT_USAGE = 2
EXIT_API = 3


def _split(values: Optional[Sequence[str]]) -> Optional[List[str]]:
    """``["a,b", "c"]`` -> ``["a", "b", "c"]``; nothing given stays ``None`` (field left out)."""
    if not values:
        return None
    out: List[str] = []
    for value in values:
        out.extend(part.strip() for part in value.split(","))
    return [part for part in out if part] or None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="remote-jobs-api",
        description=(
            "Remote jobs API from the command line: runs the Remote Jobs Scraper actor "
            "(%s) with your APIFY_TOKEN and saves the deduplicated remote jobs. The run "
            "executes in your Apify account and Apify bills it per delivered job." % ACTOR_URL
        ),
        epilog="Fields without a flag can be sent with --input-json. Docs: %s" % ACTOR_URL,
    )
    parser.add_argument("terms", nargs="*", help="search terms, any one matches (OR); none = every remote job")

    what = parser.add_argument_group("what to fetch")
    what.add_argument("--terms", dest="terms_csv", action="append", metavar="LIST",
                      help="comma-separated search terms (handy in CI), added to the positional ones")
    what.add_argument("--max-items", type=int, metavar="N",
                      help="max deduplicated jobs per run, 1-%d (actor default 100)" % MAX_ITEMS_LIMIT)
    what.add_argument("--boards", action="append", metavar="LIST",
                      help="comma-separated board ids; default: every live board (%s); opt-in: %s"
                           % (", ".join(DEFAULT_BOARDS), ", ".join(OPT_IN_BOARDS)))
    what.add_argument("--match-descriptions", action="store_true",
                      help="match terms in tags and the first 500 description characters too (API default: title only)")
    what.add_argument("--include-description", action="store_true",
                      help="full description text instead of the first 2,000 characters")
    what.add_argument("--only-new", action="store_true",
                      help="onlyNewJobs: skip postings earlier --only-new runs of this exact search delivered "
                           "(90-day memory in your Apify account; the first run is the baseline)")

    filters = parser.add_argument_group("filters (applied before billing)")
    filters.add_argument("--posted-within-days", type=int, metavar="N", help="drop postings older than N days (0-365)")
    filters.add_argument("--salary-min", type=int, metavar="N", help="drop postings whose annualized salary is below N")
    filters.add_argument("--countries", action="append", metavar="LIST",
                         help="ISO-2 codes, names or regions (US, Canada, EU, LATAM, APAC, EMEA, Americas)")
    filters.add_argument("--seniority", action="append", metavar="LIST", help=", ".join(SENIORITY_LEVELS))
    filters.add_argument("--job-types", action="append", metavar="LIST", help=", ".join(JOB_TYPES))
    filters.add_argument("--exclude-keywords", action="append", metavar="LIST", help="drop titles naming any of these")
    filters.add_argument("--exclude-companies", action="append", metavar="LIST", help="drop these companies")
    filters.add_argument("--visa", choices=VISA_OPTIONS, help="visaSponsorship filter")
    filters.add_argument("--relocation", choices=RELOCATION_OPTIONS, help="relocationAssistance filter")
    filters.add_argument("--strict-filters", action="store_true",
                         help="also drop rows that lack the data an active filter needs")

    other = parser.add_argument_group("alerts and raw input")
    other.add_argument("--webhook-url", metavar="URL",
                       help="Slack / Discord / any URL: the actor posts a digest when a run delivers rows")
    other.add_argument("--input-json", metavar="JSON", help="raw actor input fields, merged last")

    run = parser.add_argument_group("run options")
    run.add_argument("--max-charge-usd", type=float, metavar="USD",
                     help="cap what this run may charge your account (Apify maxTotalChargeUsd)")
    run.add_argument("--timeout", type=int, metavar="SECS", help="run timeout in seconds (actor default 3600)")
    run.add_argument("--memory", type=int, metavar="MB", help="run memory in MB")
    run.add_argument("--max-wait", type=float, metavar="SECS",
                     help="stop waiting after SECS (the run keeps going on Apify)")
    run.add_argument("--actor", default=ACTOR_ID, help="actor to run (default: %(default)s)")

    out = parser.add_argument_group("output")
    out.add_argument("--csv", metavar="PATH", help="write the jobs as CSV (header only when there are none)")
    out.add_argument("--json", metavar="PATH", help="write the jobs as a JSON array ('-' = stdout)")
    out.add_argument("--markdown", metavar="PATH",
                     help="append a Markdown table, e.g. to $GITHUB_STEP_SUMMARY")
    out.add_argument("--summary", metavar="PATH", help="write the run's RUN_SUMMARY receipt as JSON")
    out.add_argument("--show", type=int, default=20, metavar="N", help="jobs to print to the terminal (default 20)")
    out.add_argument("--dry-run", action="store_true", help="print the actor input and exit; nothing is sent")
    out.add_argument("-q", "--quiet", action="store_true", help="no progress or job list on the terminal")
    parser.add_argument("--version", action="version", version="%(prog)s " + __version__)
    return parser


def input_from_args(args: argparse.Namespace) -> Dict[str, Any]:
    """The actor input the parsed arguments describe (raises ValueError on bad values)."""
    terms = list(args.terms or []) + (_split(args.terms_csv) or [])
    extra = None
    if args.input_json:
        try:
            extra = json.loads(args.input_json)
        except ValueError as exc:
            raise ValueError("--input-json is not valid JSON: %s" % exc)
        if not isinstance(extra, dict):
            raise ValueError("--input-json must be a JSON object")
    return build_run_input(
        terms or None,
        max_items=args.max_items,
        boards=_split(args.boards),
        only_new=True if args.only_new else None,
        match_descriptions=True if args.match_descriptions else None,
        include_description=True if args.include_description else None,
        posted_within_days=args.posted_within_days,
        salary_min_annual=args.salary_min,
        countries=_split(args.countries),
        seniority=_split(args.seniority),
        job_types=_split(args.job_types),
        exclude_keywords=_split(args.exclude_keywords),
        exclude_companies=_split(args.exclude_companies),
        visa_sponsorship=args.visa,
        relocation_assistance=args.relocation,
        strict_filters=True if args.strict_filters else None,
        webhook_url=args.webhook_url,
        extra=extra,
    )


def _err(message: str) -> None:
    print(message, file=sys.stderr)


def _job_lines(items: Sequence[Dict[str, Any]], show: int) -> List[str]:
    lines = []
    for job in items[: max(0, show)]:
        parts = [str(job.get("title") or "(untitled)"), str(job.get("company") or "-")]
        if job.get("location"):
            parts.append(str(job["location"]))
        if job.get("salary_text"):
            parts.append(str(job["salary_text"]))
        lines.append("%-10s  %s" % (job.get("posted_at") or "", " | ".join(parts)))
        lines.append("%-10s  %s" % ("", job.get("url") or ""))
    if len(items) > show > -1:
        lines.append("... and %d more" % (len(items) - show))
    return lines


def _markdown_report(result: RunResult, run_input: Dict[str, Any]) -> str:
    count = len(result.items)
    kind = "new remote job(s)" if run_input.get("onlyNewJobs") else "remote job(s)"
    lines = ["### %d %s - run %s" % (count, kind, result.status), ""]
    if result.status_message:
        lines.append("> " + result.status_message.replace("\n", " "))
        lines.append("")
    lines.append("Run: %s" % result.console_url)
    lines.append("")
    if count:
        lines.append(markdown_table(result.items))
    return "\n".join(lines) + "\n"


def main(
    argv: Optional[Sequence[str]] = None,
    *,
    client_factory: Optional[Callable[..., RemoteJobsClient]] = None,
) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        run_input = input_from_args(args)
    except ValueError as exc:
        parser.print_usage(sys.stderr)
        _err("%s: error: %s" % (parser.prog, exc))
        return EXIT_USAGE

    if args.dry_run:
        print(json.dumps(run_input, indent=2, ensure_ascii=False))
        return EXIT_OK

    log = (lambda message: None) if args.quiet else _err
    factory = client_factory or RemoteJobsClient
    try:
        client = factory(actor_id=args.actor)
    except MissingTokenError as exc:
        _err(str(exc))
        return EXIT_USAGE

    try:
        started = client.start_run(
            run_input,
            max_total_charge_usd=args.max_charge_usd,
            timeout_secs=args.timeout,
            memory_mbytes=args.memory,
        )
        log("Started run %s: %s" % (started.get("id"), RunResult(run=started).console_url))
        log("Waiting for it to finish (a Himalayas crawl can take a few minutes)...")
        finished = client.wait_for_run(started["id"], max_wait_secs=args.max_wait)
        result = client.collect(finished)
    except WaitTimeoutError as exc:
        _err(str(exc))
        return EXIT_RUN_NOT_SUCCEEDED
    except (ApifyApiError, ApifyConnectionError) as exc:
        _err(str(exc))
        return EXIT_API

    log("Run %s: %d job(s) in the dataset. %s" % (result.status, len(result.items), result.console_url))
    if result.status_message:
        log("Actor status: %s" % result.status_message)
    if result.charged_events:
        log("Charged events: %s" % ", ".join("%s x%s" % kv for kv in sorted(result.charged_events.items())))

    if args.csv:
        write_csv(result.items, args.csv)
        log("Wrote %d job(s) to %s" % (len(result.items), args.csv))
    if args.json == "-":
        write_json(result.items, sys.stdout)
    elif args.json:
        write_json(result.items, args.json)
        log("Wrote %d job(s) to %s" % (len(result.items), args.json))
    if args.summary:
        with open(args.summary, "w", encoding="utf-8") as handle:
            json.dump(result.summary, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    if args.markdown:
        with open(args.markdown, "a", encoding="utf-8") as handle:
            handle.write(_markdown_report(result, run_input))

    if not args.quiet and args.json != "-":
        for line in _job_lines(result.items, args.show):
            print(line)

    return EXIT_OK if result.succeeded else EXIT_RUN_NOT_SUCCEEDED


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
