#!/usr/bin/env python3
"""Acceptance tests for the data-refresh pipeline (tools/refresh_*.py).

These cover the three ways the pipeline can lie to itself: a stale artifact that
reports OK, a frozen vote date that silently moves, and a page whose data regions
drift out of sync with the artifact. Run with pytest or directly.
"""
from __future__ import annotations

import importlib.util
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def iso(hours_ago: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(hours=hours_ago)).strftime("%Y-%m-%dT%H:%MZ")


class TempRepo:
    """A throwaway tree that the checker can be pointed at."""

    def __enter__(self):
        self._td = tempfile.TemporaryDirectory()
        self.path = Path(self._td.name)
        (self.path / "docs" / "data").mkdir(parents=True)
        return self

    def __exit__(self, *exc):
        self._td.cleanup()

    def write(self, rel, payload):
        p = self.path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(payload), encoding="utf-8")
        return p


def config_for(sources, heartbeat_hours=18):
    return {"cadence_hours": 6, "heartbeat_path": "docs/data/freshness_heartbeat.json",
            "heartbeat_max_age_hours": heartbeat_hours, "sources": sources}


class CheckerTests(unittest.TestCase):
    def setUp(self):
        self.mod = load("check_source_freshness", "check_source_freshness.py")

    def _run(self, tmp, config, name="speculative"):
        self.mod.ROOT = tmp.path
        self.mod.CONFIG = tmp.path / "config.json"
        (tmp.path / "config.json").write_text(json.dumps(config), encoding="utf-8")
        return self.mod.check_source(name, config["sources"][name], config,
                                     datetime.now(timezone.utc))

    def test_stale_source_fails(self):
        with TempRepo() as tmp:
            tmp.write("docs/data/speculative_snapshot.json",
                      {"live_as_of": iso(48), "generated_at": iso(48)})
            spec = {"path": "docs/data/speculative_snapshot.json", "role": "market_survey",
                    "timestamp_keys": ["live_as_of"], "max_age_hours": 18}
            res = self._run(tmp, config_for({"speculative": spec}))
            self.assertEqual(res["status"], "FAIL")
            self.assertIn("STALE", res["detail"])

    def test_fresh_source_ok(self):
        with TempRepo() as tmp:
            tmp.write("docs/data/speculative_snapshot.json",
                      {"live_as_of": iso(1), "generated_at": iso(1)})
            spec = {"path": "docs/data/speculative_snapshot.json", "role": "market_survey",
                    "timestamp_keys": ["live_as_of"], "max_age_hours": 18,
                    "render_key": "generated_at", "render_max_age_hours": 168}
            res = self._run(tmp, config_for({"speculative": spec}))
            self.assertEqual(res["status"], "OK")
            self.assertEqual(res["warnings"], [])

    def test_render_lag_is_a_warning_not_a_failure(self):
        with TempRepo() as tmp:
            tmp.write("docs/data/speculative_snapshot.json",
                      {"live_as_of": iso(1), "generated_at": iso(24 * 30)})
            spec = {"path": "docs/data/speculative_snapshot.json", "role": "market_survey",
                    "timestamp_keys": ["live_as_of"], "max_age_hours": 18,
                    "render_key": "generated_at", "render_max_age_hours": 168}
            res = self._run(tmp, config_for({"speculative": spec}))
            self.assertEqual(res["status"], "OK")
            self.assertTrue(res["warnings"] and "not re-rendered" in res["warnings"][0])

    def test_missing_artifact_fails_closed(self):
        with TempRepo() as tmp:
            spec = {"path": "docs/data/nope.json", "role": "live",
                    "timestamp_keys": ["generated_at"], "max_age_hours": 4}
            res = self._run(tmp, config_for({"speculative": spec}))
            self.assertEqual(res["status"], "FAIL")
            self.assertIn("missing", res["detail"])

    def test_frozen_vote_drift_fails(self):
        with TempRepo() as tmp:
            tmp.write("docs/best_picks.json",
                      {"generated_utc": iso(1), "remark_as_of": iso(1)})
            tmp.write("docs/data/contest_round01_2026-11-23.json",
                      {"generated_utc": "2026-11-24T10:42Z"})
            spec = {"path": "docs/best_picks.json", "role": "historical_votes",
                    "timestamp_keys": ["remark_as_of"], "max_age_hours": 30,
                    "frozen_key": "generated_utc"}
            res = self._run(tmp, config_for({"speculative": spec}), name="speculative")
            self.assertEqual(res["status"], "FAIL")
            self.assertIn("vote timestamp changed", res["detail"])

    def test_missing_heartbeat_fails(self):
        with TempRepo() as tmp:
            self.mod.ROOT = tmp.path
            res = self.mod.check_heartbeat_file(config_for({}), datetime.now(timezone.utc))
            self.assertEqual(res["status"], "FAIL")

    def test_old_heartbeat_fails(self):
        with TempRepo() as tmp:
            tmp.write("docs/data/freshness_heartbeat.json", {"completed_utc": iso(40)})
            self.mod.ROOT = tmp.path
            res = self.mod.check_heartbeat_file(config_for({}), datetime.now(timezone.utc))
            self.assertEqual(res["status"], "FAIL")
            self.assertIn("silent", res["detail"])


