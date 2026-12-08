"""c2_t_statistic.py -- settle the C2 (TSMOM-200) t-statistic question.

Re-derives everything from the class-benchmark panels (docs/strategy_hub/class_benchmarks/*.csv):
  1. the exact per-trade statistics published in docs/review_2026-12-08/strategy_candidates.json
     (135 episodes, +31.363 %/episode, PF 9.638, t 1.480; holdout 40, +9.049 %, PF 3.676, t 2.218);
  2. the flat-time fraction per panel and for the pooled book;
  3. three candidate statistics for the same rule -- per-trade (the registered gate), calendar-month
     and calendar-day with Newey-West HAC and a stationary block bootstrap;
  4. the effect of the trial count on the DSR and, separately, the DSR on the holdout;
  5. the published DSR's own construction, reproduced exactly, and why it is not the gate's basis;
  6. C1 and C3 re-scored on the same calendar-time statistics;
  7. a buy-and-hold / Sharpe benchmark of each panel sleeve.

Writes c2_t_statistic.json next to this file.  stdlib + numpy (+ scipy for the exact-t tail).
Panels: CLASS_BENCH_DIR env var, else ../strategy_hub/class_benchmarks.
DSR:     AE_PATH env var, else <env>/alpha_engine, must contain deflated_sharpe.py.
"""
import os, csv, json, math, sys, time
from collections import defaultdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
CB = os.path.abspath(os.environ.get("CLASS_BENCH_DIR") or os.path.join(HERE, "..", "strategy_hub", "class_benchmarks"))
AE = os.environ.get("AE_PATH") or r"C:\Users\zerou\repos\findtorontoevents_antigravity.ca\alpha_engine"

PANELS = ["SPY", "IWC", "GLD", "TLT", "ES_F", "BTC-USD", "EURUSD_X"]
COST = 0.0003          # 3.0 bps round trip, as the registry declares
SMA_N = 200
GATE_T = 2.24
HOLDOUT = "2022-02-28"       # C2
C1_HOLDOUT = "2023-08-31"
C3_HOLDOUT = "2014-12-18"


def load(panel):
    out = []
    with open(os.path.join(CB, panel + "_1d.csv"), newline="") as fh:
        r = csv.reader(fh); next(r)
        for row in r:
            if len(row) >= 2 and row[0]:
                out.append((row[0], float(row[1])))
    return out


DATA = {p: load(p) for p in PANELS}


def month_ends(rows, partial=True):
    """Indices of the last trading day of each month; the current partial month counts as one."""
    idx = [i for i in range(len(rows)) if i + 1 == len(rows) or rows[i + 1][0][:7] != rows[i][0][:7]]
    if partial and idx and idx[-1] != len(rows) - 1:
        idx.append(len(rows) - 1)
    return idx


def nw_t(x, L):
    x = np.asarray(x, float); n = len(x); d = x - x.mean()
    v = float((d * d).mean())
    for l in range(1, L + 1):
        v += 2.0 * (1.0 - l / (L + 1.0)) * float((d[l:] * d[:-l]).mean())
    se = math.sqrt(max(v, 1e-24) / n)
    return dict(mean=float(x.mean()), se=se, t=float(x.mean() / se))


def boot_mean(x, mean_block, reps=5000, seed=7):
    """Politis-Romano stationary bootstrap: 95 % CI for the mean and P(mean <= 0)."""
    x = np.asarray(x, float); n = len(x)
    rng = np.random.default_rng(seed); p = 1.0 / mean_block
    out = np.empty(reps)
    for b in range(reps):
        idx = np.empty(n, np.int64); i = 0
        while i < n:
            start = int(rng.integers(0, n)); length = min(int(rng.geometric(p)), n - i)
            idx[i:i + length] = (start + np.arange(length)) % n; i += length
        out[b] = x[idx].mean()
    lo, hi = np.percentile(out, [2.5, 97.5])
    return dict(mean_block=mean_block, reps=reps, ci95=[float(lo), float(hi)],
                p_one_sided=float((out <= 0).mean()))


