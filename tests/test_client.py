import os
import unittest
from unittest import mock

from fake_apify import (
    FakeApify,
    apify_error,
    closed_port,
    json_response,
    no_proxy_opener,
    run_object,
    truncated_response,
)

from remote_jobs_api import (
    ApifyApiError,
    ApifyConnectionError,
    MissingTokenError,
    RemoteJobsClient,
    WaitTimeoutError,
)

TOKEN = "fake-token-for-tests-123"
ACTOR_PATH = "/acts/flash_scraper~remote-job-aggregator/runs"

ROWS = [
    {"title": "Senior Python Engineer", "company": "Acme", "url": "https://example.com/1", "source_board": "remoteok"},
    {"title": "Data Engineer", "company": "Globex", "url": "https://example.com/2", "source_board": "himalayas"},
    {"title": "Backend Developer", "company": "Initech", "url": "https://example.com/3", "source_board": "jobicy"},
]


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class ClientTestCase(unittest.TestCase):
    def setUp(self):
        self.fake = FakeApify().__enter__()
        self.addCleanup(self.fake.__exit__)
        self.clock = FakeClock()
        self.sleeps = []

    def client(self, **kwargs):
        def sleep(seconds):
            self.sleeps.append(seconds)
            self.clock.sleep(seconds)

        kwargs.setdefault("token", TOKEN)
        return RemoteJobsClient(
            api_base=self.fake.base, opener=no_proxy_opener(), sleep=sleep, clock=self.clock, **kwargs
        )


