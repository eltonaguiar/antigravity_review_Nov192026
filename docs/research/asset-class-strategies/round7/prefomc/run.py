#!/usr/bin/env python3
"""R7-02 pre-FOMC drift. Reproducible; --offline uses the cached CSVs only.

Variants (4) = {W1, W0} x {scheduled-only, all-announcements}.
Deciding metric: excess-over-cash Sharpe vs the EW{SPY,IEF} monthly benchmark (B1);
z = Sharpe-diff / block-bootstrap SE, threshold 3.7365. SPY buy-and-hold (B2) is the
kill-rule reference. See HYPOTHESES.md.
"""
import argparse, csv, json, math, hashlib, datetime as dt
import numpy as np

BASE_SUB = r"docs\research\asset-class-strategies"
WIN_START, WIN_END = dt.date(2004, 1, 2), dt.date(2026, 12, 10)
SIDE_BP = 5e-4          # 5 bp per side
BLOCK = 20             # bootstrap block length (trading days)
BOOT = 2000
SEED = 20261225
Z_THRESH = 3.7365


def find_base():
    import os
    for c in [r"C:\Users\zerou\ar_meas_wt_20261213", os.getcwd()]:
        if os.path.isdir(os.path.join(c, BASE_SUB)):
            return os.path.join(c, BASE_SUB)
    raise SystemExit("cannot locate asset-class-strategies")


BASE = find_base()
SPY_CSV = BASE + r"\data_ohlcv\SPY_ohlcv.csv"
IEF_CSV = BASE + r"\data_ohlcv\IEF_ohlcv.csv"
DTB3_CSV = BASE + r"\data_fred\DTB3.csv"
FOMC_CSV = "fomc_dates.csv"


