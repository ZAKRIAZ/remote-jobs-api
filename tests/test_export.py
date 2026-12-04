import csv
import io
import json
import os
import tempfile
import unittest

from remote_jobs_api import COLUMNS, markdown_table, to_csv_string, write_csv, write_json

ROW = {
    "title": "Backend Engineer (Python)",
    "company": "GitLab",
    "location": "Anywhere in the World",
    "remote": True,
    "salary_min": None,
    "url": "https://weworkremotely.com/remote-jobs/example",
    "source_board": "weworkremotely",
    "posted_at": "2026-11-21",
    "tags": ["Back-End Programming", "Python"],
    "also_on_boards": [],
    "timezone_restrictions": [-5, -4],
    "salary_text": "",
}


class CsvTest(unittest.TestCase):
    def read(self, text):
        return list(csv.reader(io.StringIO(text)))

    def test_header_follows_the_actor_column_order(self):
        rows = self.read(to_csv_string([ROW]))
        self.assertEqual(rows[0], list(COLUMNS))
        self.assertEqual(len(COLUMNS), 31)

    def test_values_are_flattened(self):
        header, values = self.read(to_csv_string([ROW]))
        cell = dict(zip(header, values))
        self.assertEqual(cell["tags"], "Back-End Programming; Python")
        self.assertEqual(cell["remote"], "true")
        self.assertEqual(cell["salary_min"], "")
        self.assertEqual(cell["also_on_boards"], "")
        self.assertEqual(cell["timezone_restrictions"], "-5; -4")
        self.assertEqual(cell["company"], "GitLab")

    def test_no_rows_still_writes_the_header(self):
        rows = self.read(to_csv_string([]))
        self.assertEqual(rows, [list(COLUMNS)])

    def test_unknown_columns_are_appended_not_dropped(self):
        header, values = self.read(to_csv_string([dict(ROW, brand_new_column={"a": 1})]))
        self.assertEqual(header[-1], "brand_new_column")
        self.assertEqual(values[-1], '{"a": 1}')

    def test_explicit_columns(self):
        rows = self.read(to_csv_string([ROW], columns=["title", "url"]))
        self.assertEqual(rows, [["title", "url"], ["Backend Engineer (Python)", ROW["url"]]])

    def test_write_csv_and_json_to_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = os.path.join(tmp, "jobs.csv")
            json_path = os.path.join(tmp, "jobs.json")
            self.assertEqual(write_csv([ROW, ROW], csv_path), 2)
            self.assertEqual(write_json([ROW], json_path), 1)
            with open(csv_path, encoding="utf-8", newline="") as handle:
                self.assertEqual(len(list(csv.reader(handle))), 3)
            with open(json_path, encoding="utf-8") as handle:
                self.assertEqual(json.load(handle), [ROW])


class MarkdownTest(unittest.TestCase):
    def test_table_links_titles_and_escapes_pipes(self):
        row = dict(ROW, title="Engineer | Python [Remote]", company="A|B")
        table = markdown_table([row])
        lines = table.strip().splitlines()
        self.assertEqual(lines[0], "| Posted | Job | Company | Location | Salary | Board |")
        self.assertIn("[Engineer \\| Python \\[Remote\\]](https://weworkremotely.com/remote-jobs/example)", lines[2])
        self.assertIn("A\\|B", lines[2])

    def test_non_http_urls_are_not_linked(self):
        table = markdown_table([dict(ROW, url="javascript:alert(1)")])
        self.assertNotIn("javascript:", table)

    def test_limit_adds_a_note(self):
        table = markdown_table([ROW] * 3, limit=2)
        self.assertEqual(table.count("weworkremotely |"), 2)
        self.assertIn("first 2 of 3 rows", table)


if __name__ == "__main__":
    unittest.main()