FIXTURE = {
    "generated_at": "2026-12-07T19:00Z",
    "live_as_of": "2026-12-07T19:00Z",
    "options": {
        "SPY": {"underlying": 719.2, "expiry": "2026-12-08", "atm_iv_call": 0.167,
                "atm_iv_put": 0.15, "put_skew_iv": 0.46, "call_wing_iv": 0.19,
                "atm_straddle_ask": 6.8, "expected_move_pct": 0.94,
                "calls": 88, "puts": 103, "delta_field": False},
        "AAPL": {"underlying": 348.3, "expiry": "2026-12-09", "atm_iv_call": 0.23,
                 "atm_iv_put": 0.26, "put_skew_iv": 0.48, "call_wing_iv": 0.27,
                 "atm_straddle_ask": 6.2, "expected_move_pct": 1.79,
                 "calls": 34, "puts": 35, "delta_field": False},
    },
    "futures_rough_rank": [
        {"symbol": "ZS=F", "class": "Ags", "r12": 0.12, "r6": 0.12, "vol": 0.17,
         "above_sma": True, "mdd": -0.11, "n": 503, "score": 1.71, "rank": 1},
        {"symbol": "ZN=F", "class": "Rates", "r12": -0.05, "r6": -0.03, "vol": 0.05,
         "above_sma": False, "mdd": -0.08, "n": 503, "score": -2.2, "rank": 12},
    ],
    "meme": {"DOGE": {"bars": 250, "first": "2026-04-02", "last": "2026-12-07",
                      "ann_vol_pct": 50.8, "total_return_pct": -45.6, "max_dd_pct": -61.4,
                      "mom20": {"n": 33, "mean_net_pct": -0.62, "wr": 0.394},
                      "rev5": {"n": 110, "mean_net_pct": -1.68, "wr": 0.345}}},
    "ledger_verdicts": {"PENNY_STOCK": {"wr_pct": 50.0, "pf": 0.1779, "n": 4},
                        "MEME": {"wr_pct": 10.0, "pf": 0.0234, "n": 10},
                        "FUTURES": {"wr_pct": 31.58, "pf": 0.6834, "n": 68}},
}


class PageRegionTests(unittest.TestCase):
    def setUp(self):
        self.mod = load("refresh_market_survey", "refresh_market_survey.py")

    def test_regions_have_expected_keys(self):
        regions = self.mod.page_regions(FIXTURE)
        self.assertEqual(set(regions), {"options_rows", "options_notes", "futures_rows",
                                        "futures_notes", "meme_rows", "meme-window",
                                        "playbook_meme", "playbook_options"})
        self.assertIn("SPY", regions["options_rows"])
        self.assertIn("ZS=F", regions["futures_rows"])
        self.assertIn("Annualised volatility", regions["meme_rows"])
        self.assertIn("31.6%", regions["futures_notes"])
        self.assertIn("2026-12-07", regions["meme-window"])

    def test_markers_exist_once_each_in_the_page(self):
        page = (ROOT / "docs" / "speculative-markets.html").read_text(encoding="utf-8")
        for key in self.mod.page_regions(FIXTURE):
            self.assertEqual(page.count(self.mod.BEGIN % key), 1, key)
            self.assertEqual(page.count(self.mod.END % key), 1, key)

    def test_render_does_not_need_network(self):
        # render_page works off the payload only; a dry run must not write.
        page = (ROOT / "docs" / "speculative-markets.html").read_text(encoding="utf-8")
        self.assertTrue(self.mod.render_page(FIXTURE, dry=True))
        self.assertEqual(page, (ROOT / "docs" / "speculative-markets.html").read_text(encoding="utf-8"))


class ConfigTests(unittest.TestCase):
    def test_config_paths_exist_and_limits_are_numbers(self):
        cfg = json.loads((ROOT / "tools" / "refresh_config.json").read_text(encoding="utf-8"))
        self.assertGreater(cfg["cadence_hours"], 0)
        self.assertGreater(cfg["heartbeat_max_age_hours"], cfg["cadence_hours"])
        for name, spec in cfg["sources"].items():
            self.assertTrue((ROOT / spec["path"]).exists(), name)
            self.assertIsInstance(spec["max_age_hours"], (int, float), name)
            self.assertIn(spec["role"], ("live", "market_survey", "historical_votes"), name)

    def test_published_sources_are_not_frozen_votes(self):
        """A frozen record must never be the freshness basis for a live page."""
        cfg = json.loads((ROOT / "tools" / "refresh_config.json").read_text(encoding="utf-8"))
        frozen = cfg["sources"]["best_picks"]
        self.assertEqual(frozen["role"], "historical_votes")
        self.assertNotIn("generated_utc", frozen["timestamp_keys"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
