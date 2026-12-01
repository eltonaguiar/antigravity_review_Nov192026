#!/usr/bin/env python3
"""Multiple-testing controls for M-108.

Implements the three layers Mercury proposed, with stdlib only:
  bh_fdr(pvals, alpha)                 Benjamini-Hochberg FDR
  max_t_permutation(obs, null_matrix)  family-wise max-t permutation p-values
  deflated_sharpe(...)                 Bailey & Lopez de Prado deflated Sharpe

A test survives only if BH rejects AND max-t p < 0.05 AND (for a strategy claim)
the deflated Sharpe is still above the hurdle. The caller must also beat a naive
baseline on the same folds; this module cannot do that for you.
"""
from __future__ import annotations
import math
from statistics import NormalDist

_N = NormalDist()
EULER = 0.5772156649015329


def bh_fdr(pvals: list[float], alpha: float = 0.05):
    """Benjamini-Hochberg. Returns (reject, padj) aligned to the input order."""
    m = len(pvals)
    if m == 0:
        return [], []
    order = sorted(range(m), key=lambda i: pvals[i])
    padj = [1.0] * m
    prev = 1.0
    for rank in range(m - 1, -1, -1):
        i = order[rank]
        val = min(prev, pvals[i] * m / (rank + 1))
        padj[i] = val
        prev = val
    reject = [padj[i] <= alpha for i in range(m)]
    return reject, padj


def max_t_permutation(observed: list[float], null_matrix: list[list[float]]):
    """Family-wise p-values under dependence.

    observed: one statistic per test (larger = more significant).
    null_matrix: n_perm rows, each with one null statistic per test.
    Returns (pvals, max_null) where pvals[i] = P(max_j null >= observed[i]).
    """
    n_perm = len(null_matrix)
    if n_perm == 0:
        raise ValueError("null_matrix is empty")
    k = len(observed)
    for row in null_matrix:
        if len(row) != k:
            raise ValueError("null_matrix rows must match observed length")
    max_null = [max(row) for row in null_matrix]
    pvals = []
    for obs in observed:
        ge = sum(1 for m in max_null if m >= obs)
        pvals.append((ge + 1) / (n_perm + 1))
    return pvals, max_null


def expected_max_sharpe(n_trials: int, var_sr: float) -> float:
    """E[max SR] under the null across n_trials independent trials."""
    if n_trials < 1:
        raise ValueError("n_trials must be >= 1")
    if n_trials == 1:
        return 0.0
    a = _N.inv_cdf(1.0 - 1.0 / n_trials)
    b = _N.inv_cdf(1.0 - 1.0 / (n_trials * math.e))
    return math.sqrt(max(var_sr, 0.0)) * ((1.0 - EULER) * a + EULER * b)


def deflated_sharpe(sr: float, n_trials: int, n_obs: int,
                    skew: float = 0.0, kurt: float = 3.0) -> float:
    """Probability the observed SR is real after deflating for n_trials.

    sr: observed (annualised or per-period, keep consistent with n_obs)
    n_obs: number of observations used to estimate sr
    skew, kurt: sample skewness and kurtosis (kurt=3 for normal)
    """
    if n_obs < 2:
        raise ValueError("n_obs must be >= 2")
    var_sr = (1.0 - skew * sr + (kurt - 1.0) / 4.0 * sr * sr) / (n_obs - 1)
    sr0 = expected_max_sharpe(n_trials, var_sr)
    denom = math.sqrt(max(1.0 - skew * sr + (kurt - 1.0) / 4.0 * sr * sr, 1e-12))
    z = (sr - sr0) * math.sqrt(n_obs - 1) / denom
    return _N.cdf(z)


def survives(pvals: list[float], n_trials: int, sr: float, n_obs: int,
             alpha: float = 0.05, skew: float = 0.0, kurt: float = 3.0) -> dict:
    """Conjunctive gate: BH, deflated Sharpe. max-t is separate because it needs nulls."""
    reject, padj = bh_fdr(pvals, alpha)
    dsr = deflated_sharpe(sr, n_trials, n_obs, skew, kurt)
    return {
        "bh_reject": reject,
        "bh_padj": padj,
        "deflated_sharpe": dsr,
        "passes_bh": any(reject),
        "passes_dsr": dsr >= 0.95,
        "passes": any(reject) and dsr >= 0.95,
    }