def load_ohlcv(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            d = dt.datetime.fromtimestamp(int(r["ts"]), dt.timezone.utc).date()
            rows.append((d, float(r["open"]), float(r["close"]), float(r["adjclose"])))
    rows.sort()
    return rows


def load_dtb3(path):
    out = {}
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                out[dt.date.fromisoformat(r["observation_date"])] = float(r["DTB3"])
            except ValueError:
                pass
    return out


def load_fomc(path):
    sched, allx = [], []
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            d = dt.date.fromisoformat(r["date"])
            allx.append(d)
            if r["scheduled_or_not"] == "scheduled":
                sched.append(d)
    return sched, allx


def sharpe(x):
    x = np.asarray(x, float)
    s = x.std(ddof=1)
    return float(x.mean() / s * math.sqrt(252)) if s > 0 else 0.0


def align_cash(dates, dtb):
    """DTB3 forward-filled onto trading days, lagged one business day, as a daily decimal return."""
    last, rate = None, []
    for d in dates:
        if d in dtb:
            last = dtb[d]
        rate.append(last if last is not None else np.nan)
    rate = np.array(rate, float)
    rate = np.concatenate([[rate[0]], rate[:-1]])
    return rate / 100.0 / 252.0


def map_dates(dates, ds):
    """Map calendar dates to the first trading day on/after them; returns an index set."""
    import bisect
    pos = {d: i for i, d in enumerate(dates)}
    out = set()
    for d in ds:
        i = bisect.bisect_left(dates, d)
        if i < len(dates):
            out.add(i)
    return out


def block_idx(n, L, rng):
    nb = int(math.ceil(n / L))
    starts = rng.integers(0, max(1, n - L + 1), size=nb)
    return np.concatenate([np.arange(s, min(s + L, n)) for s in starts])[:n]


def boot_sharpe_diff(a, b, rng):
    n = len(a)
    S, D = [], []
    for _ in range(BOOT):
        i = block_idx(n, BLOCK, rng)
        S.append(sharpe(a[i]))
        D.append(sharpe(a[i]) - sharpe(b[i]))
    return np.array(S), np.array(D)


def ew_bench(spy_cc, ief_cc, dates, cost):
    n = len(dates)
    months = [d.year * 12 + d.month for d in dates]
    w = np.array([0.5, 0.5])
    rets = np.zeros(n)
    for t in range(n):
        rs, ri = spy_cc[t], ief_cc[t]
        pr = w[0] * rs + w[1] * ri
        if t > 0 and months[t] != months[t - 1]:
            turn = abs(0.5 - w[0]) + abs(0.5 - w[1])
            pr -= turn * cost
            w = np.array([0.5, 0.5])
        rets[t] = pr
        if 1 + pr != 0:
            w = np.array([w[0] * (1 + rs), w[1] * (1 + ri)]) / (1 + pr)
    return rets


def variant_returns(hold, kind, cc, ovn, cash, side):
    n = len(cash)
    r = np.array(cash, float)
    for t in range(1, n):
        if t in hold:
            gross = cc[t] if kind == "W1" else (1 + ovn[t]) * (1 + cash[t]) - 1
            r[t] = gross - 2 * side
    return r


def metric(name, r, cash, b1x, spy_cc, hold, rng, n_days):
    ex = r - cash
    S = sharpe(ex)
    Sb = sharpe(b1x)
    Ssamp, D = boot_sharpe_diff(ex, b1x, rng)
    se = D.std(ddof=1)
    diff = S - Sb
    z = diff / se if se > 0 else 0.0
    ci_S = [float(np.percentile(Ssamp, 2.5)), float(np.percentile(Ssamp, 97.5))]
    ci_D = [float(np.percentile(D, 2.5)), float(np.percentile(D, 97.5))]
    years = n_days / 252.0
    nev = len(hold)
    ex_hold = ex[sorted(hold)]
    hsd = ex_hold.std(ddof=1) if len(ex_hold) > 1 else 0.0
    return dict(name=name, excess_sharpe=S, bench_excess_sharpe=Sb, sharpe_diff=diff,
                boot_se=se, z=z, ci_sharpe=ci_S, ci_diff=ci_D,
                total_return=float(np.prod(1 + r) - 1),
                ann_turnover_1x=float(2 * nev / years),
                frac_days_in_market=float(nev / n_days),
                ann_cost_1x=float(2 * nev * SIDE_BP / years),
                n_announcement_days=nev, ann_vol=float(np.std(ex, ddof=1) * math.sqrt(252)),
                hold_mean_excess=float(ex_hold.mean()),
                hold_hit_rate=float((ex_hold > 0).mean()),
                hold_t=float(ex_hold.mean() / (hsd / math.sqrt(nev))) if hsd > 0 else 0.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="use cached CSVs only (default behaviour)")
    ap.parse_args()

    spy = [(d, o, c, a) for (d, o, c, a) in load_ohlcv(SPY_CSV) if WIN_START <= d <= WIN_END]
    ief = load_ohlcv(IEF_CSV)
    ief_map = {d: a for (d, o, c, a) in ief}
    dates = [d for (d, o, c, a) in spy]
    n = len(dates)
    opn = np.array([o for (d, o, c, a) in spy])
    cls = np.array([c for (d, o, c, a) in spy])
    adj = np.array([a for (d, o, c, a) in spy])

    ief_adj = np.array([ief_map[d] for d in dates])  # same US trading days

    cc = np.zeros(n); cc[1:] = adj[1:] / adj[:-1] - 1
    ief_cc = np.zeros(n); ief_cc[1:] = ief_adj[1:] / ief_adj[:-1] - 1
    ovn = np.zeros(n); ovn[1:] = opn[1:] / cls[:-1] - 1

    dtb = load_dtb3(DTB3_CSV)
    cash = align_cash(dates, dtb)

    sched, allx = load_fomc(FOMC_CSV)

    hold_sched = {dates[i] for i in map_dates(dates, sched)}
    hold_all = {dates[i] for i in map_dates(dates, allx)}
    idx_sched = map_dates(dates, sched)
    idx_all = map_dates(dates, allx)

    b1 = ew_bench(cc, ief_cc, dates, SIDE_BP)
    b1x = b1 - cash
    spy_bh_total = float(np.prod(1 + cc) - 1)

    rng = np.random.default_rng(SEED)
    variants = []
    for kind in ("W1", "W0"):
        for cal, hold in (("scheduled", idx_sched), ("all", idx_all)):
            r = variant_returns(hold, kind, cc, ovn, cash, SIDE_BP)
            m = metric("%s_%s" % (kind, cal), r, cash, b1x, cc, hold, rng, n)
            m["causal"] = (cal == "scheduled")
            # 2x cost
            r2 = variant_returns(hold, kind, cc, ovn, cash, 2 * SIDE_BP)
            m["total_return_2x"] = float(np.prod(1 + r2) - 1)
            m["kill_excess_lt_0p5"] = bool(m["excess_sharpe"] < 0.5)
            m["kill_ci_lower_le_0"] = bool(m["ci_sharpe"][0] <= 0)
            m["kill_2x_lt_spy_bh"] = bool(m["total_return_2x"] < spy_bh_total)
            # 5 expanding folds, 21-day embargo
            train_end = int(n * 0.2)
            seg = (n - train_end) // 5
            fold_pos = 0; folds = []
            ex = r - cash
            for k in range(5):
                ts = train_end + k * seg + 21
                te = train_end + (k + 1) * seg if k < 4 else n
                d_ = sharpe(ex[ts:te]) - sharpe(b1x[ts:te])
                folds.append(round(float(d_), 4))
                fold_pos += (d_ > 0)
            m["folds_diff"] = folds
            m["folds_positive"] = int(fold_pos)
            m["kill_folds"] = bool(fold_pos < 3)
            m["verdict"] = ("PASS" if (m["z"] >= Z_THRESH and not (m["kill_excess_lt_0p5"] or m["kill_ci_lower_le_0"] or m["kill_folds"] or m["kill_2x_lt_spy_bh"]))
                            else ("CANDIDATE-EXPLORATORY" if m["z"] >= Z_THRESH else "NO-IMPROVEMENT"))
            variants.append(m)

    # Feb-2018 / 2020 episodes on FOMC days?
    def r_on(d):
        i = dates.index(d)
        return float(cc[i])
    def is_ann(d):
        return d in hold_all, d in hold_sched
    episodes = {}
    for label, days in {"Feb-2018": [dt.date(2018, 2, 5)],
                        "Feb-Mar-2020": [dt.date(2020, 2, 24), dt.date(2020, 2, 27), dt.date(2020, 3, 12), dt.date(2020, 3, 16)]}.items():
        episodes[label] = []
        for d in days:
            if d in dates:
                a, s = is_ann(d)
                episodes[label].append({"date": str(d), "spy_cc": round(r_on(d), 4),
                                        "announcement_any": bool(a), "announcement_scheduled": bool(s)})

    res = dict(
        window=[str(dates[0]), str(dates[-1])], n_days=n,
        spy_sha256=hashlib.sha256(open(SPY_CSV, "rb").read()).hexdigest(),
        ief_sha256=hashlib.sha256(open(IEF_CSV, "rb").read()).hexdigest(),
        dtb3_sha256=hashlib.sha256(open(DTB3_CSV, "rb").read()).hexdigest(),
        fomc_sha256=hashlib.sha256(open(FOMC_CSV, "rb").read()).hexdigest(),
        n_scheduled_days=len(hold_sched), n_all_days=len(hold_all),
        benchmarks=dict(EW_SPY_IEF_total_return=float(np.prod(1 + b1) - 1),
                        EW_SPY_IEF_excess_sharpe=sharpe(b1x),
                        SPY_BH_total_return=spy_bh_total, SPY_BH_excess_sharpe=sharpe(cc - cash)),
        variants=variants, episodes=episodes,
        N_program=268, z_threshold=Z_THRESH, block=BLOCK, boot=BOOT, seed=SEED)

    json.dump(res, open("results.json", "w"), indent=1)

    print("window %s..%s  n=%d" % (dates[0], dates[-1], n))
    print("scheduled announcement days=%d  all=%d" % (len(hold_sched), len(hold_all)))
    print("B1 EW{SPY,IEF}: total %.2f%%  excess Sharpe %.4f | B2 SPY BH total %.1f%%  excess Sharpe %.4f"
          % (100 * res["benchmarks"]["EW_SPY_IEF_total_return"], res["benchmarks"]["EW_SPY_IEF_excess_sharpe"],
             100 * spy_bh_total, res["benchmarks"]["SPY_BH_excess_sharpe"]))
    print("%-10s %8s %8s %8s %7s %-22s %-3s %-6s %-6s %-6s" % ("variant", "exSharpe", "diff", "z", "2x_tot", "CI_diff", "fld", "killS", "killCI", "kill2x"))
    for m in variants:
        print("%-10s %8.4f %8.4f %8.3f %7.2f%% [%6.4f,%6.4f] %d/5 %-6s %-6s %-6s %s"
              % (m["name"], m["excess_sharpe"], m["sharpe_diff"], m["z"], 100 * m["total_return_2x"],
                 m["ci_diff"][0], m["ci_diff"][1], m["folds_positive"],
                 m["kill_excess_lt_0p5"], m["kill_ci_lower_le_0"], m["kill_2x_lt_spy_bh"],
                 m["verdict"] + ("" if m["causal"] else " (look-ahead)")))
        print("           hold: mean_excess=%+.5f/day hit=%.3f t=%.2f  n=%d  total1x=%+.2f%%"
              % (m["hold_mean_excess"], m["hold_hit_rate"], m["hold_t"], m["n_announcement_days"], 100 * m["total_return"]))
    print("episodes:", json.dumps(episodes))


if __name__ == "__main__":
    main()
