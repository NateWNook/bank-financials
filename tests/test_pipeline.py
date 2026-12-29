"""Tests for the pipeline on small fictional records shaped like FDIC API output.

Run with:  python -m unittest discover tests
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
import build_dataset  # noqa: E402

INSTITUTIONS = [
    {"CERT": 1, "NAME": "Example Community Bank", "CITY": "Springfield", "STALP": "MN", "REPDTE": "09/30/2026"},
    {"CERT": 2, "NAME": "Sample State Bank", "CITY": "Riverton", "STALP": "FL", "REPDTE": "09/30/2026"},
    {"CERT": 3, "NAME": "No Filing Bank", "CITY": "Lakeside", "STALP": "TX", "REPDTE": "09/30/2026"},
]
FINANCIALS = [
    {"CERT": 1, "ASSET": 500000, "NETINC": 4000, "INTINC": 20000, "NONII": 3000, "EQ": 50000, "ROA": 1.0712, "ROE": 10.6},
    {"CERT": 2, "ASSET": 900000, "NETINC": -1500, "INTINC": 35000, "NONII": 4000, "EQ": 80000, "ROA": -0.2249, "ROE": -2.5},
    {"CERT": 99, "ASSET": 100, "NETINC": 1, "INTINC": 1, "NONII": 1, "EQ": 1, "ROA": 1, "ROE": 1},
]


class PipelineTest(unittest.TestCase):
    def setUp(self):
        self.dataset = build_dataset.build(INSTITUTIONS, FINANCIALS, "20260930")
        self.by_name = {b["name"]: b for b in self.dataset["banks"]}

    def test_metadata(self):
        self.assertEqual(self.dataset["as_of"], "2026-09")
        self.assertEqual(self.dataset["count"], 2)

    def test_only_community_banks_with_filings(self):
        self.assertNotIn("No Filing Bank", self.by_name)
        self.assertEqual({b["cert"] for b in self.dataset["banks"]}, {"1", "2"})

    def test_thousands_converted_to_dollars(self):
        bank = self.by_name["Example Community Bank"]
        self.assertEqual(bank["total_assets"], 500_000_000)
        self.assertEqual(bank["net_income_ytd"], 4_000_000)
        self.assertEqual(bank["total_income_ytd"], 23_000_000)
        self.assertEqual(bank["equity"], 50_000_000)

    def test_ratios_rounded(self):
        self.assertEqual(self.by_name["Example Community Bank"]["roaa"], 1.07)
        self.assertEqual(self.by_name["Sample State Bank"]["roaa"], -0.22)
        self.assertEqual(self.by_name["Sample State Bank"]["roe"], -2.5)

    def test_sorted_by_assets(self):
        assets = [b["total_assets"] for b in self.dataset["banks"]]
        self.assertEqual(assets, sorted(assets, reverse=True))

    def test_helpers(self):
        self.assertEqual(build_dataset.normalise_date("09/30/2026"), "20260930")
        self.assertEqual(build_dataset.normalise_date(20260930), "20260930")
        self.assertEqual(build_dataset.unwrap({"data": {"CERT": 1}, "score": 0}), {"CERT": 1})
        self.assertEqual(build_dataset.unwrap({"CERT": 1}), {"CERT": 1})


if __name__ == "__main__":
    unittest.main()
