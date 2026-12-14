"""Recorder and gate for pre-declared paper forward tests.

A forward test is only worth the name if its rule, cost and pass line were fixed
before the first forward bar. So the rule lives in registry.json, frozen, and this
file only does three things:

  --record   rebuild the trade list from bars AFTER each test's freeze_last_bar,
             and rewrite state/<id>_trades.jsonl (same input -> same file, so a
             re-run can never invent trades or count a test twice)
  --gate     compare the recorded trades with the pre-declared pass line and say
             insufficient / pass / fail. No judgement beyond the frozen rules.

Accounting matches challenger.py exactly, so the forward PF is in the same units
as the pre-freeze evidence (cost_bps charged on entry, one position, t+1 hold).

Run:
    python forward_test.py --record --gate
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

for _v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS",
           "NUMEXPR_NUM_THREADS"):
    os.environ[_v] = "1"
try:
    import ctypes
    ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x40)
except Exception:
    pass

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "state")
RULES = os.path.join(HERE, "..", "daily_rules_2026-12-13")
sys.path.insert(0, os.path.abspath(RULES))

from class_scorecard import load_series                      # noqa: E402
from sweep import families, net_returns                      # noqa: E402
from binance_check import klines                             # noqa: E402


def price_series(test: dict) -> pd.Series | None:
    """Load bars from the test's declared source. A CSV is not assumed."""
    src = test.get("price_source") or {"type": "csv", "path": test.get("price_file")}
    kind = src.get("type")
    if kind == "binance":
        try:
            return klines(src["symbol"])
        except Exception as exc:
            print(f"  [source] binance fetch failed: {type(exc).__name__}: {exc}", flush=True)
            return None
    if kind == "csv" or "path" in src:
        return load_series(src["path"])
    # A source this runner does not own (e.g. yfinance, gated by voltarget_forward.py).
    # Fail closed: no series, so the caller reports "source unavailable" instead of crashing.
    print(f"  [source] '{kind}' source for {test.get('id')} is not loaded by this runner", flush=True)
    return None


def owns(test: dict) -> bool:
    """True when this runner can load the test's price source.

    The registry holds tests for more than one runner; voltarget_forward.py owns
    the yfinance books. A runner must only judge what it can load, so a test it
    cannot price is skipped, never silently passed.
    """
    src = test.get("price_source") or {"type": "csv", "path": test.get("price_file")}
    return src.get("type") in (None, "csv", "binance") or "path" in src


def pf_of(tr: np.ndarray) -> float | None:
    """Profit factor: gross gain over gross loss. None when undefined."""
    if tr.size == 0:
        return None
    gains = float(tr[tr > 0].sum())
    losses = float(-tr[tr < 0].sum())
    if losses > 0:
        return gains / losses
    return float("inf") if gains > 0 else None


def bootstrap_ci_low(tr: np.ndarray, draws: int, seed: int, ci: float) -> float | None:
    """Lower bound of PF under resampling with replacement."""
    if tr.size < 2:
        return None
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(draws):
        s = rng.choice(tr, size=tr.size, replace=True)
        pf = pf_of(s)
        if pf is not None and np.isfinite(pf):
            vals.append(pf)
    if not vals:
        return None
    return float(np.percentile(vals, ci * 100))


def record(test: dict) -> dict:
    """Rebuild the forward trade list for one test. Returns a status row."""
    s = price_series(test)
    if s is None or s.empty:
        return {"id": test["id"], "error": "price source unavailable"}
    freeze = pd.Timestamp(test["freeze_last_bar"])
    w = families(s)[test["rule"]]
    r1 = s.pct_change()
    net = net_returns(w, r1, test["cost_bps_round_trip"]).fillna(0.0)
    held = w.shift(1).fillna(0.0)

    trades, acc, entry = [], None, None
    for dt, h, r in zip(s.index, held.to_numpy(), net.to_numpy()):
        if h > 0:
            if acc is None:
                acc, entry = 1.0, dt
            acc *= 1 + r
        elif acc is not None:
            if entry > freeze:
                trades.append({"entry": str(entry.date()), "exit": str(dt.date()),
                               "bars": int((dt - entry).days),
                               "ret_pct": round((acc - 1) * 100, 4)})
            acc, entry = None, None
    open_trade = None
    if acc is not None and entry is not None and entry > freeze:
        open_trade = {"entry": str(entry.date()), "last_bar": str(s.index[-1].date()),
                      "ret_pct": round((acc - 1) * 100, 4)}

    os.makedirs(STATE, exist_ok=True)
    path = os.path.join(STATE, f"{test['id']}_trades.jsonl")
    with open(path, "w", encoding="utf-8") as fh:
        for t in trades:
            fh.write(json.dumps(t) + "\n")

    # data-integrity gate: a frozen price series can fake the whole one-bar edge
    tail = s.iloc[-90:]
    stale_share = float((tail.diff().fillna(1.0) == 0).mean()) if len(tail) > 2 else 0.0

    status = {
        "id": test["id"], "name": test["name"], "symbol": test["symbol"],
        "stale_share_last_90": round(stale_share, 3),
        "data_stale": bool(stale_share > 0.10),
        "rule": test["rule"], "cost_bps_round_trip": test["cost_bps_round_trip"],
        "freeze_last_bar": test["freeze_last_bar"],
        "data_last_bar": str(s.index[-1].date()),
        "forward_bars": int((s.index > freeze).sum()),
        "closed_trades": len(trades),
        "open_trade": open_trade,
        "recorded_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "trades_file": os.path.relpath(path, HERE).replace("\\", "/"),
    }
    return status


