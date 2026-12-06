#!/usr/bin/env python3
"""Tests for the fail-closed render gate (stdlib unittest, no pytest needed)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "tools", "gate_render__hy4.py")
WORKFLOW = os.path.join(ROOT, ".github", "workflows", "gates__hy4.yml")

PRIORITY = {"T1": "P0", "T2": "P0", "T3": "P0", "T4": "P0", "T5": "P0", "T6": "P0",
            "T7": "P1", "T8": "P1", "T9": "P1", "T10": "P1",
            "T11": "P2", "T12": "P2", "T13": "P2", "T14": "P3"}
THRESHOLDS = {"schema": "gate-thresholds/v1", "frozen_at": "2026-12-06T19:23:49+00:00",
              "dsr": {"threshold": 0.95, "disqualified_trials_count_toward_N": True},
              "nonoverlap": {"floor": 200},
              "regime": {"status": "DIAGNOSTIC_ONLY",
                         "promotion_rule": "requires a permutation p<0.05"}}


def clean_checks():
    return [{"id": tid, "priority": pri,
             "state": "MANUAL" if tid == "T12" else "PASS",
             "evidence": "fixture"} for tid, pri in PRIORITY.items()]


class GateRenderTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.docs = os.path.join(self.root, "docs")
        os.makedirs(self.docs)
        self.write("action_status.json", {"generated_at": "2026-12-06T00:00:00+00:00",
                                        "checks": clean_checks()})
        self.write("strategies.json", {"generated_at": "2026-12-06T00:00:00+00:00",
                                     "rows": [{"id": "CR-05", "name": "stablecoin_supply_expansion",
                                               "status": "CANDIDATE"}]})
        self.write("gate_thresholds.json", THRESHOLDS)

    def write(self, name, obj):
        with open(os.path.join(self.docs, name), "w", encoding="utf-8") as fh:
            json.dump(obj, fh, indent=1)

    def patch_status(self, task_id, state):
        path = os.path.join(self.docs, "action_status.json")
        with open(path, encoding="utf-8") as fh:
            status = json.load(fh)
        for check in status["checks"]:
            if check["id"] == task_id:
                check["state"] = state
                break
        else:
            self.fail("unknown task id %s" % task_id)
        self.write("action_status.json", status)

    def run_gate(self, *extra):
        return subprocess.run([sys.executable, SCRIPT, "--root", self.root] + list(extra),
                            capture_output=True, text=True, timeout=60)

    def test_clean_status_exits_0(self):
        result = self.run_gate("--stamp")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        stamp_path = os.path.join(self.docs, "gate_stamp__hy4.json")
        self.assertTrue(os.path.isfile(stamp_path), "stamp not written")
        with open(stamp_path, encoding="utf-8") as fh:
            stamp = json.load(fh)
        self.assertTrue(stamp["pass"])
        self.assertEqual(stamp["counts"]["checks"], 14)
        self.assertEqual(stamp["thresholds"]["dsr_threshold"], 0.95)

    def test_fabricated_p0_fail_exits_1(self):
        self.patch_status("T2", "FAIL")
        result = self.run_gate()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("T2", result.stderr)

    def test_page_claiming_candidate_for_failing_row_exits_1(self):
        # DSR gate is failing but the page data still promotes a row.
        self.patch_status("T6", "FAIL")
        result = self.run_gate()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("CANDIDATE", result.stderr)

    def test_regime_gate_failure_also_blocks_promotion(self):
        self.patch_status("T8", "FAIL")
        result = self.run_gate()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("regime", result.stderr)

    def test_promotion_allowed_when_gates_pass(self):
        self.patch_status("T6", "PASS")
        self.patch_status("T8", "PASS")
        self.assertEqual(self.run_gate().returncode, 0)

    def test_missing_input_fails_closed(self):
        os.remove(os.path.join(self.docs, "action_status.json"))
        self.assertNotEqual(self.run_gate().returncode, 0)

    def test_workflow_yaml_parses_and_wires_both_layers(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML unavailable")
        with open(WORKFLOW, encoding="utf-8") as fh:
            cfg = yaml.safe_load(fh)
        triggers = cfg.get("on", cfg.get(True))
        self.assertIn("push", triggers)
        self.assertIn("pull_request", triggers)
        self.assertEqual(cfg["permissions"], {"contents": "read"})
        steps = cfg["jobs"]["gates"]["steps"]
        commands = [s.get("run", "") for s in steps]
        self.assertTrue(any("verify_action_plan.py" in c for c in commands))
        self.assertTrue(any("gate_render__hy4.py" in c for c in commands))
        self.assertLess(next(i for i, c in enumerate(commands) if "verify_action_plan.py" in c),
                        next(i for i, c in enumerate(commands) if "gate_render__hy4.py" in c))


if __name__ == "__main__":
    unittest.main(verbosity=2)