class TokenTest(unittest.TestCase):
    def test_missing_token_raises_a_helpful_error(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(MissingTokenError) as caught:
                RemoteJobsClient()
        self.assertIn("APIFY_TOKEN", str(caught.exception))

    def test_token_is_read_from_the_environment_and_never_shown(self):
        with mock.patch.dict(os.environ, {"APIFY_TOKEN": TOKEN}):
            client = RemoteJobsClient()
        self.assertNotIn(TOKEN, repr(client))


class StartRunTest(ClientTestCase):
    def test_posts_the_input_with_a_bearer_header_and_run_options(self):
        self.fake.add("POST", ACTOR_PATH, json_response(201, {"data": run_object(status="READY")}))
        run = self.client().start_run(
            {"searchTerms": ["python"], "maxItems": 5},
            max_total_charge_usd=1.5,
            timeout_secs=300,
            memory_mbytes=512,
        )
        self.assertEqual(run["id"], "RUN1")
        (call,) = self.fake.calls("POST", ACTOR_PATH)
        self.assertEqual(call.json(), {"searchTerms": ["python"], "maxItems": 5})
        self.assertEqual(call.headers["authorization"], "Bearer " + TOKEN)
        self.assertTrue(call.headers["content-type"].startswith("application/json"))
        self.assertEqual(call.query, {"maxTotalChargeUsd": "1.5", "timeout": "300", "memory": "512"})
        self.assertNotIn(TOKEN, call.raw_url)

    def test_slash_form_of_the_actor_name_works(self):
        self.fake.add("POST", "/acts/someone~private-copy/runs", json_response(201, {"data": run_object()}))
        self.client(actor_id="someone/private-copy").start_run({})
        self.assertEqual(len(self.fake.calls("POST", "/acts/someone~private-copy/runs")), 1)

    def test_server_error_on_start_is_not_retried(self):
        # A second POST could start (and bill) a second run.
        self.fake.add("POST", ACTOR_PATH, apify_error(500, "internal-server-error", "boom"))
        with self.assertRaises(ApifyApiError) as caught:
            self.client().start_run({})
        self.assertEqual(caught.exception.status, 500)
        self.assertEqual(len(self.fake.calls("POST", ACTOR_PATH)), 1)

    def test_rate_limited_start_is_retried(self):
        # HTTP 429 means the run was not started, so repeating the POST is safe.
        self.fake.add(
            "POST",
            ACTOR_PATH,
            apify_error(429, "rate-limit-exceeded", "slow down"),
            json_response(201, {"data": run_object()}),
        )
        self.assertEqual(self.client().start_run({})["id"], "RUN1")
        self.assertEqual(len(self.fake.calls("POST", ACTOR_PATH)), 2)

    def test_api_error_carries_apify_message_but_not_the_token(self):
        self.fake.add("POST", ACTOR_PATH, apify_error(401, "token-not-valid", "Authentication token is not valid."))
        with self.assertRaises(ApifyApiError) as caught:
            self.client().start_run({})
        text = str(caught.exception)
        self.assertIn("401", text)
        self.assertIn("token-not-valid", text)
        self.assertIn("Authentication token is not valid.", text)
        self.assertNotIn(TOKEN, text)

    def test_start_reply_cut_off_mid_body_is_not_retried(self):
        # The POST reached Apify, so the run may exist: never POST a second (billed) run.
        self.fake.add("POST", ACTOR_PATH, truncated_response({"data": run_object()}))
        with self.assertRaises(ApifyConnectionError) as caught:
            self.client().start_run({})
        self.assertIn("may still have started", str(caught.exception))
        self.assertEqual(len(self.fake.calls("POST", ACTOR_PATH)), 1)

    def test_unreachable_api_raises_a_connection_error(self):
        client = RemoteJobsClient(token=TOKEN, api_base="http://127.0.0.1:%d/v2" % closed_port(), opener=no_proxy_opener(),
                                  sleep=lambda s: None, request_timeout=2)
        with self.assertRaises(ApifyConnectionError) as caught:
            client.start_run({})
        self.assertIn("may still have started", str(caught.exception))
        self.assertNotIn(TOKEN, str(caught.exception))


class WaitForRunTest(ClientTestCase):
    def test_polls_with_wait_for_finish_until_terminal(self):
        self.fake.add(
            "GET",
            "/actor-runs/RUN1",
            json_response(200, {"data": run_object(status="RUNNING")}),
            json_response(200, {"data": run_object(status="RUNNING")}),
            json_response(200, {"data": run_object(status="SUCCEEDED")}),
        )
        run = self.client().wait_for_run("RUN1")
        self.assertEqual(run["status"], "SUCCEEDED")
        calls = self.fake.calls("GET", "/actor-runs/RUN1")
        self.assertEqual(len(calls), 3)
        self.assertTrue(all(c.query.get("waitForFinish") == "60" for c in calls))

    def test_failed_and_aborted_runs_are_terminal_too(self):
        for status in ("FAILED", "ABORTED", "TIMED-OUT"):
            self.fake.add("GET", "/actor-runs/RUN1", json_response(200, {"data": run_object(status=status)}))
            self.assertEqual(self.client().wait_for_run("RUN1")["status"], status)

    def test_max_wait_raises_while_the_run_keeps_going(self):
        self.fake.add("GET", "/actor-runs/RUN1", json_response(200, {"data": run_object(status="RUNNING")}))
        with self.assertRaises(WaitTimeoutError) as caught:
            self.client(poll_interval=10).wait_for_run("RUN1", max_wait_secs=25)
        self.assertEqual(caught.exception.run["id"], "RUN1")
        self.assertIn("console.apify.com/view/runs/RUN1", str(caught.exception))

    def test_transient_server_errors_on_get_are_retried(self):
        self.fake.add(
            "GET",
            "/actor-runs/RUN1",
            apify_error(503, "server-unavailable", "try again"),
            json_response(200, {"data": run_object(status="SUCCEEDED")}),
        )
        self.assertEqual(self.client().wait_for_run("RUN1")["status"], "SUCCEEDED")
        self.assertEqual(len(self.fake.calls("GET", "/actor-runs/RUN1")), 2)
        self.assertEqual(self.sleeps[0], 1.0)  # first backoff step

    def test_a_get_reply_cut_off_mid_body_is_retried(self):
        self.fake.add(
            "GET",
            "/actor-runs/RUN1",
            truncated_response({"data": run_object(status="SUCCEEDED")}),
            json_response(200, {"data": run_object(status="SUCCEEDED")}),
        )
        self.assertEqual(self.client().wait_for_run("RUN1")["status"], "SUCCEEDED")
        self.assertEqual(len(self.fake.calls("GET", "/actor-runs/RUN1")), 2)


class ItemsAndSummaryTest(ClientTestCase):
    def test_iter_items_pages_through_the_dataset(self):
        self.fake.add_items("DS1", ROWS)
        items = list(self.client().iter_items("DS1", page_size=2))
        self.assertEqual(items, ROWS)
        offsets = [c.query["offset"] for c in self.fake.calls("GET", "/datasets/DS1/items")]
        self.assertEqual(offsets, ["0", "2", "3"])
        first = self.fake.calls("GET", "/datasets/DS1/items")[0]
        self.assertEqual(first.query["clean"], "true")
        self.assertEqual(first.query["format"], "json")

    def test_empty_dataset_yields_nothing(self):
        self.fake.add_items("DS1", [])
        self.assertEqual(list(self.client().iter_items("DS1")), [])

    def test_missing_record_is_none(self):
        # FakeApify answers 404 for any route that was not scripted.
        self.assertIsNone(self.client().get_record("KV1", "RUN_SUMMARY"))

    def test_run_summary_is_read_from_the_default_store(self):
        self.fake.add("GET", "/key-value-stores/KV1/records/RUN_SUMMARY",
                      json_response(200, {"delivered": 3, "charged": 3}))
        summary = self.client().get_run_summary(run_object())
        self.assertEqual(summary, {"delivered": 3, "charged": 3})


class EndToEndTest(ClientTestCase):
    def test_search_starts_waits_and_collects(self):
        self.fake.add("POST", ACTOR_PATH, json_response(201, {"data": run_object(status="READY")}))
        self.fake.add(
            "GET",
            "/actor-runs/RUN1",
            json_response(200, {"data": run_object(status="RUNNING")}),
            json_response(200, {"data": run_object(chargedEventCounts={"apify-actor-start": 1,
                                                                       "apify-default-dataset-item": 3})}),
        )
        self.fake.add_items("DS1", ROWS)
        self.fake.add("GET", "/key-value-stores/KV1/records/RUN_SUMMARY",
                      json_response(200, {"delivered": 3, "charged": 3, "boards_status": {}}))

        result = self.client().search(["python"], max_items=3, boards=["remoteok"], only_new=True,
                                      max_total_charge_usd=0.5)

        self.assertTrue(result.succeeded)
        self.assertEqual(result.items, ROWS)
        self.assertEqual(result.summary["charged"], 3)
        self.assertEqual(result.charged_events["apify-default-dataset-item"], 3)
        self.assertEqual(result.console_url, "https://console.apify.com/view/runs/RUN1")
        (post,) = self.fake.calls("POST", ACTOR_PATH)
        self.assertEqual(post.json(), {"searchTerms": ["python"], "boards": ["remoteok"], "maxItems": 3,
                                       "onlyNewJobs": True})
        self.assertEqual(post.query, {"maxTotalChargeUsd": "0.5"})

    def test_a_failed_run_is_reported_not_hidden(self):
        self.fake.add("POST", ACTOR_PATH, json_response(201, {"data": run_object(status="READY")}))
        self.fake.add("GET", "/actor-runs/RUN1",
                      json_response(200, {"data": run_object(status="FAILED", statusMessage="crashed")}))
        self.fake.add_items("DS1", [])
        result = self.client().run({})
        self.assertFalse(result.succeeded)
        self.assertEqual(result.status, "FAILED")
        self.assertEqual(result.status_message, "crashed")
        self.assertIsNone(result.summary)


if __name__ == "__main__":
    unittest.main()
