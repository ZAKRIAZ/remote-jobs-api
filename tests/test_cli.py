import contextlib
import csv
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from fake_apify import FakeApify, apify_error, json_response, no_proxy_opener, run_object

from remote_jobs_api import COLUMNS, RemoteJobsClient
from remote_jobs_api.cli import EXIT_API, EXIT_OK, EXIT_RUN_NOT_SUCCEEDED, EXIT_USAGE, main

TOKEN = "fake-token-for-cli-tests"
ACTOR_PATH = "/acts/flash_scraper~remote-job-aggregator/runs"
ROWS = [
    {"title": "Senior Python Engineer", "company": "Acme", "location": "Worldwide", "posted_at": "2026-12-01",
     "url": "https://example.com/1", "source_board": "remoteok", "tags": ["python"], "salary_text": ""},
    {"title": "Data Engineer", "company": "Globex", "location": "USA Only", "posted_at": "2026-11-30",
     "url": "https://example.com/2", "source_board": "himalayas", "tags": [], "salary_text": "$120,000 / year"},
]


def run_cli(argv, factory=None):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(argv, client_factory=factory)
    return code, out.getvalue(), err.getvalue()


class DryRunTest(unittest.TestCase):
    def test_dry_run_prints_the_actor_input_and_needs_no_token(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            code, out, _ = run_cli([
                "python", "--terms", "data engineer,golang", "--max-items", "50",
                "--boards", "remoteok,weworkremotely", "--boards", "himalayas", "--only-new",
                "--countries", "US,Canada", "--visa", "offered", "--input-json", '{"strictFilters": true}',
                "--dry-run",
            ])
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(json.loads(out), {
            "searchTerms": ["python", "data engineer", "golang"],
            "boards": ["remoteok", "weworkremotely", "himalayas"],
            "maxItems": 50,
            "onlyNewJobs": True,
            "countries": ["US", "Canada"],
            "visaSponsorship": "offered",
            "strictFilters": True,
        })

    def test_no_flags_means_an_empty_input(self):
        code, out, _ = run_cli(["--dry-run"])
        self.assertEqual((code, json.loads(out)), (EXIT_OK, {}))

    def test_bad_values_exit_2(self):
        for argv in (["--max-items", "0"], ["--boards", "linkedin"], ["--input-json", "[1]"], ["--input-json", "{"]):
            code, _, err = run_cli(argv + ["--dry-run"])
            self.assertEqual(code, EXIT_USAGE, argv)
            self.assertIn("error", err)

    def test_missing_token_exits_2_with_instructions(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            code, _, err = run_cli(["python"])
        self.assertEqual(code, EXIT_USAGE)
        self.assertIn("APIFY_TOKEN", err)


class LiveLikeRunTest(unittest.TestCase):
    def setUp(self):
        self.fake = FakeApify().__enter__()
        self.addCleanup(self.fake.__exit__)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def factory(self, actor_id):
        return RemoteJobsClient(token=TOKEN, actor_id=actor_id, api_base=self.fake.base,
                                opener=no_proxy_opener(), sleep=lambda s: None)

    def path(self, name):
        return os.path.join(self.tmp.name, name)

    def script_run(self, rows, status="SUCCEEDED", message="Done - 2 remote job(s) delivered."):
        self.fake.add("POST", ACTOR_PATH, json_response(201, {"data": run_object(status="READY")}))
        self.fake.add("GET", "/actor-runs/RUN1",
                      json_response(200, {"data": run_object(status=status, statusMessage=message)}))
        self.fake.add_items("DS1", rows)
        self.fake.add("GET", "/key-value-stores/KV1/records/RUN_SUMMARY",
                      json_response(200, {"delivered": len(rows), "charged": len(rows)}))

    def test_writes_csv_json_summary_and_markdown(self):
        self.script_run(ROWS)
        md = self.path("summary.md")
        with open(md, "w", encoding="utf-8") as handle:
            handle.write("# existing step summary\n")
        code, out, err = run_cli([
            "python", "--max-items", "5", "--boards", "remoteok,weworkremotely", "--max-charge-usd", "1",
            "--csv", self.path("jobs.csv"), "--json", self.path("jobs.json"),
            "--summary", self.path("run.json"), "--markdown", md,
        ], self.factory)

        self.assertEqual(code, EXIT_OK, err)
        (post,) = self.fake.calls("POST", ACTOR_PATH)
        self.assertEqual(post.json(), {"searchTerms": ["python"], "boards": ["remoteok", "weworkremotely"],
                                       "maxItems": 5})
        self.assertEqual(post.query, {"maxTotalChargeUsd": "1.0"})
        with open(self.path("jobs.csv"), encoding="utf-8", newline="") as handle:
            table = list(csv.reader(handle))
        self.assertEqual(table[0], list(COLUMNS))
        self.assertEqual([r[0] for r in table[1:]], ["Senior Python Engineer", "Data Engineer"])
        with open(self.path("jobs.json"), encoding="utf-8") as handle:
            self.assertEqual(json.load(handle), ROWS)
        with open(self.path("run.json"), encoding="utf-8") as handle:
            self.assertEqual(json.load(handle), {"delivered": 2, "charged": 2})
        with open(md, encoding="utf-8") as handle:
            report = handle.read()
        self.assertTrue(report.startswith("# existing step summary\n"))  # appended, not overwritten
        self.assertIn("### 2 remote job(s) - run SUCCEEDED", report)
        self.assertIn("[Data Engineer](https://example.com/2)", report)
        self.assertIn("Senior Python Engineer | Acme | Worldwide", out)
        self.assertIn("https://console.apify.com/view/runs/RUN1", err)
        self.assertIn("Actor status: Done - 2 remote job(s) delivered.", err)

    def test_zero_new_jobs_is_a_success_with_a_header_only_csv(self):
        self.script_run([], message="Nothing new since your last run. No results were billed.")
        code, _, err = run_cli(["python", "--only-new", "--csv", self.path("new.csv"),
                                "--markdown", self.path("s.md")], self.factory)
        self.assertEqual(code, EXIT_OK)
        with open(self.path("new.csv"), encoding="utf-8", newline="") as handle:
            self.assertEqual(list(csv.reader(handle)), [list(COLUMNS)])
        with open(self.path("s.md"), encoding="utf-8") as handle:
            self.assertIn("### 0 new remote job(s) - run SUCCEEDED", handle.read())
        self.assertIn("Nothing new since your last run", err)

    def test_json_to_stdout_keeps_stdout_clean(self):
        self.script_run(ROWS)
        code, out, _ = run_cli(["--json", "-"], self.factory)
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(json.loads(out), ROWS)

    def test_failed_run_exits_1(self):
        self.script_run([], status="FAILED", message="The actor crashed.")
        code, _, err = run_cli(["python"], self.factory)
        self.assertEqual(code, EXIT_RUN_NOT_SUCCEEDED)
        self.assertIn("Run FAILED", err)

    def test_api_refusal_exits_3(self):
        self.fake.add("POST", ACTOR_PATH, apify_error(402, "not-enough-usage-to-run-paid-actor", "Top up."))
        code, _, err = run_cli(["python"], self.factory)
        self.assertEqual(code, EXIT_API)
        self.assertIn("not-enough-usage-to-run-paid-actor", err)
        self.assertNotIn(TOKEN, err)

    def test_custom_actor_id_for_a_private_copy(self):
        self.fake.add("POST", "/acts/me~my-copy/runs", json_response(201, {"data": run_object()}))
        self.fake.add("GET", "/actor-runs/RUN1", json_response(200, {"data": run_object()}))
        self.fake.add_items("DS1", ROWS)
        code, _, _ = run_cli(["--actor", "me/my-copy", "-q"], self.factory)
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(len(self.fake.calls("POST", "/acts/me~my-copy/runs")), 1)


if __name__ == "__main__":
    unittest.main()
