import csv
import json
import re
import statistics
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


class PulseCaveatsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        page = (DOCS / "strategies_merged.html").read_text(encoding="utf-8")
        cls.page = page
        cls.notice = re.search(
            r'<div id="pulse-caveats"[^>]*>(.*?)</div>', page, re.S
        ).group(1)

    def test_export_cost_basis(self):
        with (DOCS / "all_trades.csv").open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        costs = [float(row["cost_bps_rt"]) for row in rows if row["cost_bps_rt"]]
        self.assertIn(f"{len(costs):,} of {len(rows):,} trades", self.notice)
        # the median moved 6 -> 8 when the ledger grew to 107,079 rows; the page must quote the data
        self.assertEqual(statistics.median(costs), 8)
        self.assertIn("not each pulse", self.notice)
        self.assertIn("not a result at a uniform 6 bp", self.notice)

    def test_simulation_assumptions_are_not_pulse_costs(self):
        for assumption in (
            "crypto 30", "equity 20", "ETF 10", "forex 5",
            "commodity 30", "bond 10", "futures 25",
        ):
            self.assertIn(assumption, self.notice)
        self.assertIn("did not establish execution costs or reprice these pulse statistics", self.notice)
        self.assertIn("memecoin, options or penny", self.notice)
        self.assertIn("not validated picks", self.notice)

    def test_paper_book_is_pinned_and_split(self):
        book = json.loads((DOCS / "data/live_picks_effective.json").read_text(encoding="utf-8"))
        self.assertFalse(book["post_exit"]["blended_headline_allowed"])
        self.assertIn(book["source_as_of"][:10], self.notice)
        self.assertIn(f'{book["post_exit"]["n_survivors"]} surviving legs', self.notice)
        self.assertIn(f'{book["book"]["n_exit"]} exits', self.notice)
        for key in ("mean_pnl_pct", "realised_on_exits_mean_pct"):
            self.assertIn(f'{abs(book["post_exit"][key]):.3f}%', self.notice)

    def test_candidate_legend_does_not_claim_full_gate_pass(self):
        self.assertNotIn("Passed the gate ladder on backtest evidence", self.page)
        self.assertEqual(self.page.count("not evidence that the full gate ladder passed"), 5)


if __name__ == "__main__":
    unittest.main()