def verify_accounting(test: dict) -> dict:
    """Replay the rule on the pre-freeze out-of-sample window.

    The gate is only meaningful if its trade extraction agrees with the evidence
    that justified the test. This rebuilds the same trades from the same series
    with the freeze moved back to the start of the out-of-sample window, and
    compares the profit factor with the number in registry.json.
    """
    s = price_series(test)
    if s is None or s.empty:
        return {"id": test["id"], "error": "price source unavailable"}
    cut = int(len(s) * 0.6)
    oos_start = s.index[cut]
    w = families(s)[test["rule"]]
    net = net_returns(w, s.pct_change(), test["cost_bps_round_trip"]).fillna(0.0)
    held = w.shift(1).fillna(0.0)
    tr, acc = [], None
    for h, r in zip(held.to_numpy(), net.to_numpy()):
        if h > 0:
            acc = 1.0 if acc is None else acc
            acc *= 1 + r
        elif acc is not None:
            tr.append(acc - 1)
            acc = None
    # only the segment from the OOS start onwards, in the same order as meme_cost
    dates = list(s.index)
    tr_oos, acc, start_i = [], None, cut
    for i, (h, r) in enumerate(zip(held.to_numpy(), net.to_numpy())):
        if i < start_i:
            continue
        if h > 0:
            acc = 1.0 if acc is None else acc
            acc *= 1 + r
        elif acc is not None:
            tr_oos.append(acc - 1)
            acc = None
    a = np.array(tr_oos, dtype=float)
    pf = pf_of(a)
    ev = test.get("evidence_pre_freeze", {})
    want_key = f"pf_at_{int(test['cost_bps_round_trip'])}bp"
    want = ev.get(want_key)
    return {
        "id": test["id"], "oos_start": str(oos_start.date()), "oos_bars": int(len(s) - cut),
        "n_trades": int(a.size), "pf_rebuilt": None if pf is None else round(pf, 3),
        f"pf_expected_{want_key}": want,
        "matches": (pf is not None and want is not None
                    and abs(pf - want) <= max(0.05, 0.02 * abs(want))),
    }


def self_test(test: dict) -> None:
    """Exercise the three gate branches on known books, in a temp directory."""
    import tempfile
    global STATE
    good = [0.021] * 30 + [-0.006] * 20          # PF ~5.3, high win share
    flat = [-0.012] * 50                          # all losers
    cases = [("empty", [], "insufficient"),
             ("known-good", good, "pass"),
             ("all-losers", flat, "fail")]
    # 50-trade books, so the sample line is lowered for the pass/fail branches only
    t = dict(test, **{"pass": dict(test["pass"], min_closed_trades=30)})
    old = STATE
    try:
        for name, rets, want in cases:
            STATE = tempfile.mkdtemp()
            with open(os.path.join(STATE, f"{test['id']}_trades.jsonl"), "w",
                      encoding="utf-8") as fh:
                for r in rets:
                    fh.write(json.dumps({"ret_pct": r * 100}) + "\n")
            got = gate(t, {"forward_bars": 0, "data_last_bar": None})
            ok = "ok" if got["verdict"] == want else "WRONG"
            print(f"  {name:12s} verdict={got['verdict']:12s} want={want:12s} {ok} "
                  f"(pf={got['all']['pf']} ci_lb={got['pf_bootstrap_ci_low']})")
    finally:
        STATE = old