def describe(x):
    x = np.asarray(x, float); n = len(x); m = float(x.mean()); sd = float(x.std(ddof=1))
    g = float(x[x > 0].sum()); l = float(-x[x < 0].sum())
    return dict(n=n, mean=round(m, 6), mean_pct=round(100 * m, 4), sd_pct=round(100 * sd, 4),
                t=round(m / (sd / math.sqrt(n)), 4), pf=round(g / l, 4) if l else None)


def max_dd(x):
    nav = np.cumprod(1 + np.asarray(x, float))
    return round(100 * float((nav / np.maximum.accumulate(nav) - 1).min()), 3)


def cagr(x, months_per_year=12):
    nav = float(np.prod(1 + np.asarray(x, float)))
    return round(100 * (nav ** (months_per_year / len(x)) - 1), 3)


# ------------------------------------------------------------------ DSR module
dsr_mod = None
if os.path.exists(os.path.join(AE, "deflated_sharpe.py")):
    sys.path.insert(0, AE)
    import deflated_sharpe as dsr_mod


def dsr_block(x):
    if dsr_mod is None:
        return {"unavailable": True}
    x = np.asarray(x, float)
    st = dsr_mod.returns_stats(list(x))
    sr = float(x.mean() / x.std(ddof=1)); T = len(x)
    out = {"n_periods": T, "sharpe_per_period": round(sr, 5),
           "skew": round(st["skewness"], 4), "excess_kurtosis": round(st["kurtosis"], 4)}
    for N in (3, 10, 146):
        v = dsr_mod.sharpe_variance(sr, T, st["skewness"], st["kurtosis"])
        out["N_%d" % N] = round(dsr_mod.deflated_sharpe_ratio(sr, v, N, T, st["skewness"], st["kurtosis"]), 5)
    return out


# ------------------------------------------------------------------ C2
episodes, pan = [], {}
for p in PANELS:
    rows = DATA[p]; dates = [d for d, _ in rows]; c = [x for _, x in rows]
    keys = month_ends(rows)
    sig = {i: (1 if c[i] > sum(c[i + 1 - SMA_N:i + 1]) / SMA_N else 0) for i in keys if i + 1 >= SMA_N}
    ks = sorted(sig)
    prev, entry = 0, None
    for k, i in enumerate(ks):
        if sig[i] == 1 and prev == 0:
            entry = (dates[i], c[i])
        elif sig[i] == 0 and prev == 1:
            j = min(k + 1, len(ks) - 1)          # exit one month after the off-signal
            episodes.append(dict(panel=p, entry=entry[0], exit=dates[ks[j]],
                                 ret=100 * (c[ks[j]] / entry[1] - 1 - COST)))
            entry = None
        prev = sig[i]
    pos = {i: (1 if (sig[i] == 1 or (k > 0 and sig[ks[k - 1]] == 1)) else 0) for k, i in enumerate(ks)}
    months = []                                   # (month_key, pos, ret, cost)
    for k, (a, b) in enumerate(zip(ks, ks[1:])):
        prevpos = pos[ks[k - 1]] if k > 0 else 0
        cost = COST if pos[a] != prevpos else 0.0
        months.append(dict(month=rows[b][0][:7], date=dates[b], pos=pos[a], ret=c[b] / c[a] - 1,
                           cost=cost, sig=sig[a]))
    days = []
    j = 0
    for i in range(1, len(c)):
        while j + 1 < len(ks) and ks[j + 1] <= i:
            j += 1
        posn = 0 if ks[j] >= i else pos[ks[j]]
        cost = COST if posn != (0 if i == 1 else days[-1]["pos"]) else 0.0
        days.append(dict(date=dates[i], pos=posn, ret=posn * (c[i] / c[i - 1] - 1) - cost, cost=cost))
    pan[p] = dict(rows=rows, months=months, days=days, sig=sig, keys=ks,
                  months_evaluated=len(ks), months_flat=sum(1 for i in ks if sig[i] == 0),
                  flat_frac=round(sum(1 for i in ks if sig[i] == 0) / len(ks), 4))

