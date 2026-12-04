"""Dependency-free client for the Remote Jobs Scraper actor on Apify.

The client starts a run of ``flash_scraper/remote-job-aggregator`` with *your* Apify API
token, waits for the run to finish and reads the rows from the run's dataset. The run
executes in your Apify account, and Apify bills your account for it (per delivered job,
see the README's Pricing section).

Only the Python standard library is used, so the module works anywhere Python 3.9+ runs,
including a GitHub Actions runner without ``pip install``.
"""

from __future__ import annotations

import http.client
import json
import os
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, Iterator, List, Mapping, Optional

from ._version import __version__

ACTOR_ID = "flash_scraper~remote-job-aggregator"
"""API form of the actor name ``flash_scraper/remote-job-aggregator``."""

ACTOR_URL = "https://apify.com/flash_scraper/remote-job-aggregator"
API_BASE = "https://api.apify.com/v2"
CONSOLE_RUN_URL = "https://console.apify.com/view/runs/{run_id}"
TOKEN_ENV = "APIFY_TOKEN"

# Values the actor's input schema accepted when this client was written (build 0.1.74,
# 2026-12-04). For a field this module does not know about, pass it through ``extra``.
DEFAULT_BOARDS = (
    "remoteok",
    "weworkremotely",
    "working_nomads",
    "devitjobs_us",
    "devitjobs_uk",
    "remotive",
    "jobicy",
    "himalayas",
    "hn_hiring",
)
OPT_IN_BOARDS = ("arbeitnow",)
CLOSED_BOARDS = ("muse",)  # still accepted by the actor, never searched or billed
BOARDS = DEFAULT_BOARDS + OPT_IN_BOARDS + CLOSED_BOARDS
SENIORITY_LEVELS = ("entry", "junior", "mid", "senior", "lead", "staff", "principal", "manager", "director")
JOB_TYPES = ("full-time", "part-time", "contract", "internship", "freelance")
VISA_OPTIONS = ("any", "offered", "not_refused")
RELOCATION_OPTIONS = ("any", "offered")
MAX_ITEMS_LIMIT = 4000
MAX_SEARCH_TERMS = 10
MAX_POSTED_WITHIN_DAYS = 365

TERMINAL_STATUSES = frozenset({"SUCCEEDED", "FAILED", "TIMED-OUT", "ABORTED"})
USER_AGENT = "remote-jobs-api/%s (+%s)" % (__version__, ACTOR_URL)


class RemoteJobsError(Exception):
    """Base class for every error this module raises on purpose."""


class MissingTokenError(RemoteJobsError, ValueError):
    """No Apify API token was given and ``APIFY_TOKEN`` is not set."""


class ApifyApiError(RemoteJobsError):
    """The Apify API answered with an HTTP error status."""

    def __init__(self, status: int, message: str, error_type: str = "", method: str = "", path: str = ""):
        self.status = status
        self.message = message
        self.error_type = error_type
        self.method = method
        self.path = path
        super().__init__(str(self))

    def __str__(self) -> str:
        kind = " %s" % self.error_type if self.error_type else ""
        return "Apify API %s %s answered HTTP %s%s: %s" % (self.method, self.path, self.status, kind, self.message)


class ApifyConnectionError(RemoteJobsError):
    """The Apify API could not be reached (network error or timeout)."""


class WaitTimeoutError(RemoteJobsError):
    """``max_wait_secs`` passed while the run was still going. The run keeps running on Apify."""

    def __init__(self, run: Mapping[str, Any]):
        self.run = dict(run)
        run_id = self.run.get("id", "?")
        super().__init__(
            "run %s is still %s; it keeps going on Apify: %s"
            % (run_id, self.run.get("status", "running"), _console_url(self.run))
        )


def _console_url(run: Mapping[str, Any]) -> str:
    return run.get("consoleUrl") or CONSOLE_RUN_URL.format(run_id=run.get("id", ""))


