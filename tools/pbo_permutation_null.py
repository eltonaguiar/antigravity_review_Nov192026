#!/usr/bin/env python3
"""Permutation null for the hub's own CSCV / PBO construction.

The synthetic PBO null published on gate_power.html (about 50% with no edge,
about 35% with half the set edged) was simulated on iid Gaussian strategies.
It was never calibrated on the hub's own construction, so a published hub PBO
of 9.7% had no real-data benchmark. This tool supplies that benchmark.

Construction (matches the current-hub PBO runs described in
docs/strategies_quality_picks.html section 12):

  * one row per strategy, trades ordered chronologically (exit_ts by default,
    because a trade's return is only realised at exit);
  * N=10 contiguous equal-trade-count blocks inside each row;
  * every C(10,5)=252 choice of 5 in-sample blocks, the other 5 out-of-sample;
  * in-sample trades are purged when their holding interval overlaps any
    out-of-sample block's time window;
  * in-sample mean and out-of-sample mean per strategy; the in-sample winner is
    the strategy with the highest in-sample mean; PBO is the share of the 252
    combinations in which that winner's out-of-sample mean is strictly below
    the cross-sectional median of out-of-sample means.

Null: the cross-sectional pairing between in-sample and out-of-sample labels is
shuffled. Permuting block labels *inside* a strategy is a no-op here because
CSCV enumerates every block partition, so the only non-trivial permutation is
across strategies. Two versions are reported:

  A. per-split shuffle - an independent permutation of the out-of-sample mean
     vector for each of the 252 combinations (the direct operationalisation of
     "shuffle which in-sample block pairs with which out-of-sample block");
  B. whole-hub relabeling - one permutation of strategy labels reused for all
     252 combinations. This preserves cross-split dependence (a strategy's OOS
     trajectory stays intact) and is therefore the more conservative test.

Reproduce:
    python tools/pbo_permutation_null.py --reps 2000

Requires pandas and numpy. Writes docs/pbo_permutation_null.json.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import os
import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRADES = os.path.join(REPO, "docs", "all_trades.csv")
STRATEGIES = os.path.join(REPO, "docs", "strategies.json")
DEFAULT_OUT = os.path.join(REPO, "docs", "pbo_permutation_null.json")
PUBLISHED_PBO = 0.097  # independent implementation, N=10/k=5, current hub


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_trades() -> tuple[pd.DataFrame, list[str], str]:
    df = pd.read_csv(TRADES, low_memory=False)
    df["entry_ts"] = pd.to_datetime(df["entry_ts"], errors="coerce")
    df["exit_ts"] = pd.to_datetime(df["exit_ts"], errors="coerce")
    hub = json.load(open(STRATEGIES, encoding="utf-8"))
    hub_ids = [row["id"] for row in hub["rows"]]
    return df, hub_ids, hub.get("generated_at", "")


def build_matrices(
    df: pd.DataFrame,
    rows_min: int,
    n_blocks: int,
    embargo: float,
    sort_col: str,
):
    """Return per-strategy IS/OOS mean matrices, one column per combination."""
    combos = list(itertools.combinations(range(n_blocks), n_blocks // 2))
    ids: list[str] = []
    is_rows: list[np.ndarray] = []
    oos_rows: list[np.ndarray] = []
    purged_total = 0
    combos_arr = [np.asarray(c, dtype=int) for c in combos]

    for sid, sub in df.groupby("strategy_id", sort=False):
        n = len(sub)
        if n < max(rows_min, n_blocks):
            continue
        sub = sub.sort_values([sort_col, "entry_ts"], na_position="last")
        net = sub["net_pct"].to_numpy(dtype=float)
        entry = sub["entry_ts"].to_numpy("datetime64[ns]")
        exit_ = sub["exit_ts"].to_numpy("datetime64[ns]")
        block_id = np.minimum((np.arange(n) * n_blocks) // n, n_blocks - 1)

        # Time window of every block, used for the overlap purge.
        windows: list[tuple[np.datetime64, np.datetime64] | None] = []
        for b in range(n_blocks):
            m = block_id == b
            e, x = entry[m], exit_[m]
            ok = ~np.isnat(e) & ~np.isnat(x)
            windows.append((e[ok].min(), x[ok].max()) if ok.any() else None)

        has_ts = ~np.isnat(entry) & ~np.isnat(exit_)
        overlaps = np.zeros((n, n_blocks), dtype=bool)
        for b, window in enumerate(windows):
            if window is None:
                continue
            lo, hi = window
            pad = int((hi - lo).astype("timedelta64[ns]").astype(np.int64) * embargo)
            lo = lo - np.timedelta64(pad, "ns")
            hi = hi + np.timedelta64(pad, "ns")
            overlaps[has_ts, b] = (entry[has_ts] <= hi) & (exit_[has_ts] >= lo)

        is_mean = np.full(len(combos), np.nan)
        oos_mean = np.full(len(combos), np.nan)
        for ci, is_blocks in enumerate(combos_arr):
            oos_blocks = np.asarray(
                [b for b in range(n_blocks) if b not in is_blocks], dtype=int
            )
            oos_mask = (block_id == oos_blocks[:, None]).any(axis=0)
            if not oos_mask.any():
                continue
            oos_mean[ci] = net[oos_mask].mean()

            is_mask = (block_id == is_blocks[:, None]).any(axis=0)
            bad = overlaps[:, oos_blocks].any(axis=1)
            purged_total += int((is_mask & bad).sum())
            is_mask = is_mask & ~bad
            if not is_mask.any():
                continue
            is_mean[ci] = net[is_mask].mean()

        ids.append(sid)
        is_rows.append(is_mean)
        oos_rows.append(oos_mean)

    return ids, np.array(is_rows), np.array(oos_rows), combos, purged_total


def summarise(x: np.ndarray) -> dict:
    hist, edges = np.histogram(x, bins=np.linspace(0.0, 1.0, 21))
    return {
        "mean": float(x.mean()),
        "sd": float(x.std(ddof=1)),
        "min": float(x.min()),
        "max": float(x.max()),
        "q": {
            str(q): float(np.percentile(x, q))
            for q in (0, 1, 5, 10, 25, 50, 75, 90, 95, 99, 100)
        },
        "histogram": {
            "edges": [round(float(e), 4) for e in edges],
            "counts": [int(v) for v in hist],
        },
    }


def analyse(
    df: pd.DataFrame,
    hub_rows: int,
    rows_min: int,
    n_blocks: int,
    embargo: float,
    sort_col: str,
    reps: int,
    seed: int,
) -> dict:
    ids, is_mat, oos_mat, combos, purged = build_matrices(
        df, rows_min, n_blocks, embargo, sort_col
    )
    eligible = np.isfinite(is_mat) & np.isfinite(oos_mat)
    complete = eligible.all(axis=1)
    is_c = is_mat[complete]
    oos_c = oos_mat[complete]
    n_combos = is_c.shape[1]
    n_rows = is_c.shape[0]
    if n_rows < 2:
        raise SystemExit(f"need >=2 complete-case strategies, got {n_rows}")

    winners = np.array([int(np.argmax(is_c[:, c])) for c in range(n_combos)])
    medians = np.median(oos_c, axis=0)
    below = np.array(
        [oos_c[winners[c], c] < medians[c] for c in range(n_combos)], dtype=bool
    )
    observed = float(below.mean())

    rng = np.random.default_rng(seed)
    null_a = np.empty(reps, dtype=float)  # independent permutation per split
    null_b = np.empty(reps, dtype=float)  # one global relabeling
    for r in range(reps):
        hits_a = 0
        for c in range(n_combos):
            perm = rng.permutation(n_rows)
            if oos_c[perm[winners[c]], c] < medians[c]:
                hits_a += 1
        null_a[r] = hits_a / n_combos
        perm = rng.permutation(n_rows)
        hits_b = sum(
            oos_c[perm[winners[c]], c] < medians[c] for c in range(n_combos)
        )
        null_b[r] = hits_b / n_combos

    def pct(x: np.ndarray, value: float) -> float:
        return float((x <= value).mean())

    return {
        "design": {
            "rows_min": rows_min,
            "n_blocks": n_blocks,
            "k": n_blocks // 2,
            "embargo": embargo,
            "sort": sort_col,
            "seed": seed,
            "permutations": reps,
            "null_A": "per-split cross-sectional label shuffle (independent permutation per combination)",
            "null_B": "single global cross-sectional relabeling (same permutation across all combinations)",
        },
        "universe": {
            "hub_rows": hub_rows,
            "rows_with_trades": int(df["strategy_id"].nunique()),
            "rows_ranked": len(ids),
            "rows_complete": int(complete.sum()),
            "combinations": n_combos,
            "purged_is_trades": int(purged),
        },
        "observed": {
            "pbo": observed,
            "below": int(below.sum()),
            "combinations": n_combos,
            "published_pbo": PUBLISHED_PBO,
            "percentile_of_published_per_split": pct(null_a, PUBLISHED_PBO),
            "percentile_of_published_global": pct(null_b, PUBLISHED_PBO),
            "percentile_of_self_per_split": pct(null_a, observed),
            "percentile_of_self_global": pct(null_b, observed),
            "p_per_split": float(((null_a <= observed).sum() + 1) / (reps + 1)),
            "p_global": float(((null_b <= observed).sum() + 1) / (reps + 1)),
            "z_per_split": float((observed - null_a.mean()) / null_a.std(ddof=1)),
            "z_global": float((observed - null_b.mean()) / null_b.std(ddof=1)),
        },
        "null_per_split": summarise(null_a),
        "null_global": summarise(null_b),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--reps", type=int, default=2000)
    ap.add_argument("--rows-min", type=int, default=30)
    ap.add_argument("--n-blocks", type=int, default=10)
    ap.add_argument("--embargo", type=float, default=0.0)
    ap.add_argument("--sort", choices=["exit_ts", "entry_ts"], default="exit_ts")
    ap.add_argument("--seed", type=int, default=20261207)
    ap.add_argument("--out", default=DEFAULT_OUT)
    args = ap.parse_args()

    t0 = time.time()
    df, hub_ids, hub_generated = load_trades()
    main_res = analyse(
        df, len(hub_ids), args.rows_min, args.n_blocks, args.embargo,
        args.sort, args.reps, args.seed,
    )
    sensitivity = {
        "sort_entry": analyse(
            df, len(hub_ids), args.rows_min, args.n_blocks, args.embargo,
            "entry_ts", max(500, args.reps // 2), args.seed,
        ),
        "n_blocks_8": analyse(
            df, len(hub_ids), args.rows_min, 8, args.embargo,
            args.sort, max(500, args.reps // 2), args.seed,
        ),
        "rows_min_10": analyse(
            df, len(hub_ids), 10, args.n_blocks, args.embargo,
            args.sort, max(500, args.reps // 2), args.seed,
        ),
    }
    payload = {
        "schema": "pbo-permutation-null/v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "hub_generated_at": hub_generated,
        "inputs": {
            "all_trades": {
                "path": "docs/all_trades.csv",
                "sha256": sha256(TRADES),
                "rows": int(len(df)),
            },
            "strategies": {
                "path": "docs/strategies.json",
                "sha256": sha256(STRATEGIES),
                "rows": len(hub_ids),
            },
        },
        "main": main_res,
        "sensitivity": sensitivity,
        "runtime_seconds": round(time.time() - t0, 1),
    }
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
        fh.write("\n")

    m = main_res["observed"]
    print(
        f"hub {main_res['universe']['hub_rows']} rows / "
        f"{main_res['universe']['rows_ranked']} ranked / "
        f"{main_res['universe']['rows_complete']} complete; "
        f"PBO {100*m['pbo']:.2f}% ({m['below']}/{m['combinations']})"
    )
    print(
        "null A (per-split): "
        f"mean {100*main_res['null_per_split']['mean']:.2f}% "
        f"sd {100*main_res['null_per_split']['sd']:.2f}%; "
        f"published 9.7% at {100*m['percentile_of_published_per_split']:.2f}th pct"
    )
    print(
        "null B (whole-hub): "
        f"mean {100*main_res['null_global']['mean']:.2f}% "
        f"sd {100*main_res['null_global']['sd']:.2f}%; "
        f"published 9.7% at {100*m['percentile_of_published_global']:.2f}th pct"
    )
    print(f"wrote {args.out} ({payload['runtime_seconds']}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