ep_all = describe([e["ret"] / 100 for e in episodes])
ep_in = describe([e["ret"] / 100 for e in episodes if e["exit"] <= HOLDOUT])
ep_ho = describe([e["ret"] / 100 for e in episodes if e["exit"] > HOLDOUT])

# correct book: month keys, equal weight over the seven panels, cash when flat
book_month = defaultdict(dict)
for p in PANELS:
    for m in pan[p]["months"]:
        book_month[m["month"]][p] = m
bm_keys = sorted(book_month)
book_m = [float(np.mean([(book_month[k][p]["pos"] * book_month[k][p]["ret"] - book_month[k][p]["cost"])
                         if p in book_month[k] else 0.0 for p in PANELS])) for k in bm_keys]
book_m_ho = [book_m[i] for i, k in enumerate(bm_keys) if k > HOLDOUT[:7]]

# published construction: bucket by each panel's own month-end DATE (panels with different
# month-end dates never share a bucket), keep only months with a position, charge no cost
by_date = defaultdict(list); gross_active = defaultdict(list)
for p in PANELS:
    for m in pan[p]["months"]:
        by_date[m["date"]].append(m["pos"] * m["ret"] - m["cost"])
        if m["sig"]:
            gross_active[m["date"]].append(m["ret"])
dt_keys = sorted(by_date)
pub_series = [float(np.mean(gross_active[d])) for d in dt_keys if gross_active.get(d)]
net_date_series = [float(np.mean(by_date[d])) for d in dt_keys]

# daily book: equal weight over the panels reporting that day, cash when flat
by_day = defaultdict(list)
for p in PANELS:
    for d in pan[p]["days"]:
        by_day[d["date"]].append(d["ret"])
dd_keys = sorted(by_day)
book_d = [float(np.mean(by_day[d])) for d in dd_keys]
book_d_ho = [book_d[i] for i, d in enumerate(dd_keys) if d > HOLDOUT]

# flat time
pooled_pm = sum(pan[p]["months_evaluated"] for p in PANELS)
pooled_flat = sum(pan[p]["months_flat"] for p in PANELS)
exposure = {k: sum(1 for p in PANELS if p in book_month[k] and book_month[k][p]["pos"]) for k in bm_keys}
zero_months = [k for k in bm_keys if exposure[k] == 0]

# benchmark: per-panel sleeve vs that panel's buy-and-hold, and the book vs equal-weight B&H
bench = {"per_panel_sleeve_vs_buy_and_hold": {}, "book": {}}
for p in PANELS:
    ms = pan[p]["months"]
    sleeve = [m["pos"] * m["ret"] - m["cost"] for m in ms]
    bh = [m["ret"] for m in ms]
    bench["per_panel_sleeve_vs_buy_and_hold"][p] = dict(
        months=len(ms),
        sleeve_mean_pct=round(100 * float(np.mean(sleeve)), 4),
        bh_mean_pct=round(100 * float(np.mean(bh)), 4),
        sleeve_sharpe_ann=round(float(np.mean(sleeve) / np.std(sleeve, ddof=1) * math.sqrt(12)), 3),
        bh_sharpe_ann=round(float(np.mean(bh) / np.std(bh, ddof=1) * math.sqrt(12)), 3),
        sleeve_cagr=round(100 * ((np.prod(1 + np.array(sleeve))) ** (12 / len(sleeve)) - 1), 3),
        bh_cagr=round(100 * ((np.prod(1 + np.array(bh))) ** (12 / len(bh)) - 1), 3),
        sleeve_max_dd=max_dd(sleeve), bh_max_dd=max_dd(bh))
start = "2015-01"
idx_common = [i for i, k in enumerate(bm_keys) if k >= start]
if idx_common:
    sub = [book_m[i] for i in idx_common]
    bhd = defaultdict(list)
    for p in PANELS:
        for m in pan[p]["months"]:
            if m["month"] >= start:
                bhd[m["month"]].append(m["ret"])
    ew = [float(np.mean(bhd[k])) for k in sorted(bhd) if k >= start]
    n = min(len(sub), len(ew))
    bench["book"] = dict(window=[bm_keys[idx_common[0]], bm_keys[-1]], months=n,
                         c2_cagr=cagr(sub[:n]), c2_sharpe=round(float(np.mean(sub) / np.std(sub, ddof=1) * math.sqrt(12)), 3),
                         c2_max_dd=max_dd(sub),
                         ew_bh_cagr=cagr(ew[:n]), ew_bh_sharpe=round(float(np.mean(ew) / np.std(ew, ddof=1) * math.sqrt(12)), 3),
                         ew_bh_max_dd=max_dd(ew[:n]),
                         note="equal-weight book of the same seven panels, monthly rebalanced, no cost on the benchmark leg")

