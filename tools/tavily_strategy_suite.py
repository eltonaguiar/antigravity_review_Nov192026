#!/usr/bin/env python3
"""Tavily-derived strategy suite: cost-aware short-horizon tests.

Sources that motivated the candidate families (retrieved 2026-12-01):
- LSTM/sequence models for short-horizon prediction (preprint; weak evidence)
- Mean reversion / momentum ETFs (vendor backtests; need independent validation)
- Intraday transaction-cost evidence (arXiv/NY Fed; costs dominate)

This is a falsification harness, not a promise of returns. Every signal is
computed from information available at the bar close and applied to the NEXT
bar. Costs are charged on turnover. A PASS is deliberately hard.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as sps
from sklearn.ensemble import HistGradientBoostingClassifier

ROOT = Path(__file__).resolve().parents[1]
DAILY = ROOT / "data" / "research_cache"
K5 = ROOT / "data" / "cache" / "binance_flow" / "klines5m"
OUT = ROOT / "reports" / "tavily_strategy_suite_2026-12-01.json"
MD = ROOT / "reports" / "tavily_strategy_suite_2026-12-01.md"

CRYPTO = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "DOGEUSDT", "XRPUSDT"]
ETFS = ["SPY", "QQQ", "IWM", "SMH", "XLK", "XLV", "XLE", "XLF", "GLD", "TLT"]
COST_CRYPTO_BPS = 10
COST_DAILY_BPS = 10
BARS_YEAR_5M = 365 * 24 * 12


def safe(sym: str) -> str:
    return sym.replace("=", "_").replace("-", "_").replace("^", "")


def read_daily(sym: str) -> pd.Series | None:
    p = DAILY / f"{safe(sym)}.csv"
    if not p.exists():
        return None
    try:
        d = pd.read_csv(p, index_col=0, parse_dates=True)
        if "close" not in d.columns or len(d) < 250:
            return None
        return d["close"].astype(float).dropna().sort_index()
    except Exception:
        return None


def daily_panel() -> pd.DataFrame:
    series = {s: read_daily(s) for s in ETFS}
    series = {k: v for k, v in series.items() if v is not None}
    if len(series) < 4:
        return pd.DataFrame()
    return pd.DataFrame(series).sort_index().dropna(how="all")


def load_5m(sym: str) -> pd.DataFrame | None:
    files = sorted((K5 / sym).glob("*.csv"))
    if not files:
        return None
    frames = []
    for f in files:
        try:
            d = pd.read_csv(f, usecols=["open_time", "open", "high", "low", "close", "volume"])
            d["ts"] = pd.to_datetime(d["open_time"], unit="ms", utc=True)
            frames.append(d[["ts", "open", "high", "low", "close", "volume"]])
        except Exception:
            continue
    if not frames:
        return None
    d = pd.concat(frames, ignore_index=True).drop_duplicates("ts").sort_values("ts")
    d = d.set_index("ts").astype(float)
    d = d[(d["close"] > 0) & d["close"].notna()]
    return d


def crypto_panels() -> tuple[dict[str, pd.DataFrame], pd.DataFrame]:
    frames = {s: load_5m(s) for s in CRYPTO}
    frames = {k: v for k, v in frames.items() if v is not None}
    close = pd.DataFrame({k: v["close"] for k, v in frames.items()}).sort_index()
    close = close.dropna(how="all")
    return frames, close


def rsi(px: pd.Series, n: int = 14) -> pd.Series:
    delta = px.diff()
    up = delta.clip(lower=0).rolling(n).mean()
    down = (-delta.clip(upper=0)).rolling(n).mean()
    rs = up / down.replace(0, np.nan)
    return 100 - 100 / (1 + rs)


def daily_positions(px: pd.DataFrame, kind: str) -> pd.DataFrame:
    """Cross-sectional daily weights, applied by evaluate() with shift(1)."""
    n = len(px)
    w = pd.DataFrame(0.0, index=px.index, columns=px.columns)
    if kind == "mr3":
        score = -px.pct_change(3, fill_method=None)
        hold = 5
    elif kind == "mom20":
        score = px.pct_change(20, fill_method=None)
        hold = 5
    elif kind == "trend_mr":
        score = -px.pct_change(3, fill_method=None)
        spy = read_daily("SPY")
        if spy is None:
            return w
        trend = spy.reindex(px.index).ffill() > spy.reindex(px.index).ffill().rolling(200).mean()
        score = score.where(trend, np.nan)
        hold = 5
    elif kind == "mom_rev":
        score = 0.5 * px.pct_change(20, fill_method=None) + 0.5 * (-px.pct_change(3, fill_method=None))
        hold = 5
    else:
        return w
    for i in range(25, n):
        if i % hold:
            continue
        row = score.iloc[i].dropna()
        if len(row) < 3:
            continue
        sel = row.nlargest(max(2, len(row) // 3)).index
        w.loc[px.index[i], sel] = 1.0 / len(sel)
    return w


def state_positions(px: pd.DataFrame, enter: pd.DataFrame, exit_: pd.DataFrame, hold: int, weight: float) -> pd.DataFrame:
    """Long-only state machine; one position per symbol, equal fixed weight."""
    out = pd.DataFrame(0.0, index=px.index, columns=px.columns)
    for c in px.columns:
        state = 0.0
        age = 0
        for i in range(len(px)):
            if state == 0 and bool(enter[c].iloc[i]):
                state = weight
                age = 0
            elif state > 0:
                age += 1
                if age >= hold or bool(exit_[c].iloc[i]):
                    state = 0.0
            out.iloc[i, out.columns.get_loc(c)] = state
    return out


def crypto_mean_reversion(px: pd.DataFrame) -> pd.DataFrame:
    ret = px.pct_change(fill_method=None)
    sig = px.pct_change(12, fill_method=None)  # 1-hour return
    z = (sig - sig.rolling(288).mean()) / sig.rolling(288).std().replace(0, np.nan)
    enter = z < -1.0
    exit_ = z >= 0.0
    return state_positions(px, enter, exit_, 24, 1.0 / len(px.columns))


def crypto_breakout(px: pd.DataFrame) -> pd.DataFrame:
    hi = px.rolling(24).max().shift(1)
    lo = px.rolling(6).min().shift(1)
    enter = px > hi
    exit_ = px < lo
    return state_positions(px, enter, exit_, 24, 1.0 / len(px.columns))


def crypto_xs_momentum(px: pd.DataFrame, hold: int = 24) -> pd.DataFrame:
    score = px.pct_change(12, fill_method=None)
    w = pd.DataFrame(0.0, index=px.index, columns=px.columns)
    for i in range(300, len(px)):
        if i % hold:
            continue
        row = score.iloc[i].dropna()
        if len(row) < 2:
            continue
        sel = row.nlargest(2).index
        w.loc[px.index[i], sel] = 1.0 / 2.0
    return w


def crypto_ml(frames: dict[str, pd.DataFrame], hold: int = 24, threshold: float = 0.55) -> pd.DataFrame:
    """Per-symbol non-overlapping HGB direction model; train only before split."""
    positions = []
    for sym, d in frames.items():
        px = d["close"]
        ret1 = px.pct_change(fill_method=None)
        feat = pd.DataFrame(index=d.index)
        feat["r1"] = ret1
        feat["r3"] = px.pct_change(3, fill_method=None)
        feat["r12"] = px.pct_change(12, fill_method=None)
        feat["r24"] = px.pct_change(24, fill_method=None)
        feat["vol24"] = ret1.rolling(24).std()
        feat["rsi14"] = rsi(px, 14) / 100.0
        feat["volz"] = d["volume"] / d["volume"].rolling(288).mean() - 1.0
        feat["range"] = (d["high"] - d["low"]) / px
        label = (px.shift(-hold) / px - 1.0) > 0.0
        data = pd.concat([feat, label.rename("label")], axis=1).dropna()
        if len(data) < 5000:
            positions.append(pd.Series(0.0, index=px.index, name=sym))
            continue
        split = int(len(data) * 0.7)
        purge = hold
        train = data.iloc[: max(0, split - purge)]
        test = data.iloc[split:]
        if len(train) < 1000 or len(test) < 500:
            positions.append(pd.Series(0.0, index=px.index, name=sym))
            continue
        cols = [c for c in feat.columns]
        model = HistGradientBoostingClassifier(
            max_iter=80, max_depth=3, learning_rate=0.06,
            min_samples_leaf=40, random_state=7,
        )
        model.fit(train[cols].to_numpy(), train["label"].to_numpy())
        prob = pd.Series(model.predict_proba(test[cols].to_numpy())[:, 1], index=test.index)
        pos = pd.Series(0.0, index=px.index)
        # non-overlapping entries, hold `hold` bars
        idxs = list(range(0, len(test) - hold, hold))
        for j in idxs:
            t = test.index[j]
            if prob.iloc[j] >= threshold:
                loc = px.index.get_loc(t)
                pos.iloc[loc + 1: min(len(pos), loc + 1 + hold)] = 1.0 / len(frames)
        positions.append(pos.rename(sym))
    out = pd.concat(positions, axis=1).sort_index().fillna(0.0)
    return out


def block_ci(x, block: int, n: int = 1000, seed: int = 11):
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    if len(x) < 30:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(seed)
    nb = int(math.ceil(len(x) / block))
    out = np.empty(n)
    for j in range(n):
        starts = rng.integers(0, len(x), nb)
        idx = np.concatenate([(np.arange(s, s + block) % len(x)) for s in starts])[:len(x)]
        out[j] = np.mean(x[idx])
    return float(np.percentile(out, 2.5)), float(np.percentile(out, 97.5))


def dsr_prob(x, sr0: float):
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    n = len(x)
    if n < 30 or np.std(x, ddof=1) == 0:
        return 0.0
    sr = np.mean(x) / np.std(x, ddof=1)
    skew = sps.skew(x, bias=False)
    kurt = sps.kurtosis(x, bias=False) + 3.0
    denom = max(1e-9, 1.0 - skew * sr + (kurt - 1.0) / 4.0 * sr * sr)
    z = (sr - sr0) * math.sqrt(max(1, n - 1)) / math.sqrt(denom)
    return float(sps.norm.cdf(z))


def evaluate(gross: pd.Series, cost: pd.Series, bench: pd.Series, label: str,
             asset: str, cost_bps: int, ann: int, purge: int,
             n_trials: int = 8) -> dict:
    net = (gross - cost).dropna()
    if len(net) < 100:
        return {"id": label, "asset": asset, "status": "NOT_RUN", "reason": "too few returns"}
    split = int(len(net) * 0.7)
    oos = net.iloc[split + purge:].dropna()
    if len(oos) < 40:
        return {"id": label, "asset": asset, "status": "NOT_RUN", "reason": "too few OOS returns"}
    net2 = (gross - 2.0 * cost).dropna().iloc[split + purge:]
    ci = block_ci(oos.to_numpy(), block=max(1, ann // 365) if asset == "Crypto" else 10, n=1000)
    ci2 = block_ci(net2.to_numpy(), block=max(1, ann // 365) if asset == "Crypto" else 10, n=1000)
    half1 = net.iloc[: split // 2].mean()
    half2 = net.iloc[split // 2: split].mean()
    b = bench.reindex(net.index).pct_change(fill_method=None)
    excess = (net - b).dropna()
    sr0 = math.sqrt(2.0 * math.log(max(2, n_trials))) / math.sqrt(max(1, len(net)))
    d = dsr_prob(net.to_numpy(), sr0)
    std = float(net.std(ddof=1))
    sharpe = float(net.mean() / std * math.sqrt(ann)) if std > 0 else 0.0
    eq = (1.0 + net).cumprod()
    mdd = float((eq / eq.cummax() - 1).min())
    m_bps = float(oos.mean() * 1e4)
    c1 = float(ci[0] * 1e4)
    c2 = float(ci2[0] * 1e4)
    gates = {
        "oos_mean": bool(m_bps > 0),
        "ci_lb": bool(c1 > 0),
        "ci_lb_2x": bool(c2 > 0),
        "both_halves": bool(half1 > 0 and half2 > 0),
        "dsr": bool(d >= 0.95),
    }
    status = "PASS" if all(gates.values()) else ("CANDIDATE" if m_bps > 0 and c1 > 0 else "KILL")
    return {
        "id": label, "asset": asset, "status": status,
        "n_bars": int(len(net)), "n_oos": int(len(oos)),
        "oos_mean_bps": round(m_bps, 4), "ci_lb_bps": round(c1, 4),
        "ci_lb_2x_bps": round(c2, 4),
        "half1_bps": round(float(half1 * 1e4), 4),
        "half2_bps": round(float(half2 * 1e4), 4),
        "excess_bps": round(float(excess.mean() * 1e4), 4),
        "sharpe_ann": round(sharpe, 3), "max_drawdown": round(mdd, 4),
        "dsr": round(d, 4), "cost_bps": int(cost_bps),
        "gates": gates,
    }


def simple_returns(w: pd.DataFrame, px: pd.DataFrame, cost_bps: float):
    w = w.reindex(px.index).fillna(0.0)
    ret = px.pct_change(fill_method=None)
    gross = (w.shift(1) * ret).sum(axis=1)
    turnover = w.diff().abs().sum(axis=1)
    cost = turnover * cost_bps / 1e4
    return gross, cost, turnover


def main() -> int:
    rows = []
    # Daily ETF control strategies
    dpx = daily_panel()
    if not dpx.empty:
        spy = dpx["SPY"] if "SPY" in dpx.columns else dpx.mean(axis=1)
        for kind in ("mr3", "mom20", "trend_mr", "mom_rev"):
            w = daily_positions(dpx, kind)
            if float(w.abs().sum().sum()) == 0:
                continue
            gross, cost, turnover = simple_returns(w, dpx, COST_DAILY_BPS)
            r = evaluate(gross, cost, spy, f"ETF-{kind}", "ETF", COST_DAILY_BPS, 252, 5)
            r["turnover"] = round(float(turnover.sum()), 1)
            rows.append(r)
    # Crypto 5m strategies
    frames, cpx = crypto_panels()
    if not cpx.empty:
        bench = cpx.pct_change(fill_method=None).mean(axis=1)
        strategies = {
            "Crypto-mr1h": crypto_mean_reversion(cpx),
            "Crypto-breakout1h": crypto_breakout(cpx),
            "Crypto-xs-mom1h": crypto_xs_momentum(cpx),
            "Crypto-ml24": crypto_ml(frames),
        }
        for label, w in strategies.items():
            if float(w.abs().sum().sum()) == 0:
                rows.append({"id": label, "asset": "Crypto", "status": "NOT_RUN", "reason": "no positions"})
                continue
            gross, cost, turnover = simple_returns(w, cpx, COST_CRYPTO_BPS)
            r = evaluate(gross, cost, bench, label, "Crypto", COST_CRYPTO_BPS, BARS_YEAR_5M, 24)
            r["turnover"] = round(float(turnover.sum()), 1)
            rows.append(r)
    out = {
        "generated_at": pd.Timestamp.utcnow().isoformat(),
        "sources": [
            "https://easychair.org/publications/preprint/83nt/open",
            "https://cs229.stanford.edu/proj2019spr/report/28.pdf",
            "https://ar5iv.labs.arxiv.org/html/1005.3535",
            "https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr917.pdf",
            "https://finlab.finance/en/blog/us-mean-reversion-strategy",
            "https://www.quantifiedstrategies.com/best-etf-for-mean-reversion-strategies-we-ran-6000-backtests-across-75-etfs",
        ],
        "protocol": "signals at close -> next-bar returns; chronological 70/30 OOS with purge; costs on turnover; 2x-cost and block-bootstrap gates; DSR",
        "rows": rows,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    lines = ["# Tavily strategy suite — 2026-12-01", "",
             "Signals at bar close, applied to the next bar. Costs charged on turnover. "
             "`PASS` requires OOS mean > 0, bootstrap lower bound > 0, 2x-cost lower bound > 0, "
             "both chronological halves > 0, and DSR >= 0.95.", "",
             "| id | asset | status | OOS bps | CI-LB | 2x CI-LB | halves | Sharpe | MDD | cost |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(
            f"| {r.get('id')} | {r.get('asset')} | **{r.get('status')}** | "
            f"{r.get('oos_mean_bps')} | {r.get('ci_lb_bps')} | {r.get('ci_lb_2x_bps')} | "
            f"{r.get('half1_bps')}/{r.get('half2_bps')} | {r.get('sharpe_ann')} | "
            f"{r.get('max_drawdown')} | {r.get('cost_bps')} |"
        )
    lines += ["", "No row is a live pick. A KILL is a tested null, not a suggestion.", ""]
    MD.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {OUT} and {MD}; rows={len(rows)}")
    for r in rows:
        print(r.get("id"), r.get("status"), "OOS", r.get("oos_mean_bps"), "CI", r.get("ci_lb_bps"),
              "2x", r.get("ci_lb_2x_bps"), "SR", r.get("sharpe_ann"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
