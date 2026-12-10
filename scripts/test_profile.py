#!/usr/bin/env python3
"""Small deterministic checks for telemetry aggregation and SVG validation."""
import unittest

import generate_profile as profile


class ProfileTelemetryTests(unittest.TestCase):
    def setUp(self):
        self.original_sectors = None

    def test_activity_summary_counts_only_configured_repositories(self):
        sample = {
            "repositories": {
                "olymp": {"commits_30d": 2, "activity_at": "2026-12-08T10:00:00Z", "data_state": "live"},
                "prepare_to_intrview": {"commits_30d": 3, "activity_at": "2026-12-07T10:00:00Z", "data_state": "live"},
            },
            "sectors": {},
        }
        profile.update_sector_data(sample, sample["repositories"], profile.now_utc())
        self.assertEqual(sample["sectors"]["S1"]["commits_30d"], 5)
        self.assertEqual(sample["sectors"]["S1"]["last_activity"], "2026-12-08T10:00:00Z")

    def test_unknown_repo_does_not_become_zero_activity(self):
        sample = {"repositories": {"olymp": {"commits_30d": None, "data_state": "unknown"}}, "sectors": {}}
        profile.update_sector_data(sample, sample["repositories"], profile.now_utc())
        self.assertIsNone(sample["sectors"]["S1"]["commits_30d"])
        self.assertEqual(sample["sectors"]["S1"]["data_state"], "unknown")

    def test_cached_activity_is_marked_cached(self):
        sample = {
            "repositories": {
                "olymp": {"commits_30d": 2, "data_state": "cached"},
                "prepare_to_intrview": {"commits_30d": 1, "data_state": "live"},
            },
            "sectors": {},
        }
        profile.update_sector_data(sample, sample["repositories"], profile.now_utc())
        self.assertEqual(sample["sectors"]["S1"]["commits_30d"], 3)
        self.assertEqual(sample["sectors"]["S1"]["data_state"], "cached")

    def test_svg_assets_parse_and_have_no_embedded_script(self):
        profile.validate_svgs()


if __name__ == "__main__":
    unittest.main()