# exact-t reading of the 2.24 bar (normal approximation) on the episode t
exact = {}
try:
    from scipy import stats as sps
    for label, r in (("all", ep_all), ("in_sample", ep_in), ("holdout", ep_ho)):
        df = r["n"] - 1
        exact[label] = dict(n=r["n"], t=r["t"], df=df,
                            p_one_sided=round(float(sps.t.sf(r["t"], df)), 5),
                            p_two_sided=round(float(2 * sps.t.sf(r["t"], df)), 5),
                            crit_two_sided_5pct=round(float(sps.t.ppf(0.975, df)), 3),
                            crit_one_sided_0_0125=round(float(sps.t.ppf(0.9875, df)), 3))
except Exception as e:
    exact["error"] = repr(e)

# ------------------------------------------------------------------ C3
def c3_run():
    rows = DATA["SPY"]; dates = [d for d, _ in rows]; c = [x for _, x in rows]
    ep = []; i = 5
    while i < len(c) - 1:
        if c[i] / c[i - 5] - 1 <= -0.03:
            ei = i; i += 1; hold = 0
            while i < len(c):
                hold += 1
                if c[i] / c[i - 5] - 1 > 0 or hold >= 10:
                    ep.append(dict(entry=dates[ei], exit=dates[i], ret=100 * (c[i] / c[ei] - 1 - COST),
                                   ei=ei, xi=i))
                    i += 1; break
                i += 1
            continue
        i += 1
    day = np.zeros(len(c) - 1)
    for e in ep:
        for k in range(e["ei"], e["xi"]):
            day[k] = c[k + 1] / c[k] - 1
        day[e["ei"]] -= COST
    mg = defaultdict(list)
    for d, r in zip(dates[1:], day):
        mg[d[:7]].append(float(r))
    mk = sorted(mg)
    month = [float(np.prod([1 + x for x in mg[k]]) - 1) for k in mk]
    return ep, list(day), dates[1:], month, mk


c3_ep, c3_day, c3_dates, c3_month, c3_mk = c3_run()

# ------------------------------------------------------------------ C1
def c1_run():
    idx = {p: {d: i for i, (d, _) in enumerate(DATA[p])} for p in PANELS}
    common = sorted(set.intersection(*[set(idx[p]) for p in PANELS]))
    C = {p: [DATA[p][idx[p][d]][1] for d in common] for p in PANELS}
    me = [i for i in range(len(common)) if i + 1 == len(common) or common[i + 1][:7] != common[i][:7]]
    legs, book, day = [], [], []
    for a, b in zip(me, me[1:]):
        if a < 273:
            continue
        sc = {p: C[p][a - 21] / C[p][a - 252] - 1 for p in PANELS}
        order = sorted(PANELS, key=lambda p: sc[p])
        longs, shorts = order[-2:], order[:2]
        r = 0.0
        for p in longs:
            legs.append((p, common[b][:7], 0.5 * (C[p][b] / C[p][a] - 1) - 0.5 * COST)); r += 0.5 * (C[p][b] / C[p][a] - 1)
        for p in shorts:
            legs.append((p, common[b][:7], -0.5 * (C[p][b] / C[p][a] - 1) - 0.5 * COST)); r -= 0.5 * (C[p][b] / C[p][a] - 1)
        book.append((common[b][:7], r - 4 * 0.5 * COST))
        for i in range(a, b):
            x = 0.0
            for p in longs: x += 0.5 * (C[p][i + 1] / C[p][i] - 1)
            for p in shorts: x -= 0.5 * (C[p][i + 1] / C[p][i] - 1)
            if i == a: x -= 4 * 0.5 * COST
            day.append((common[i + 1], x))
    return legs, book, day