@dataclass
class RunResult:
    """One finished run: the run object, its dataset rows and its ``RUN_SUMMARY`` record."""

    run: Dict[str, Any]
    items: List[Dict[str, Any]] = field(default_factory=list)
    summary: Optional[Dict[str, Any]] = None

    @property
    def run_id(self) -> Optional[str]:
        return self.run.get("id")

    @property
    def status(self) -> Optional[str]:
        return self.run.get("status")

    @property
    def status_message(self) -> Optional[str]:
        return self.run.get("statusMessage")

    @property
    def succeeded(self) -> bool:
        return self.status == "SUCCEEDED"

    @property
    def dataset_id(self) -> Optional[str]:
        return self.run.get("defaultDatasetId")

    @property
    def key_value_store_id(self) -> Optional[str]:
        return self.run.get("defaultKeyValueStoreId")

    @property
    def console_url(self) -> str:
        return _console_url(self.run)

    @property
    def charged_events(self) -> Dict[str, Any]:
        """Pay-per-event counts Apify recorded for the run, e.g. ``{"apify-actor-start": 1, ...}``."""
        return dict(self.run.get("chargedEventCounts") or {})


def _clean_list(name: str, values: Optional[Iterable[str]]) -> Optional[List[str]]:
    """A list of non-empty, stripped strings; a bare string counts as a one-item list."""
    if values is None:
        return None
    if isinstance(values, str):
        values = [values]
    out = []
    for value in values:
        if not isinstance(value, str):
            raise ValueError("%s must contain strings, got %r" % (name, value))
        value = value.strip()
        if value:
            out.append(value)
    return out


def _check_choices(name: str, values: List[str], allowed: Iterable[str]) -> None:
    allowed = tuple(allowed)
    bad = [v for v in values if v not in allowed]
    if bad:
        raise ValueError("%s: unknown value(s) %s; allowed: %s" % (name, ", ".join(bad), ", ".join(allowed)))