def gate(test: dict, status: dict) -> dict:
    """Compare recorded trades with the frozen pass line."""
    path = os.path.join(STATE, f"{test['id']}_trades.jsonl")
    tr = []
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if line:
                tr.append(json.loads(line)["ret_pct"] / 100.0)
    a = np.array(tr, dtype=float)
    p = test["pass"]
    out = {
        "id": test["id"],
        "n_closed": int(a.size),
        "min_closed_trades": p["min_closed_trades"],
        "cost_bps_round_trip": test["cost_bps_round_trip"],
    }
    for label, seg in (("all", a), ("first_50", a[:50])):
        if seg.size == 0:
            out[label] = {"pf": None, "win_rate": None, "mean_pct": None, "total_pct": None}
            continue
        out[label] = {
            "n": int(seg.size),
            "pf": None if pf_of(seg) is None else round(pf_of(seg), 3),
            "win_rate": round(float((seg > 0).mean()), 3),
            "mean_pct": round(float(seg.mean() * 100), 3),
            "total_pct": round(float((np.prod(1 + seg) - 1) * 100), 2),
        }
    lo = bootstrap_ci_low(a, p["bootstrap_draws"], p["bootstrap_seed"], p["bootstrap_ci"])
    out["pf_bootstrap_ci_low"] = None if lo is None else round(lo, 3)

    if status.get("data_stale"):
        verdict = "invalid_data"
        why = (f"{status['stale_share_last_90']:.0%} of the last 90 closes are unchanged; "
               "the price file is frozen or stale, so the trades are not evidence")
    elif a.size < p["min_closed_trades"]:
        verdict = "insufficient"
        why = f"n={a.size} < {p['min_closed_trades']} closed trades"
    elif lo is None or lo <= p["pf_bootstrap_ci_low_gt"]:
        verdict = "fail"
        why = f"PF CI-LB {out['pf_bootstrap_ci_low']} <= {p['pf_bootstrap_ci_low_gt']}"
    else:
        verdict = "pass"
        why = f"PF CI-LB {out['pf_bootstrap_ci_low']} > {p['pf_bootstrap_ci_low_gt']} at n={a.size}"
    out["verdict"] = verdict
    out["why"] = why
    out["forward_bars"] = status.get("forward_bars")
    out["data_last_bar"] = status.get("data_last_bar")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--record", action="store_true", help="rebuild trade lists from bars after freeze")
    ap.add_argument("--gate", action="store_true", help="print the pre-declared verdict")
    ap.add_argument("--verify", action="store_true",
                    help="replay the pre-freeze window and check the accounting matches")
    ap.add_argument("--self-test", action="store_true", dest="self_test",
                    help="exercise the gate on known books")
    ap.add_argument("--registry", default=os.path.join(HERE, "registry.json"))
    args = ap.parse_args()
    if not (args.record or args.gate or args.verify or args.self_test):
        args.record = args.gate = True

    reg = json.load(open(args.registry, encoding="utf-8"))
    if args.self_test:
        for test in reg["tests"]:
            if not owns(test):
                print(f"self-test {test['id']} SKIP (not this runner's source)")
                continue
            print(f"self-test {test['id']}")
            self_test(test)
        return

    if args.verify:
        for test in reg["tests"]:
            if not owns(test):
                print(f"{test['id']} SKIP verify (not this runner's source)")
                continue
            v = verify_accounting(test)
            print(json.dumps(v, indent=1))
            if "error" in v:
                print(f"  SKIP {v['error']}")
                continue
            print("  ACCOUNTING", "MATCHES" if v.get("matches") else "DOES NOT MATCH")
        return

    gates = []
    for test in reg["tests"]:
        if not owns(test):
            print(f"{test['id']}  SKIP gate (not this runner's source)")
            continue
        status = record(test)
        print(f"{test['id']}  {test['name']}")
        if "error" in status:
            print(f"  ERROR {status['error']}")
            continue
        print(f"  data last bar {status['data_last_bar']}, forward bars {status['forward_bars']}, "
              f"closed trades {status['closed_trades']}")
        if status.get("data_stale"):
            print(f"  WARNING price file stale: {status['stale_share_last_90']:.0%} of the last 90 "
                  "closes unchanged")
        if args.gate:
            g = gate(test, status)
            gates.append(g)
            print(f"  PF all={g['all']['pf']} n={g['n_closed']}  first50 PF={g['first_50']['pf']}  "
                  f"CI-LB={g['pf_bootstrap_ci_low']}")
            print(f"  VERDICT {g['verdict'].upper()} — {g['why']}")

    if gates:
        path = os.path.join(STATE, "gate_latest.json")
        # Other runners (voltarget_forward.py) own tests this runner skips; keep their
        # verdict instead of overwriting the shared state with only our own gates.
        kept = []
        if os.path.exists(path):
            try:
                prev = json.load(open(path, encoding="utf-8"))
                mine = {g["id"] for g in gates}
                kept = [g for g in prev.get("gates", []) if g.get("id") not in mine]
            except Exception:
                kept = []
        out = {"generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "registry_frozen_utc": reg["frozen_utc"], "gates": gates + kept}
        os.makedirs(STATE, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(out, fh, indent=1)
        print("\nwrote", path)


if __name__ == "__main__":
    main()
