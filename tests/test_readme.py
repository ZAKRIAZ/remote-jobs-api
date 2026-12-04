"""Keep the README honest: its commands, quick start and inputs table must match the code."""

import contextlib
import io
import json
import pathlib
import re
import shlex
import unittest

from remote_jobs_api import build_run_input
from remote_jobs_api.cli import EXIT_OK, main

ROOT = pathlib.Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")


def readme_cli_commands():
    """Every ``python3 -m remote_jobs_api ...`` command in the README's code blocks."""
    commands = []
    for block in re.findall(r"```(?:bash|text)\n(.*?)```", README, re.S):
        for line in block.replace("\\\n", " ").splitlines():
            line = line.strip().lstrip("$ ")
            if line.startswith("python3 -m remote_jobs_api"):
                commands.append(shlex.split(line)[3:])
    return commands


class ReadmeTest(unittest.TestCase):
    def test_every_cli_command_in_the_readme_parses(self):
        commands = readme_cli_commands()
        self.assertGreaterEqual(len(commands), 5)
        for argv in commands:
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                code = main(argv + ["--dry-run"])
            self.assertEqual(code, EXIT_OK, argv)
            self.assertIsInstance(json.loads(out.getvalue()), dict)

    def test_quick_start_is_the_example_file_and_ten_lines(self):
        example = (ROOT / "examples" / "quickstart_apify_client.py").read_text(encoding="utf-8")
        blocks = re.findall(r"```python\n(.*?)```", README, re.S)
        self.assertEqual(blocks[0], example)
        self.assertEqual(len(example.splitlines()), 10)

    def test_inputs_table_lists_every_field_the_client_can_send(self):
        every_field = build_run_input(
            ["python"], max_items=1, boards=["remoteok"], only_new=True, match_descriptions=True,
            include_description=True, posted_within_days=1, salary_min_annual=1, countries=["US"],
            seniority=["senior"], job_types=["contract"], exclude_keywords=["x"], exclude_companies=["y"],
            visa_sponsorship="offered", relocation_assistance="offered", strict_filters=True,
            webhook_url="https://example.com/hook",
        )
        self.assertEqual(len(every_field), 17)
        for field in every_field:
            self.assertIn("| `%s` |" % field, README, field)

    def test_readme_links_to_the_actor(self):
        self.assertIn("https://apify.com/flash_scraper/remote-job-aggregator", README)


if __name__ == "__main__":
    unittest.main()