def _check_int(name: str, value: Any, low: int, high: Optional[int] = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("%s must be an integer, got %r" % (name, value))
    if value < low or (high is not None and value > high):
        span = "%d-%d" % (low, high) if high is not None else ">= %d" % low
        raise ValueError("%s must be %s, got %d" % (name, span, value))
    return value


def build_run_input(
    search_terms: Optional[Iterable[str]] = None,
    *,
    max_items: Optional[int] = None,
    boards: Optional[Iterable[str]] = None,
    only_new: Optional[bool] = None,
    match_descriptions: Optional[bool] = None,
    include_description: Optional[bool] = None,
    posted_within_days: Optional[int] = None,
    salary_min_annual: Optional[int] = None,
    countries: Optional[Iterable[str]] = None,
    seniority: Optional[Iterable[str]] = None,
    job_types: Optional[Iterable[str]] = None,
    exclude_keywords: Optional[Iterable[str]] = None,
    exclude_companies: Optional[Iterable[str]] = None,
    visa_sponsorship: Optional[str] = None,
    relocation_assistance: Optional[str] = None,
    strict_filters: Optional[bool] = None,
    webhook_url: Optional[str] = None,
    extra: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Build the actor input (camelCase keys) from Python arguments.

    An argument left at ``None`` is left out of the input, so the actor applies its own
    default. That matters for ``onlyNewJobs``: the actor keys its memory on the search
    signature (terms, boards and the filters you set), so an input that adds a filter
    starts a fresh baseline. ``extra`` is merged last and can set any other input field.
    """
    run_input: Dict[str, Any] = {}

    terms = _clean_list("search_terms", search_terms)
    if terms is not None:
        if len(terms) > MAX_SEARCH_TERMS:
            raise ValueError(
                "the actor reads at most %d search terms per run, got %d" % (MAX_SEARCH_TERMS, len(terms))
            )
        run_input["searchTerms"] = terms

    if match_descriptions is not None:
        run_input["matchDescriptions"] = bool(match_descriptions)

    board_list = _clean_list("boards", boards)
    if board_list is not None:
        if not board_list:
            raise ValueError("boards must name at least one board; leave it out to sweep every default board")
        _check_choices("boards", board_list, BOARDS)
        run_input["boards"] = board_list

    if max_items is not None:
        run_input["maxItems"] = _check_int("max_items", max_items, 1, MAX_ITEMS_LIMIT)
    if include_description is not None:
        run_input["includeDescription"] = bool(include_description)
    if only_new is not None:
        run_input["onlyNewJobs"] = bool(only_new)
    if posted_within_days is not None:
        run_input["postedWithinDays"] = _check_int("posted_within_days", posted_within_days, 0, MAX_POSTED_WITHIN_DAYS)
    if salary_min_annual is not None:
        run_input["salaryMinAnnual"] = _check_int("salary_min_annual", salary_min_annual, 0)

    for key, name, values, allowed in (
        ("countries", "countries", countries, None),
        ("seniority", "seniority", seniority, SENIORITY_LEVELS),
        ("jobTypes", "job_types", job_types, JOB_TYPES),
        ("excludeKeywords", "exclude_keywords", exclude_keywords, None),
        ("excludeCompanies", "exclude_companies", exclude_companies, None),
    ):
        cleaned = _clean_list(name, values)
        if cleaned is None:
            continue
        if allowed is not None:
            _check_choices(name, cleaned, allowed)
        run_input[key] = cleaned

    if visa_sponsorship is not None:
        _check_choices("visa_sponsorship", [visa_sponsorship], VISA_OPTIONS)
        run_input["visaSponsorship"] = visa_sponsorship
    if relocation_assistance is not None:
        _check_choices("relocation_assistance", [relocation_assistance], RELOCATION_OPTIONS)
        run_input["relocationAssistance"] = relocation_assistance
    if strict_filters is not None:
        run_input["strictFilters"] = bool(strict_filters)
    if webhook_url is not None:
        if not webhook_url.startswith(("https://", "http://")):
            raise ValueError("webhook_url must start with https:// or http://")
        run_input["webhookUrl"] = webhook_url

    if extra:
        run_input.update(dict(extra))
    return run_input


def _actor_path_id(actor_id: str) -> str:
    """``user/actor`` -> ``user~actor`` (the form the API path takes)."""
    return actor_id.strip().replace("/", "~")


class RemoteJobsClient:
    """Run the Remote Jobs Scraper actor and read its results over the Apify REST API.

    >>> client = RemoteJobsClient()                       # reads APIFY_TOKEN
    >>> result = client.search(["python"], max_items=50)  # starts a run, waits, reads rows
    >>> for job in result.items:
    ...     print(job["title"], job["company"], job["url"])
    """

    def __init__(
        self,
        token: Optional[str] = None,
        *,
        actor_id: str = ACTOR_ID,
        api_base: str = API_BASE,
        request_timeout: float = 90.0,
        max_retries: int = 4,
        poll_interval: float = 1.0,
        opener: Optional[urllib.request.OpenerDirector] = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ):
        token = token or os.environ.get(TOKEN_ENV, "")
        token = token.strip()
        if not token:
            raise MissingTokenError(
                "No Apify API token. Set the %s environment variable (Apify Console -> "
                "Settings -> API & Integrations) or pass token=..." % TOKEN_ENV
            )
        self._token = token
        self.actor_id = _actor_path_id(actor_id)
        self.api_base = api_base.rstrip("/")
        self.request_timeout = request_timeout
        self.max_retries = max(0, int(max_retries))
        self.poll_interval = poll_interval
        self._opener = opener or urllib.request.build_opener()
        self._sleep = sleep
        self._clock = clock

    def __repr__(self) -> str:  # never show the token
        return "RemoteJobsClient(actor_id=%r, api_base=%r)" % (self.actor_id, self.api_base)

    # ------------------------------------------------------------------ HTTP

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[Mapping[str, Any]] = None,
        body: Any = None,
        allow_404: bool = False,
        with_headers: bool = False,
    ) -> Any:
        query = {k: v for k, v in (params or {}).items() if v is not None}
        url = self.api_base + path + ("?" + urllib.parse.urlencode(query) if query else "")
        data = None if body is None else json.dumps(body).encode("utf-8")
        headers = {
            "Authorization": "Bearer %s" % self._token,  # header, never the URL
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        }
        if data is not None:
            headers["Content-Type"] = "application/json; charset=utf-8"

        attempts = self.max_retries + 1
        for attempt in range(attempts):
            request = urllib.request.Request(url, data=data, method=method, headers=headers)
            last_try = attempt == attempts - 1
            try:
                with self._opener.open(request, timeout=self.request_timeout) as response:
                    raw = response.read()
                    response_headers = response.headers
                break
            except urllib.error.HTTPError as exc:
                status = exc.code
                error_body = _read_error_body(exc)
                if status == 404 and allow_404:
                    return (None, exc.headers) if with_headers else None
                # 429 never starts a run, so even a POST is safe to repeat. Other errors on a
                # POST are not retried: the run may have started, and a second POST would
                # start (and bill) a second run.
                retryable = status == 429 or (method == "GET" and status >= 500)
                if retryable and not last_try:
                    self._sleep(_backoff(attempt, exc.headers.get("Retry-After") if exc.headers else None))
                    continue
                error_type, message = _parse_error(error_body, exc.reason)
                raise ApifyApiError(status, message, error_type, method, path) from None
            # http.client.HTTPException covers a reply cut off mid-body (IncompleteRead).
            except (urllib.error.URLError, http.client.HTTPException, socket.timeout, TimeoutError,
                    ConnectionError) as exc:
                reason = getattr(exc, "reason", exc)
                if method == "GET" and not last_try:
                    self._sleep(_backoff(attempt, None))
                    continue
                hint = ""
                if method == "POST":
                    hint = " The run may still have started: check https://console.apify.com/actors/runs before retrying."
                raise ApifyConnectionError("%s %s failed: %s.%s" % (method, path, reason, hint)) from None

        parsed = _parse_body(raw)
        return (parsed, response_headers) if with_headers else parsed

    # ---------------------------------------------------------------- actor API

    def start_run(
        self,
        run_input: Optional[Mapping[str, Any]] = None,
        *,
        max_total_charge_usd: Optional[float] = None,
        timeout_secs: Optional[int] = None,
        memory_mbytes: Optional[int] = None,
        build: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Start a run and return the run object right away (status READY or RUNNING).

        ``max_total_charge_usd`` caps what the run may charge your account (Apify's
        ``maxTotalChargeUsd``); the actor then delivers only the rows that fit the cap.
        """
        params = {
            "maxTotalChargeUsd": max_total_charge_usd,
            "timeout": timeout_secs,
            "memory": memory_mbytes,
            "build": build,
        }
        payload = self._request("POST", "/acts/%s/runs" % self.actor_id, params=params, body=dict(run_input or {}))
        return payload["data"]

    def get_run(self, run_id: str, *, wait_secs: int = 0) -> Dict[str, Any]:
        """The run object; with ``wait_secs`` the API holds the answer until the run ends (max 60 s)."""
        params = {"waitForFinish": max(0, min(60, int(wait_secs)))} if wait_secs else None
        return self._request("GET", "/actor-runs/%s" % _quote(run_id), params=params)["data"]

    def wait_for_run(self, run_id: str, *, max_wait_secs: Optional[float] = None) -> Dict[str, Any]:
        """Poll until the run reaches SUCCEEDED, FAILED, TIMED-OUT or ABORTED.

        Raises :class:`WaitTimeoutError` when ``max_wait_secs`` passes first; the run
        itself keeps going on Apify.
        """
        deadline = None if max_wait_secs is None else self._clock() + max_wait_secs
        while True:
            hold = 60
            if deadline is not None:
                hold = int(max(0, min(60, deadline - self._clock())))
            run = self.get_run(run_id, wait_secs=hold)
            if run.get("status") in TERMINAL_STATUSES:
                return run
            if deadline is not None and self._clock() >= deadline:
                raise WaitTimeoutError(run)
            self._sleep(self.poll_interval)

    def iter_items(self, dataset_id: str, *, page_size: int = 1000, clean: bool = True) -> Iterator[Dict[str, Any]]:
        """Yield every row of a dataset, one page (``page_size`` rows) per request."""
        offset = 0
        while True:
            params = {
                "format": "json",
                "clean": "true" if clean else "false",
                "offset": offset,
                "limit": page_size,
            }
            page, headers = self._request(
                "GET", "/datasets/%s/items" % _quote(dataset_id), params=params, with_headers=True
            )
            page = page or []
            for item in page:
                yield item
            # Advance by the rows the API scanned (clean=true can skip empty rows), as
            # apify-client does; an empty scan means the end of the dataset.
            scanned = max(_int_header(headers, "X-Apify-Pagination-Count"), len(page))
            scanned = min(scanned, page_size)
            if scanned <= 0:
                return
            offset += scanned

    def get_record(self, store_id: str, key: str) -> Any:
        """A key-value store record (parsed JSON, else text), or ``None`` when it does not exist."""
        return self._request(
            "GET", "/key-value-stores/%s/records/%s" % (_quote(store_id), _quote(key)), allow_404=True
        )

    def get_run_summary(self, run: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
        """The actor's ``RUN_SUMMARY`` receipt for a run (delivered, charged, per-board status)."""
        store_id = run.get("defaultKeyValueStoreId")
        if not store_id:
            return None
        record = self.get_record(store_id, "RUN_SUMMARY")
        return record if isinstance(record, dict) else None

    def run(
        self,
        run_input: Optional[Mapping[str, Any]] = None,
        *,
        max_total_charge_usd: Optional[float] = None,
        timeout_secs: Optional[int] = None,
        memory_mbytes: Optional[int] = None,
        max_wait_secs: Optional[float] = None,
        fetch_items: bool = True,
    ) -> RunResult:
        """Start a run with a ready-made actor input, wait for it and collect its rows."""
        started = self.start_run(
            run_input,
            max_total_charge_usd=max_total_charge_usd,
            timeout_secs=timeout_secs,
            memory_mbytes=memory_mbytes,
        )
        finished = self.wait_for_run(started["id"], max_wait_secs=max_wait_secs)
        return self.collect(finished, fetch_items=fetch_items)

    def collect(self, run: Mapping[str, Any], *, fetch_items: bool = True) -> RunResult:
        """Read the rows and ``RUN_SUMMARY`` of a finished run."""
        run = dict(run)
        items: List[Dict[str, Any]] = []
        if fetch_items and run.get("defaultDatasetId"):
            items = list(self.iter_items(run["defaultDatasetId"]))
        return RunResult(run=run, items=items, summary=self.get_run_summary(run))

    def search(
        self,
        search_terms: Optional[Iterable[str]] = None,
        *,
        max_total_charge_usd: Optional[float] = None,
        timeout_secs: Optional[int] = None,
        memory_mbytes: Optional[int] = None,
        max_wait_secs: Optional[float] = None,
        **input_fields: Any,
    ) -> RunResult:
        """Search remote jobs: ``build_run_input(search_terms, **input_fields)``, then :meth:`run`.

        >>> client.search(["python", "data engineer"], max_items=200, only_new=True)
        """
        run_input = build_run_input(search_terms, **input_fields)
        return self.run(
            run_input,
            max_total_charge_usd=max_total_charge_usd,
            timeout_secs=timeout_secs,
            memory_mbytes=memory_mbytes,
            max_wait_secs=max_wait_secs,
        )


def _parse_body(raw: bytes) -> Any:
    """JSON when the body is JSON (every endpoint this client calls), else the text."""
    if not raw.strip():
        return None
    text = raw.decode("utf-8", "replace")
    try:
        return json.loads(text)
    except ValueError:
        return text


def _quote(segment: str) -> str:
    return urllib.parse.quote(str(segment), safe="~")


def _int_header(headers: Any, name: str) -> int:
    try:
        return int((headers or {}).get(name) or 0)
    except (TypeError, ValueError):
        return 0


def _backoff(attempt: int, retry_after: Optional[str]) -> float:
    if retry_after:
        try:
            return max(0.0, min(60.0, float(retry_after)))
        except ValueError:
            pass
    return float(min(2 ** attempt, 30))


def _read_error_body(exc: urllib.error.HTTPError) -> bytes:
    try:
        return exc.read() or b""
    except Exception:  # noqa: BLE001 - a broken error body must not hide the status code
        return b""
    finally:
        exc.close()


def _parse_error(body: bytes, fallback: Any) -> "tuple[str, str]":
    """Apify errors look like ``{"error": {"type": "...", "message": "..."}}``."""
    try:
        error = json.loads(body.decode("utf-8")).get("error") or {}
        return str(error.get("type") or ""), str(error.get("message") or fallback or "")
    except (ValueError, AttributeError, UnicodeDecodeError):
        text = body.decode("utf-8", "replace").strip()[:300]
        return "", text or str(fallback or "")
