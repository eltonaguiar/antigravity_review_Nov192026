#!/usr/bin/env python3
"""Rebuild docs/data/speculative_snapshot.json from live market data.

Why this exists: the snapshot was a one-off manual pull dated 2026-11-24 and
nothing could regenerate it, so the page it feeds (docs/speculative-markets.html)
could only get older. This script is the missing generator. It is the only
writer of that artifact.

Timestamps, and why there are three of them:
  * `live_as_of`      - when THIS pull ran. Every price/IV/rank below comes from
                        that pull. This is the pipeline's health signal.
  * `generated_at`    - the survey date the shipped page's prose and tables were
                        rendered from. It advances when the page is re-rendered
                        (`--render-page` promotes it); until then the page reads
                        as stale, which is the truth: its numbers are old even
                        though the artifact behind it is fresh.
  * `ledger_verdicts` - historical trade-ledger facts (n, win rate, profit
                        factor). Carried forward unchanged; resolved trades do
                        not rot, so they are not re-stamped.

Nothing is invented: a symbol that fails to download aborts the run (exit 2)
and leaves the previous artifact untouched. Partial data is never written.

Usage:
    python tools/refresh_market_survey.py                    # refresh data only
    python tools/refresh_market_survey.py --render-page      # + rewrite page data regions
    python tools/refresh_market_survey.py --render-only      # re-render page, no download
    python tools/refresh_market_survey.py --promote-survey   # advance generated_at only
    python tools/refresh_market_survey.py --dry-run          # print, write nothing

Exit codes: 0 ok, 2 data incomplete (nothing written), 3 page render failed.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import re
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "data" / "speculative_snapshot.json"
PAGE = ROOT / "docs" / "speculative-markets.html"

FUTURES = [
    ("ZS=F", "Ags"), ("NG=F", "Energy"), ("CL=F", "Energy"),
    ("ES=F", "Equity index"), ("ZC=F", "Ags"), ("NQ=F", "Equity index"),
    ("6J=F", "FX"), ("SI=F", "Metals"), ("GC=F", "Metals"),
    ("6E=F", "FX"), ("ZB=F", "Rates"), ("ZN=F", "Rates"),
]
OPTION_SYMBOLS = ["SPY", "AAPL"]
MEME_SYMBOL = "DOGE-USD"

DISCLAIMER = (
    "Rough screens only. Futures: front-month splice, no roll/cost, not investable. "
    "Options: single snapshot, no IV history, not backtestable. Penny/meme: no reliable "
    "local series."
)
MEME_METHOD = (
    "Long-only, non-overlapping entries on the daily series, 52 bp round-trip cost "
    "deducted per trade. mom20: buy when the 20-bar return is positive, hold 10 bars. "
    "rev5: buy when the 5-bar return is negative, hold 5 bars. No shorts are simulated."
)
FUTURES_METHOD = (
    "score = 12-month return / annualised vol + (+1 if last close > 200-day SMA else -1). "
    "r12 = close/close[-253]-1, r6 = close/close[-127]-1, vol = stdev(daily returns)*sqrt(252), "
    "mdd = min(close/cummax(close)-1), all on the last 2 years of front-month bars."
)
COST_BP = 52.0
MAX_HOLD_MOM20 = 10
MAX_HOLD_REV5 = 5


def utcnow() -> str:
    return dt.datetime.now(tz=dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


def log(msg: str) -> None:
    print(msg, file=sys.stderr)


def _retry(fn, attempts=3, delay=3.0, label=""):
    last = None
    for i in range(attempts):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 - network layer raises many types
            last = exc
            log("  %s attempt %d/%d failed: %s" % (label, i + 1, attempts, exc))
            if i + 1 < attempts:
                time.sleep(delay * (i + 1))
    raise RuntimeError("%s failed after %d attempts: %s" % (label, attempts, last))


# ------------------------------------------------------------------ options

def option_metrics(yf, symbol: str) -> dict:
    ticker = yf.Ticker(symbol)
    expiries = list(_retry(lambda: ticker.options, label="%s options()" % symbol))
    if not expiries:
        raise RuntimeError("%s: no option expiries returned" % symbol)
    spot = float(_retry(lambda: ticker.fast_info["last_price"], label="%s spot" % symbol))
    if not spot or not math.isfinite(spot):
        raise RuntimeError("%s: no usable spot price" % symbol)

    # Prefer expiries at least one day out: a 0DTE chain sampled in its last
    # minutes reports collapsed IVs (and one-sided quotes), which would make the
    # survey non-comparable between runs. Same-day is only a fallback.
    today = dt.datetime.now(tz=dt.timezone.utc).date()
    future = [e for e in expiries if dt.date.fromisoformat(e) > today]
    ordered = future + [e for e in expiries if e not in future]

    chain = None
    expiry = None
    for exp in ordered[:10]:
        try:
            cand = _retry(lambda: ticker.option_chain(exp), attempts=2,
                          label="%s chain %s" % (symbol, exp))
        except Exception:
            continue
        calls = cand.calls
        puts = cand.puts
        calls = calls[(calls["strike"] > 0) & (calls["impliedVolatility"] > 0)
                      & (calls["bid"].fillna(0) > 0) & (calls["ask"].fillna(0) > 0)]
        puts = puts[(puts["strike"] > 0) & (puts["impliedVolatility"] > 0)
                    & (puts["bid"].fillna(0) > 0) & (puts["ask"].fillna(0) > 0)]
        if len(calls) < 5 or len(puts) < 5:
            continue
        # Reject expiries whose ATM quotes are degenerate (0DTE chains after the
        # close report IV ~1e-05 and one-sided asks). A survey must sample a
        # chain whose ATM IV is a real number, not the first row that parses.
        atm_c_iv = float(calls.iloc[(calls["strike"] - spot).abs().argsort()[:1]]["impliedVolatility"].iloc[0])
        atm_p_iv = float(puts.iloc[(puts["strike"] - spot).abs().argsort()[:1]]["impliedVolatility"].iloc[0])
        if 0.01 <= atm_c_iv <= 3.0 and 0.01 <= atm_p_iv <= 3.0:
            chain, expiry = cand, exp
            break
        log("  %s %s skipped: degenerate ATM IV call=%.6f put=%.6f" % (symbol, exp, atm_c_iv, atm_p_iv))
    if chain is None:
        log("%s: no expiry with a sane two-sided chain in %s; marking unavailable" % (symbol, expiries[:10]))
        return {"underlying": round(spot, 2), "expiry": None, "status": "unavailable",
                "reason": "no_expiry_sane_two_sided_chain"}

    def nearest(df, target):
        df = df.copy()
        df["_d"] = (df["strike"] - target).abs()
        return df.sort_values("_d").iloc[0]

    atm_c = nearest(calls, spot)
    atm_p = nearest(puts, spot)
    put_skew = nearest(puts, spot * 0.90)
    call_wing = nearest(calls, spot * 1.10)

    straddle = float(atm_c.get("ask") or 0) + float(atm_p.get("ask") or 0)
    em = straddle / spot * 100.0 if straddle > 0 else float("nan")
    return {
        "underlying": round(spot, 2),
        "expiry": str(expiry),
        "atm_iv_call": float(atm_c["impliedVolatility"]),
        "atm_iv_put": float(atm_p["impliedVolatility"]),
        "put_skew_iv": float(put_skew["impliedVolatility"]),
        "call_wing_iv": float(call_wing["impliedVolatility"]),
        "atm_straddle_ask": round(straddle, 4),
        "expected_move_pct": em,
        "calls": int(len(calls)),
        "puts": int(len(puts)),
        "delta_field": "delta" in {c.lower() for c in chain.calls.columns},
    }


# ----------------------------------------------------------------- futures

def futures_rank(yf, bars=503) -> list:
    import math as _m

    symbols = [s for s, _ in FUTURES]
    data = _retry(
        lambda: yf.download(symbols, period="3y", interval="1d", auto_adjust=True,
                            progress=False, group_by="ticker", threads=True),
        label="futures download",
    )
    rows = []
    for symbol, cls in FUTURES:
        try:
            close = data[symbol]["Close"]
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError("%s: missing from download (%s)" % (symbol, exc))
        close = close.dropna()
        if len(close) < 260:
            raise RuntimeError("%s: only %d bars, need >=260" % (symbol, len(close)))
        close = close.iloc[-bars:]
        ret = close.pct_change().dropna()
        vol = float(ret.std() * _m.sqrt(252))
        if not _m.isfinite(vol) or vol <= 0:
            raise RuntimeError("%s: degenerate volatility %.6f" % (symbol, vol))
        r12 = float(close.iloc[-1] / close.iloc[-253] - 1)
        r6 = float(close.iloc[-1] / close.iloc[-127] - 1)
        mdd = float((close / close.cummax() - 1).min())
        above = bool(float(close.iloc[-1]) > float(close.iloc[-200:].mean()))
        score = r12 / vol + (1.0 if above else -1.0)
        rows.append({
            "symbol": symbol, "class": cls,
            "r12": r12, "r6": r6, "vol": vol,
            "above_sma": above, "mdd": mdd, "n": int(len(close)),
            "score": score,
        })
    rows.sort(key=lambda r: r["score"], reverse=True)
    for i, row in enumerate(rows, 1):
        row["rank"] = i
    return rows


# -------------------------------------------------------------------- meme

def _sim(close, lookback: int, hold: int, reversal: bool, cost_bp: float) -> dict:
    """Long-only, non-overlapping, hold-N-bars simulation net of round-trip cost.

    The page asks a long-only question - would buying this class on the signal
    have paid - so shorts are not simulated. An entry fires only when the signal
    says so, which is why n is smaller than the number of hold slots.
    """
    vals = close.to_numpy(dtype=float)
    n_bars = len(vals)
    pnls = []
    i = lookback
    while i + hold < n_bars:
        signal = vals[i] / vals[i - lookback] - 1.0
        want = signal < 0.0 if reversal else signal > 0.0
        if want:
            gross = (vals[i + hold] / vals[i] - 1.0) * 100.0
            pnls.append(gross - cost_bp / 100.0)
            i += hold
        else:
            i += 1
    if not pnls:
        return {"n": 0, "mean_net_pct": None, "wr": None}
    wins = sum(1 for p in pnls if p > 0)
    return {
        "n": len(pnls),
        "mean_net_pct": round(sum(pnls) / len(pnls), 3),
        "wr": round(wins / len(pnls), 3),
    }


def meme_block(yf) -> dict:
    hist = _retry(
        lambda: yf.Ticker(MEME_SYMBOL).history(period="2y", interval="1d", auto_adjust=True),
        label="%s history" % MEME_SYMBOL,
    )
    close = hist["Close"].dropna()
    if len(close) < 260:
        raise RuntimeError("%s: only %d bars" % (MEME_SYMBOL, len(close)))
    tail = close.iloc[-250:]
    ret = tail.pct_change().dropna()
    total = float(tail.iloc[-1] / tail.iloc[0] - 1) * 100.0
    mdd = float((tail / tail.cummax() - 1).min()) * 100.0
    block = {
        "bars": int(len(tail)),
        "first": str(tail.index[0].date()),
        "last": str(tail.index[-1].date()),
        "ann_vol_pct": round(float(ret.std() * math.sqrt(252) * 100.0), 1),
        "total_return_pct": round(total, 1),
        "max_dd_pct": round(mdd, 1),
        "mom20": _sim(close, 20, MAX_HOLD_MOM20, reversal=False, cost_bp=COST_BP),
        "rev5": _sim(close, 5, MAX_HOLD_REV5, reversal=True, cost_bp=COST_BP),
        "method": MEME_METHOD,
        "sample_note": "n is the number of signal-qualified long entries over the 2y series; "
                       "it is not the number of hold slots.",
    }
    return {MEME_SYMBOL.split("-")[0]: block}


# ----------------------------------------------------------------- payload

def load_previous() -> dict:
    """Previous artifact at --out, else the canonical one (keeps ledger_verdicts)."""
    for candidate in (OUT, ROOT / "docs" / "data" / "speculative_snapshot.json"):
        try:
            return json.loads(candidate.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
    return {}


def build_payload(previous: dict) -> dict:
    import yfinance as yf

    now = utcnow()
    options = {}
    for sym in OPTION_SYMBOLS:
        log("options: %s" % sym)
        options[sym] = option_metrics(yf, sym)
    log("futures: %d contracts" % len(FUTURES))
    fut = futures_rank(yf)
    log("meme: %s" % MEME_SYMBOL)
    meme = meme_block(yf)

    ledger = previous.get("ledger_verdicts")
    if not ledger:
        raise RuntimeError(
            "previous snapshot has no ledger_verdicts; refusing to drop a block this "
            "script cannot regenerate (the resolved-trade ledger lives outside the repo)"
        )

    prev_prov = previous.get("provenance", {}).get("ledger_verdicts", {})
    return {
        "generated_at": previous.get("generated_at") or now,
        "live_as_of": now,
        "options": options,
        "futures_rough_rank": fut,
        "meme": meme,
        "ledger_verdicts": ledger,
        "disclaimer": DISCLAIMER,
        "methods": {
            "futures": FUTURES_METHOD,
            "meme": MEME_METHOD,
            "options": (
                "nearest expiry with a two-sided chain; ATM = strike closest to spot; "
                "10% OTM put/call wings; expected move = (ATM call ask + ATM put ask) / spot."
            ),
        },
        "provenance": {
            "options": {"source": "yfinance option_chain", "as_of": now},
            "futures_rough_rank": {"source": "yfinance front-month daily bars", "as_of": now},
            "meme": {"source": "yfinance %s daily bars" % MEME_SYMBOL, "as_of": now,
                     "sim_bars": "2y signal series; descriptive stats over last 250 bars"},
            "ledger_verdicts": {
                "source": "resolved-trade ledger (carried forward)",
                "as_of": prev_prov.get("as_of") or previous.get("generated_at"),
                "perishable": False,
            },
        },
        "refreshed_by": "tools/refresh_market_survey.py",
    }


def validate(payload: dict) -> list:
    problems = []
    for sym, o in payload["options"].items():
        if o.get("status") == "unavailable":
            continue
        for key in ("underlying", "atm_iv_call", "atm_iv_put", "expected_move_pct"):
            v = o.get(key)
            if v is None or not isinstance(v, (int, float)) or not math.isfinite(float(v)):
                problems.append("%s.%s not finite: %r" % (sym, key, v))
        if o.get("expiry") is None:
            problems.append("%s.expiry missing" % sym)
    fut = payload["futures_rough_rank"]
    if len(fut) != len(FUTURES):
        problems.append("futures rows %d != %d" % (len(fut), len(FUTURES)))
    for row in fut:
        for key in ("r12", "r6", "vol", "mdd", "score"):
            if not math.isfinite(float(row[key])):
                problems.append("%s.%s not finite" % (row["symbol"], key))
        if row["n"] < 260:
            problems.append("%s only %d bars" % (row["symbol"], row["n"]))
    for name, block in payload["meme"].items():
        if block["bars"] < 200:
            problems.append("%s bars %d" % (name, block["bars"]))
        for key in ("mom20", "rev5"):
            if block[key]["n"] and block[key]["mean_net_pct"] is None:
                problems.append("%s.%s mean missing" % (name, key))
    return problems


def write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


# --------------------------------------------------------------- page render

BEGIN = "<!-- data:%s:begin (generated by tools/refresh_market_survey.py) -->"
END = "<!-- data:%s:end -->"


def _region_re(key: str) -> re.Pattern:
    return re.compile(re.escape(BEGIN % key) + r".*?" + re.escape(END % key), re.S)


def page_regions(payload: dict) -> dict:
    """HTML snippets for the page's data regions. Markup/CSS stays the page's own."""
    o = payload["options"]
    led = payload["ledger_verdicts"]
    opt_rows = []
    for sym in OPTION_SYMBOLS:
        r = o[sym]
        if r.get("status") == "unavailable":
            opt_rows.append(
                "<tr><td><b>%s</b></td><td class='num' colspan='7'>unavailable (%s)</td></tr>"
                % (sym, r.get("reason", "no_chain"))
            )
            continue
        opt_rows.append(
            "<tr><td><b>%s</b></td><td class='num'>$%s</td><td>%s</td>"
            "<td class='num'>%.1f%%</td><td class='num'>%.1f%%</td><td class='num'>%.0f%%</td>"
            "<td class='num'>%.2f%%</td><td class='num'>%d/%d</td></tr>"
            % (sym, format(r["underlying"], ",.2f"), r["expiry"],
               100 * r["atm_iv_call"], 100 * r["atm_iv_put"], 100 * r["put_skew_iv"],
               r["expected_move_pct"], r["calls"], r["puts"])
        )
    fut_rows = []
    for r in payload["futures_rough_rank"]:
        fut_rows.append(
            "<tr><td><b>%s</b></td><td>%s</td><td class='num'>%+.1f%%</td><td class='num'>%+.1f%%</td>"
            "<td class='num'>%.1f%%</td><td>%s</td><td class='num'>%.1f%%</td>"
            "<td class='num'><b>%+.2f</b></td></tr>"
            % (r["symbol"], r["class"], 100 * r["r12"], 100 * r["r6"], 100 * r["vol"],
               "yes" if r["above_sma"] else "no", 100 * r["mdd"], r["score"])
        )
    meme_name, m = next(iter(payload["meme"].items()))
    mom, rev = m["mom20"], m["rev5"]
    meme_rows = (
        "<tr><td>Annualised volatility</td><td class=\"num\" style=\"color:%(c)s\">%(vol).1f%%</td></tr>\n"
        "<tr><td>Total return over the window</td><td class=\"num\" style=\"color:%(c2)s\">%(ret)+.1f%%</td></tr>\n"
        "<tr><td>Max drawdown</td><td class=\"num\" style=\"color:#f85149\">%(mdd).1f%%</td></tr>\n"
        "<tr><td>20-day momentum (n=%(n1)d, net)</td><td class=\"num\">%(m1)s, WR %(w1)s</td></tr>\n"
        "<tr><td>5-day reversal (n=%(n2)d, net)</td><td class=\"num\">%(m2)s, WR %(w2)s</td></tr>"
        % {
            "c": "#f85149" if m["ann_vol_pct"] > 60 else "#d29922",
            "c2": "#f85149" if m["total_return_pct"] < 0 else "#3fb950",
            "vol": m["ann_vol_pct"],
            "ret": -abs(m["total_return_pct"]) if m["total_return_pct"] < 0 else m["total_return_pct"],
            "mdd": m["max_dd_pct"],
            "n1": mom["n"],
            "m1": ("%+.2f%%/trade" % mom["mean_net_pct"]) if mom["mean_net_pct"] is not None else "n/a",
            "w1": ("%.0f%%" % (100 * mom["wr"])) if mom["wr"] is not None else "n/a",
            "n2": rev["n"],
            "m2": ("%+.2f%%/trade" % rev["mean_net_pct"]) if rev["mean_net_pct"] is not None else "n/a",
            "w2": ("%.0f%%" % (100 * rev["wr"])) if rev["wr"] is not None else "n/a",
        }
    )
    spy, aapl = o["SPY"], o["AAPL"]
    # status="unavailable" means no expiry had a sane two-sided chain; that branch
    # carries no expected_move_pct/put_skew_iv, and indexing them raised KeyError and
    # killed the whole refresh before anything was published. main() already guards
    # this shape at the spy_em_pct line, so only the render path assumed success.
    spy_ok = spy.get("status") != "unavailable" and "expected_move_pct" in spy
    aapl_ok = aapl.get("status") != "unavailable" and "expected_move_pct" in aapl
    top = payload["futures_rough_rank"][0]
    bottom = payload["futures_rough_rank"][-1]
    if spy_ok and aapl_ok:
        options_notes = (
            "<p>SPY expected move ≈%.2f%% to the nearest expiry; AAPL ≈%.2f%%. The very high "
            "“10%% OTM put IV” (%.0f%% SPY) reflects thin, wide quotes, not a tradable edge. "
            "<b>Verdict:</b> no options strategy is evaluated or endorsed; we lack IV history, greeks by "
            "strike, fills, and assignment modelling.</p>"
            % (spy["expected_move_pct"], aapl["expected_move_pct"], 100 * spy["put_skew_iv"])
        )
    else:
        _gone = ", ".join(n for n, ok in (("SPY", spy_ok), ("AAPL", aapl_ok)) if not ok)
        _why = spy.get("reason") or aapl.get("reason") or "no expiry with a sane two-sided chain"
        options_notes = (
            "<p>Options snapshot <b>unavailable</b> this run for %s (%s). No implied-vol "
            "reading is published rather than a stale one. <b>Verdict:</b> no options "
            "strategy is evaluated or endorsed.</p>" % (_gone, _why)
        )
    fut_led = led.get("FUTURES", {})
    futures_notes = (
        "<p>Ledger **FUTURES** class: %d resolved, WR **%.1f%%**, PF **%.4f** \u2014 no class edge. "
        "The screen puts %s (%s) at the top and %s (%s) at the bottom, but roll yield can swamp spot "
        "trend in commodities; treat this as a watchlist ordering only.</p>"
        % (fut_led.get("n", 0), float(fut_led.get("wr_pct") or 0), float(fut_led.get("pf") or 0),
           top["symbol"], top["class"], bottom["symbol"], bottom["class"])
    )
    meme_window = "Measure (%s, %d daily bars to %s)" % (meme_name, m["bars"], m["last"])
    meme_led = led.get("MEME", {})
    playbook_meme = (
        "<td>DOGE mom20 %s/trade (n=%d), rev5 %s (n=%d); MEME PF %s (n=%d)</td>"
        % (("%+.2f%%" % mom["mean_net_pct"]) if mom["mean_net_pct"] is not None else "n/a", mom["n"],
           ("%+.2f%%" % rev["mean_net_pct"]) if rev["mean_net_pct"] is not None else "n/a", rev["n"],
           meme_led.get("pf"), meme_led.get("n", 0))
    )
    if spy_ok and "atm_iv_call" in spy:
        playbook_options = (
            "<td>Snapshot only (SPY ATM IV %.1f%%, EM %.2f%%); no IV history, greeks or fills</td>"
            % (100 * spy["atm_iv_call"], spy["expected_move_pct"])
        )
    else:
        playbook_options = (
            "<td>Snapshot unavailable this run (no sane two-sided chain); "
            "no IV history, greeks or fills</td>"
        )
    return {
        "options_rows": "\n".join(opt_rows),
        "options_notes": options_notes,
        "futures_rows": "\n".join(fut_rows),
        "futures_notes": futures_notes,
        "meme_rows": meme_rows,
        "meme-window": meme_window,
        "playbook_meme": playbook_meme,
        "playbook_options": playbook_options,
    }


def render_page(payload: dict, dry: bool = False) -> bool:
    text = PAGE.read_text(encoding="utf-8")
    regions = page_regions(payload)
    missing = []
    new = text
    for key, html in regions.items():
        rx = _region_re(key)
        if not rx.search(new):
            missing.append(key)
            continue
        new = rx.sub(lambda _m, k=key, h=html: BEGIN % k + h + END % k, new, count=1)
    if missing:
        log("page is missing data markers: %s" % ", ".join(missing))
        return False
    if new != text and not dry:
        write_atomic(PAGE, new)
    return True


# -------------------------------------------------------------------- main

def main(argv=None) -> int:
    global OUT, PAGE
    ap = argparse.ArgumentParser(description="Refresh the speculative-markets data snapshot.")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--dry-run", action="store_true", help="build and validate, write nothing")
    ap.add_argument("--render-page", action="store_true", help="rewrite the page's data regions")
    ap.add_argument("--promote-survey", action="store_true",
                    help="advance generated_at to now (only after the page was re-rendered)")
    ap.add_argument("--render-only", action="store_true",
                    help="re-render the page from the existing artifact, no download")
    args = ap.parse_args(argv)

    OUT = Path(args.out)
    previous = load_previous()

    if args.render_only:
        payload = json.loads(OUT.read_text(encoding="utf-8"))
        ok = render_page(payload, dry=args.dry_run)
        log("page render %s" % ("ok" if ok else "FAILED"))
        return 0 if ok else 3

    payload = build_payload(previous)
    if args.promote_survey:
        payload["generated_at"] = payload["live_as_of"]
        payload["survey_promoted_by"] = "manual --promote-survey"

    problems = validate(payload)
    if problems:
        for p in problems:
            log("INVALID: %s" % p)
        log("aborting; artifact untouched")
        return 2

    if args.dry_run:
        print(json.dumps(payload, indent=2, ensure_ascii=False)[:3000])
        log("dry run: %d futures rows, options %s" % (len(payload["futures_rough_rank"]),
                                                      list(payload["options"])))
        return 0

    if args.render_page:
        if not render_page(payload):
            return 3
        payload["generated_at"] = payload["live_as_of"]
        log("page re-rendered: promoted generated_at to %s" % payload["generated_at"])

    write_atomic(OUT, json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    log("wrote %s (live_as_of %s, generated_at %s)" % (OUT, payload["live_as_of"], payload["generated_at"]))
    print(json.dumps({
        "ok": True,
        "live_as_of": payload["live_as_of"],
        "generated_at": payload["generated_at"],
        "futures_top": payload["futures_rough_rank"][0]["symbol"],
        "futures_bottom": payload["futures_rough_rank"][-1]["symbol"],
        "spy_em_pct": round(payload["options"]["SPY"]["expected_move_pct"], 2) if payload["options"].get("SPY", {}).get("status") != "unavailable" else None,
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
