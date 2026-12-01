#!/usr/bin/env python3
"""Sanity tests for tools/multiple_testing.py (stdlib unittest)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from multiple_testing import bh_fdr, max_t_permutation, deflated_sharpe, expected_max_sharpe, survives


class TestBH(unittest.TestCase):
    def test_known_bh(self):
        p = [0.01, 0.02, 0.03, 0.04, 0.05]
        reject, padj = bh_fdr(p, 0.05)
        self.assertTrue(all(reject))
        self.assertAlmostEqual(padj[0], 0.05)

    def test_none_rejected(self):
        reject, padj = bh_fdr([0.5, 0.6, 0.7], 0.05)
        self.assertFalse(any(reject))

    def test_mixed(self):
        reject, _ = bh_fdr([0.001, 0.2, 0.9], 0.05)
        self.assertEqual(reject, [True, False, False])


class TestMaxT(unittest.TestCase):
    def test_strong_signal(self):
        observed = [3.0, 1.0]
        null = [[0.1, 2.0], [0.2, 1.5], [0.3, 2.2], [0.0, 1.0]]
        pvals, max_null = max_t_permutation(observed, null)
        self.assertEqual(max_null, [2.0, 1.5, 2.2, 1.0])
        self.assertLess(pvals[0], 0.25)
        self.assertGreaterEqual(pvals[1], 0.50)

    def test_no_signal(self):
        observed = [0.5, 0.4]
        null = [[1.0, 1.0], [1.1, 0.9], [0.8, 1.2]]
        pvals, _ = max_t_permutation(observed, null)
        self.assertEqual(pvals, [1.0, 1.0])

    def test_bad_shape(self):
        with self.assertRaises(ValueError):
            max_t_permutation([1.0], [[1.0, 2.0]])


class TestDSR(unittest.TestCase):
    def test_monotone_in_trials(self):
        low = deflated_sharpe(0.1, n_trials=1, n_obs=100)
        high = deflated_sharpe(0.1, n_trials=1000, n_obs=100)
        self.assertGreater(low, high)
        self.assertLess(high, 1.0)

    def test_expected_max_grows(self):
        self.assertLess(expected_max_sharpe(10, 0.01), expected_max_sharpe(1000, 0.01))

    def test_gate_conjunctive(self):
        good = survives([0.001, 0.2], n_trials=10, sr=1.2, n_obs=1000)
        self.assertTrue(good["passes"])
        bad = survives([0.001, 0.2], n_trials=10000, sr=0.2, n_obs=100)
        self.assertFalse(bad["passes"])


if __name__ == "__main__":
    unittest.main()