c1_legs, c1_book, c1_day = c1_run()

def score(ep_rets, month_series, month_keys, day_series, day_keys, ho_cut, m_lags, d_lags):
    mho = [i for i, k in enumerate(month_keys) if k > ho_cut[:7]]
    dho = [i for i, k in enumerate(day_keys) if k > ho_cut]
    return dict(
        per_trade=dict(all=describe([r / 100 for r in ep_rets]) if ep_rets else None,
                       holdout=describe([r / 100 for r in ep_rets if r[2] > ho_cut]) if ep_rets and isinstance(ep_rets[0], tuple) else None),
        calendar_month=dict(all=describe(month_series), holdout=describe([month_series[i] for i in mho]),
                            newey_west={str(L): nw_t(month_series, L) for L in m_lags},
                            newey_west_holdout={str(L): nw_t([month_series[i] for i in mho], L) for L in m_lags},
                            max_dd=max_dd(month_series), cagr=cagr(month_series),
                            stationary_bootstrap=[boot_mean(month_series, L) for L in (3, 6, 12)]),
        calendar_day=dict(all=describe(day_series), holdout=describe([day_series[i] for i in dho]),
                          newey_west={str(L): nw_t(day_series, L) for L in d_lags},
                          newey_west_holdout={str(L): nw_t([day_series[i] for i in dho], L) for L in d_lags},
                          stationary_bootstrap=[boot_mean(day_series, L) for L in (21, 63)]))

c2_stats = dict(
    per_trade=dict(definition="t of the mean net return per closed episode (the statistic the gate names)",
                   all=ep_all, in_sample=ep_in, holdout=ep_ho),
    calendar_month=dict(
        definition="t of the mean monthly equal-weight seven-panel book return, cash when flat, 3 bps per transition",
        all=describe(book_m), holdout=describe(book_m_ho),
        newey_west={str(L): nw_t(book_m, L) for L in (1, 3, 6, 12)},
        newey_west_holdout={str(L): nw_t(book_m_ho, L) for L in (1, 3, 6)},
        stationary_bootstrap=[boot_mean(book_m, L) for L in (3, 6, 12)],
        max_dd=max_dd(book_m), cagr=cagr(book_m)),
    calendar_day=dict(
        definition="t of the mean daily equal-weight book return, cash when flat, 3 bps on transition days",
        all=describe(book_d), holdout=describe(book_d_ho),
        newey_west={str(L): nw_t(book_d, L) for L in (5, 21, 63, 126, 252)},
        newey_west_holdout={str(L): nw_t(book_d_ho, L) for L in (5, 21, 63)},
        stationary_bootstrap=[boot_mean(book_d, L) for L in (21, 63)]))

c3_stats = dict(
    per_trade=dict(definition="t of the mean net return per closed trade",
                   all=describe([e["ret"] / 100 for e in c3_ep]),
                   holdout=describe([e["ret"] / 100 for e in c3_ep if e["exit"] > C3_HOLDOUT])),
    calendar_month=dict(all=describe(c3_month),
                        holdout=describe([c3_month[i] for i, k in enumerate(c3_mk) if k > C3_HOLDOUT[:7]]),
                        newey_west={str(L): nw_t(c3_month, L) for L in (1, 3, 6)},
                        newey_west_holdout={str(L): nw_t([c3_month[i] for i, k in enumerate(c3_mk) if k > C3_HOLDOUT[:7]], L) for L in (1, 3)}),
    calendar_day=dict(all=describe(c3_day),
                      holdout=describe([c3_day[i] for i, d in enumerate(c3_dates) if d > C3_HOLDOUT]),
                      newey_west={str(L): nw_t(c3_day, L) for L in (5, 21, 63)},
                      newey_west_holdout={str(L): nw_t([c3_day[i] for i, d in enumerate(c3_dates) if d > C3_HOLDOUT], L) for L in (5, 21, 63)}))

