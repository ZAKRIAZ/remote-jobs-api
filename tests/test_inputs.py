import unittest

from remote_jobs_api import build_run_input


class BuildRunInputTest(unittest.TestCase):
    def test_nothing_set_sends_an_empty_input(self):
        # An empty input lets the actor apply every default (all live boards, maxItems 100).
        self.assertEqual(build_run_input(), {})

    def test_maps_python_names_to_actor_fields(self):
        run_input = build_run_input(
            ["python", "data engineer"],
            max_items=200,
            boards=["remoteok", "weworkremotely"],
            only_new=True,
            match_descriptions=True,
            include_description=False,
            posted_within_days=7,
            salary_min_annual=80000,
            countries=["US", "Canada"],
            seniority=["senior", "lead"],
            job_types=["full-time"],
            exclude_keywords=["intern"],
            exclude_companies=["Acme Recruiting"],
            visa_sponsorship="offered",
            relocation_assistance="any",
            strict_filters=True,
            webhook_url="https://hooks.slack.com/services/T0/B0/X",
        )
        self.assertEqual(
            run_input,
            {
                "searchTerms": ["python", "data engineer"],
                "matchDescriptions": True,
                "boards": ["remoteok", "weworkremotely"],
                "maxItems": 200,
                "includeDescription": False,
                "onlyNewJobs": True,
                "postedWithinDays": 7,
                "salaryMinAnnual": 80000,
                "countries": ["US", "Canada"],
                "seniority": ["senior", "lead"],
                "jobTypes": ["full-time"],
                "excludeKeywords": ["intern"],
                "excludeCompanies": ["Acme Recruiting"],
                "visaSponsorship": "offered",
                "relocationAssistance": "any",
                "strictFilters": True,
                "webhookUrl": "https://hooks.slack.com/services/T0/B0/X",
            },
        )

    def test_a_bare_string_is_one_term(self):
        self.assertEqual(build_run_input("python developer"), {"searchTerms": ["python developer"]})

    def test_blank_terms_are_dropped(self):
        self.assertEqual(build_run_input([" python ", "", "  "]), {"searchTerms": ["python"]})

    def test_more_than_ten_terms_is_refused(self):
        with self.assertRaisesRegex(ValueError, "at most 10"):
            build_run_input(["t%d" % i for i in range(11)])

    def test_max_items_range(self):
        self.assertEqual(build_run_input(max_items=4000), {"maxItems": 4000})
        for bad in (0, 4001, -5):
            with self.assertRaisesRegex(ValueError, "1-4000"):
                build_run_input(max_items=bad)
        for bad in (True, "5", 5.0):
            with self.assertRaisesRegex(ValueError, "integer"):
                build_run_input(max_items=bad)

    def test_unknown_board_lists_the_valid_ones(self):
        with self.assertRaises(ValueError) as caught:
            build_run_input(boards=["remoteok", "linkedin"])
        self.assertIn("linkedin", str(caught.exception))
        self.assertIn("weworkremotely", str(caught.exception))

    def test_empty_board_list_is_refused(self):
        with self.assertRaisesRegex(ValueError, "at least one board"):
            build_run_input(boards=[])

    def test_opt_in_and_closed_boards_are_accepted_like_the_actor_does(self):
        self.assertEqual(build_run_input(boards=["arbeitnow", "muse"]), {"boards": ["arbeitnow", "muse"]})

    def test_enum_fields_are_checked(self):
        with self.assertRaises(ValueError):
            build_run_input(seniority=["ninja"])
        with self.assertRaises(ValueError):
            build_run_input(job_types=["gig"])
        with self.assertRaises(ValueError):
            build_run_input(visa_sponsorship="yes")
        with self.assertRaises(ValueError):
            build_run_input(relocation_assistance="not_refused")

    def test_numeric_filters_are_checked(self):
        with self.assertRaises(ValueError):
            build_run_input(posted_within_days=366)
        with self.assertRaises(ValueError):
            build_run_input(salary_min_annual=-1)

    def test_webhook_must_be_http(self):
        with self.assertRaisesRegex(ValueError, "https://"):
            build_run_input(webhook_url="hooks.slack.com/services/x")

    def test_extra_is_merged_last(self):
        self.assertEqual(
            build_run_input(["python"], max_items=10, extra={"maxItems": 20, "someNewField": 1}),
            {"searchTerms": ["python"], "maxItems": 20, "someNewField": 1},
        )


if __name__ == "__main__":
    unittest.main()
