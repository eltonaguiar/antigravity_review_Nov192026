"""
Corrected validation toolkit (Koda-Trader, 2026-12-13).

Supersedes the third-party scripts: fixes the yfinance 'Adj Close' crash,
removes the cold-start bias, and separates the two things that tool conflated.

KEY FACTS THIS ENCODES (measured, see research/livelab.md):
 1. Sharpe is scale-invariant. Scaling a position by a constant vol-target
    multiplier k multiplies returns by exactly k, leaving Sharpe unchanged.
    So a "sweep over target vol" reports ONE number N times unless the
    leverage cap binds. Vol targeting changes leverage and drawdown, not
    risk-adjusted return. Compare scaled-vs-unscaled, never target-vs-target.
 2. Indicators must be warmed on full history and THEN sliced. Computing an
    EMA/vol on the out-of-sample slice only reboots it cold: measured swing
    of 0.64 Sharpe on Natural Gas (0.02 cold -> -0.62 warm).
 3. DSR is calibrated and trustworthy: on pure noise, 0% of 20 seeds reach
    0.95; on real edge it needs ~0.10%/day (~25%/yr) excess to pass 80% of
    the time with 100 trials.
 4. PBO alone is NOT a gate: on pure noise it passes (<0.50) in 55% of seeds.
    PBO ~0.5 IS the null. Report it, never gate on it by itself.
"""
import numpy as np
import pandas as pd
from scipy.stats import norm, skew, kurtosis
from itertools import combinations


def fetch_closes(tickers, start, end):
    """tickers: {name: yf_symbol}. Returns aligned close DataFrame."""
    import yfinance as yf
    raw = yf.download(list(tickers.values()), start=start, end=end,
                      auto_adjust=True, progress=False)["Close"]
    inv = {v: k for k, v in tickers.items()}
    return raw.rename(columns=inv).ffill().dropna()


def sharpe(r, periods=252):
    r = pd.Series(r).dropna()
    s = r.std()
    return float("nan") if s == 0 or np.isnan(s) else float(np.sqrt(periods) * r.mean() / s)


def build_positions(prices, lookback=100, vol_span=30, vol_target=None,
                    max_lev=2.5, signal_close_only=True):
    """Warm indicators on the FULL series. Caller slices afterwards."""
    dr = prices.pct_change().fillna(0.0)
    ma = prices.ewm(span=lookback, adjust=False).mean()
    sig = pd.Series(np.where(prices > ma, 1.0, -1.0), index=prices.index)
    sig = sig.shift(1).fillna(0.0)
    if vol_target is None:
        return dr, sig
    rv = dr.ewm(span=vol_span, adjust=False).std() * np.sqrt(252.0)
    rv = rv.replace(0, np.nan).ffill()
    pos = (sig * (vol_target / rv)).clip(-max_lev, max_lev)
    return dr, pos

def net_returns(dr, pos, cost_per_side=0.0006):
    turnover = pos.diff().abs().fillna(0.0)
    return (pos * dr) - (turnover * cost_per_side)


def deflated_sharpe(returns, all_trial_sharpes, periods=252):
    """Bailey/Lopez de Prado DSR. Calibrated: 0% false pass on pure noise."""
    r = pd.Series(returns).dropna()
    T = len(r)
    if T < 3 or len(all_trial_sharpes) < 2:
        return float("nan")
    sr = (r.mean() / r.std(ddof=1)) * np.sqrt(periods)
    g3, g4 = skew(r), kurtosis(r, fisher=False)
    n = len(all_trial_sharpes)
    var_sr = np.var(all_trial_sharpes, ddof=1)
    em = 0.5772156649
    e_max = ((1 - em) * norm.ppf(1 - 1.0 / n) + em * norm.ppf(1 - 1.0 / (n * np.e))) * np.sqrt(var_sr)
    se = np.sqrt(max((1 - g3 * (sr / np.sqrt(periods)) + ((g4 - 1) / 4) * (sr ** 2 / periods)) / (T - 1), 1e-12))
    return float(norm.cdf((sr - e_max) / (se * np.sqrt(periods))))


def pbo(returns_df, n_splits=6, k_test=2, embargo_frac=0.01):
    """Combinatorial PBO with an embargo gap. DIAGNOSTIC ONLY — ~0.5 on pure noise.

    embargo_frac: fraction of the sample dropped from training adjacent to each
    test chunk. Purge is moot for 1-day labels (no overlap) but embargo matters
    because volatility clusters: training right up to a test edge leaks regime.
    """
    m = returns_df
    T = len(m); cs = T // n_splits
    emb = max(1, int(T * embargo_frac))
    chunks = [list(range(i * cs, (i + 1) * cs)) for i in range(n_splits)]
    ranks = []
    for test_idx in combinations(range(n_splits), k_test):
        test_rows = [r for c in test_idx for r in chunks[c]]
        lo, hi = (min(test_rows) - emb), (max(test_rows) + emb)
        train_rows = [i for i in range(T) if i < lo or i > hi]
        if len(train_rows) < 20:
            continue
        isd, oos = m.iloc[train_rows], m.iloc[test_rows]
        isr = (isd.mean() / isd.std()) * np.sqrt(252)
        osr = (oos.mean() / oos.std()) * np.sqrt(252)
        ranks.append(osr.rank(pct=True)[isr.idxmax()])
    return float(np.mean(np.array(ranks) < 0.50))


def scaled_vs_unscaled(prices, oos_start, vol_target=0.15, **kw):
    """The only comparison that can move Sharp."""
    dr, base = build_positions(prices, **kw)
    _, scaled = build_positions(prices, vol_target=vol_target, **kw)
    m = prices.index >= pd.Timestamp(oos_start)
    return {
        "base": sharpe(net_returns(dr, base)[m]),
        "scaled": sharpe(net_returns(dr, scaled)[m]),
        "leverage_used": float(scaled[m].abs().median()),
    }


if __name__ == "__main__":
    C = {"Gold": "GC=F", "Crude": "CL=F", "Copper": "HG=F", "Corn": "ZC=F", "NatGas": "NG=F"}
    d = fetch_closes(C, "2010-01-01", "2026-12-13")
    print(f"{'asset':10s} {'base':>7s} {'scaled':>7s} {'med lev':>8s}")
    wins = 0
    for a in d.columns:
        r = scaled_vs_unscaled(d[a], "2015-01-01")
        wins += r["scaled"] > r["base"]
        print(f"{a:10s} {r['base']:7.2f} {r['scaled']:7.2f} {r['leverage_used']:8.2f}")
    print(f"scaled beats base in {wins}/{len(d.columns)}")