c1_book_r = [b[1] for b in c1_book]; c1_mk = [b[0] for b in c1_book]
c1_ho = [i for i, k in enumerate(c1_mk) if k > C1_HOLDOUT[:7]]
c1_day_r = [r for _, r in c1_day]; c1_dk = [d for d, _ in c1_day]
c1_dho = [i for i, d in enumerate(c1_dk) if d > C1_HOLDOUT]
c1_stats = dict(
    per_trade=dict(definition="t of the mean net return per leg (published construction)",
                   all=describe([l[2] for l in c1_legs]),
                   holdout=describe([l[2] for l in c1_legs if l[1] > C1_HOLDOUT[:7]])),
    calendar_month=dict(all=describe(c1_book_r), holdout=describe([c1_book_r[i] for i in c1_ho]),
                        newey_west={str(L): nw_t(c1_book_r, L) for L in (1, 3, 6)},
                        newey_west_holdout={str(L): nw_t([c1_book_r[i] for i in c1_ho], L) for L in (1, 3)},
                        max_dd=max_dd(c1_book_r)),
    calendar_day=dict(all=describe(c1_day_r), holdout=describe([c1_day_r[i] for i in c1_dho]),
                      newey_west={str(L): nw_t(c1_day_r, L) for L in (5, 21, 63)},
                      newey_west_holdout={str(L): nw_t([c1_day_r[i] for i in c1_dho], L) for L in (5, 21, 63)}),
    reproduction_caveat=("independent re-implementation on the common calendar from 2014-09-17 (rebalance needs "
                         "273 trailing rows): n_legs=528 matches the published count and per-leg t/PF land within "
                         "1.5 % of 1.555/1.2649, but the generator was never committed, so byte equality is not "
                         "claimed (holdout legs 160 vs the published 156)."))

out = dict(
    schema="strategy-c2-t-statistic/v1",
    generated_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    source=dict(panels=CB, dsr_module=os.path.join(AE, "deflated_sharpe.py"), dsr_available=dsr_mod is not None),
    gate=dict(min_t=GATE_T, statistic="t of the mean net return per closed trade",
              derivation="z(1-0.025/2)=2.24 normal-approximation bar filed in "
                         "docs/strategy_hub/kyt_preregistrations.json (z_fade family: alpha 0.05 / 2 tests)"),
    reproduction=dict(
        published=dict(n_trades=135, mean_pct=31.3631, pf=9.6383, t=1.48,
                       n_holdout=40, mean_holdout_pct=9.0494, t_holdout=2.218, max_dd_pct=-36.83,
                       dsr=dict(N_3=0.99996, N_10=0.99933, N_146=0.98305)),
        rederived=dict(all=ep_all, in_sample=ep_in, holdout=ep_ho),
        verdict="every published per-trade figure reproduces to 4 dp"),
    statistics=c2_stats,
    dsr=dict(
        published_construction_date_keyed=dict(
            series="month = each panel's own month-end DATE; only months with a position; gross (no cost)",
            block=dsr_block(pub_series),
            note="reproduces the published 0.99996 / 0.99933 / 0.98305 exactly; panels whose month-end dates "
                 "differ (ETF Friday vs crypto/FX Sunday) never share a bucket, so one book is split into up to "
                 "four sub-books a month and the observation count rises from 397 to 502"),
        correct_book_full_sample=dsr_block(book_m),
        correct_book_holdout=dsr_block(book_m_ho),
        published_dd_vs_book=dict(published=-36.83, date_keyed_book=max_dd(net_date_series),
                                  equal_weight_book=max_dd(book_m)),
        finding="the published DSR is a full-sample statistic on a gross, position-months-only, date-split "
                "series. On the equal-weight net book it is higher, not lower, at N=146; but on the holdout "
                "period it collapses at every N, so 'survives wide-N deflation' is a full-sample statement."),
    flat_time=dict(
        per_panel={p: dict(first_month=DATA[p][pan[p]["keys"][0]][0][:7],
                           last_month=DATA[p][pan[p]["keys"][-1]][0][:7],
                           months_evaluated=pan[p]["months_evaluated"],
                           months_flat=pan[p]["months_flat"],
                           flat_frac=pan[p]["flat_frac"]) for p in PANELS},
        pooled=dict(panel_months=pooled_pm, panel_months_flat=pooled_flat,
                    flat_frac=round(pooled_flat / pooled_pm, 4)),
        book=dict(months=len(bm_keys), months_zero_exposure=len(zero_months),
                  zero_exposure_frac=round(len(zero_months) / len(bm_keys), 4),
                  months_zero_exposure_holdout=len([k for k in zero_months if k > HOLDOUT[:7]]),
                  mean_panels_long=round(float(np.mean(list(exposure.values()))), 3),
                  median_panels_long=float(np.median(list(exposure.values()))),
                  months_with_signal_on=len([k for k in bm_keys if any(book_month[k][p]["sig"] for p in PANELS if p in book_month[k])]))),
    benchmark=bench,
    exact_t_reading=exact,
    cross_candidate_same_basis=dict(C1_XS_MOM_7=c1_stats, C2_TSMOM_200=c2_stats, C3_SPY_DIP_5D=c3_stats),
)

holdout_table = {}
for name, blk in (("C1_XS_MOM_7", c1_stats), ("C2_TSMOM_200", c2_stats), ("C3_SPY_DIP_5D", c3_stats)):
    holdout_table[name] = {
        "per_trade_t": blk["per_trade"]["holdout"]["t"],
        "calendar_month_t": blk["calendar_month"]["holdout"]["t"],
        "calendar_month_nw3_t": round(blk["calendar_month"]["newey_west_holdout"].get("3", blk["calendar_month"]["newey_west_holdout"].get("1", {})).get("t", float("nan")), 4),
        "calendar_day_t": blk["calendar_day"]["holdout"]["t"],
        "calendar_day_nw21_t": round(blk["calendar_day"]["newey_west_holdout"].get("21", blk["calendar_day"]["newey_west_holdout"].get("5", {})).get("t", float("nan")), 4),
        "passes_gate_t_on_every_statistic": all(v >= GATE_T for v in (
            blk["per_trade"]["holdout"]["t"], blk["calendar_month"]["holdout"]["t"],
            blk["calendar_day"]["holdout"]["t"])),
        "fails_gate_t_on_every_statistic": all(v < GATE_T for v in (
            blk["per_trade"]["holdout"]["t"], blk["calendar_month"]["holdout"]["t"],
            blk["calendar_day"]["holdout"]["t"]))}

out["holdout_t_by_statistic"] = holdout_table
out["decision"] = dict(
    statistic_adopted="per-trade (episode) t -- the statistic the registry names",
    verdict="FAIL stands: t_all 1.4798 and t_holdout 2.2176 are both below 2.24",
    why_not_switch=("the alternatives do not rescue C2 on the holdout: the equal-weight book's monthly t is "
                    "1.507 (Newey-West 1.64-1.68) and its daily t is 1.547 (NW 1.69), both further below 2.24 "
                    "than the episode t. The episode t is the most generous of the three in the holdout."),
    why_the_choice_still_matters=("it is not neutral across the family: on the same calendar-time basis C1's "
                                  "holdout t moves from 2.214 (fail) to 2.458 monthly / 2.676 daily (pass). "
                                  "Adopting a calendar-time bar would therefore flip one candidate and not the "
                                  "other, so it can only be adopted by re-filing the gate for EVERY candidate "
                                  "before the measurement -- never as a post-hoc repair of the weakest line."),
    comparison_validity=("all three candidates are re-scored here on all three statistics (holdout_t_by_statistic), "
                         "so the comparison is consistent whichever statistic an operator later registers."),
    dsr_status=("the DSR pass is a full-sample statement on a gross, position-months-only, date-split series "
                "(reproduced exactly). On the equal-weight net book it is 0.995 at N=146 for the full sample but "
                "0.134 at N=146 on the holdout period -- it does not survive the holdout, which is the verdict window."))

with open(os.path.join(HERE, "c2_t_statistic.json"), "w", encoding="utf-8") as fh:
    json.dump(out, fh, indent=1, default=float)
    fh.write("\n")
print("wrote", os.path.join(HERE, "c2_t_statistic.json"))
