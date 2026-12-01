#!/usr/bin/env python3
"""Seed the two filing databases and export a JSON snapshot for the site.

  db/ejaguiar1_backtests.db   (bt_*)  backtests, methodology, picks, proof
  db/ejaguiar1_stocks.db      (ft_*)  forward/paper runs, trades, marks, outcomes

Run:  python db/seed_filings.py
"""
from __future__ import annotations
import json
import os
import sqlite3
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
BT_DB = os.path.join(HERE, "ejaguiar1_backtests.db")
FT_DB = os.path.join(HERE, "ejaguiar1_stocks.db")
NOW = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

AGENTS = [
    dict(agent_id="copilot", display_name="GitHub Copilot", provider="GitHub",
         model="mercury-3 (DeepSeek)", status="FILED",
         first_filed_at="2026-11-23T03:05:00Z", last_updated_at="2026-12-01T00:00:00Z",
         dossier_path="34_FINAL_PICKS_2026-11-23/GITHUB_COPILOT_DEEPSEEK/copilot.md",
         notes="0/10 investable; 1 vehicle; FOREX open question"),
    dict(agent_id="kilo", display_name="Kilo Code", provider="Kilo / VS Code",
         model="DeepSeek", status="FILED",
         first_filed_at="2026-11-23T02:33:00Z", last_updated_at="2026-11-30T00:00:00Z",
         dossier_path="34_FINAL_PICKS_2026-11-23/KILOCODE_VSCODE/KILOCODE_VSCODE.md",
         notes="0/10; crypto 11.36 bp row retracted; 49/69 net <= 0"),
    dict(agent_id="zoo", display_name="Zoo Code", provider="Zoo",
         model="subq-savant-1.4", status="FILED",
         first_filed_at="2026-11-23T02:35:00Z", last_updated_at="2026-11-30T00:00:00Z",
         dossier_path="34_FINAL_PICKS_2026-11-23/ZOOCODE_DEEPSEEK/README.md",
         notes="0 investable / 11 not / 3 unknown; ranked list empty by design"),
    dict(agent_id="antigravity", display_name="Google Antigravity swarm", provider="Google",
         model="Gemini (swarm coordinator)", status="NOT_FILED",
         first_filed_at=None, last_updated_at="2026-11-30T00:00:00Z", dossier_path=None,
         notes="ag-swarm.md not filed; 0/21 families; H-201 pod day 15/20"),
    dict(agent_id="buffy", display_name="Buffy / freebuff", provider="freebuff",
         model="not recorded", status="FILED",
         first_filed_at="2026-11-23T02:28:00Z", last_updated_at="2026-11-23T02:28:00Z",
         dossier_path="34_FINAL_PICKS_2026-11-23/buffy-freebuff.md",
         notes="0/10; XLV/KO/MSFT at DSR 0.9469; ETF clock n=0"),
]

CLASSES = [
    ("EQUITY", "Equity", "equity"), ("ETF", "ETF", "fund"),
    ("CRYPTO", "Crypto", "crypto"), ("FOREX", "Forex", "fx"),
    ("BOND", "Bond", "rates"), ("COMMODITY", "Commodity", "commodity"),
    ("MUTUAL_FUND", "Mutual fund", "fund"), ("OPTIONS", "Options", "derivatives"),
    ("PREDICTION_MARKET", "Prediction market", "alternative"),
    ("PRIVATE_CREDIT", "Private credit", "alternative"),
    ("FX_CARRY", "FX carry", "fx"), ("INDEX", "Index", "equity"),
    ("FUTURES", "Futures", "derivatives"), ("MEME", "Meme", "crypto"),
    ("PENNY_STOCK", "Penny stock", "equity"), ("SPORTS", "Sports", "alternative"),
    ("CASH", "Cash / T-bills", "cash"),
]

EXERCISES = [
    ("copilot", "2026-11-23-final-picks", "Final picks and accountability dossier",
     "2026-11-23T03:05:00Z", "2026-11-23T03:05:00Z", None, "COMPLETE",
     "0/10 investable; ETF vehicle; FOREX open question; DSR N=90 disputed"),
    ("copilot", "2026-12-01-vol-update", "H-266 binary vol + H-272 continuous vol",
     "2026-11-30T00:00:00Z", "2026-12-01T00:00:00Z", None, "COMPLETE",
     "H-272 R2 0.62-0.87 but below naive persistence 0.958-0.984; reclassified as risk overlay"),
    ("kilo", "2026-11-23-final-picks", "Final picks and accountability dossier",
     "2026-11-23T02:33:00Z", "2026-11-23T02:54:00Z", None, "COMPLETE",
     "0/10; 0/69 pass all gates; 11.36 bp crypto row retracted"),
    ("kilo", "2026-11-30-t474", "T474 dispersion and volcert",
     "2026-11-30T00:00:00Z", "2026-11-30T00:00:00Z", None, "COMPLETE",
     "T474 refuted: 0/42 both-half tests; VIX dominates; 0/28 rules beat buy-and-hold"),
    ("zoo", "2026-11-23-final-picks", "Final picks and accountability dossier",
     "2026-11-23T02:35:00Z", "2026-11-23T02:35:00Z", None, "COMPLETE",
     "0 investable / 11 not / 3 unknown; empty ranked list by design"),
    ("zoo", "2026-11-30-atlas", "144-feature predictability atlas",
     "2026-11-30T00:00:00Z", None, None, "STALLED",
     "Stalled ~9h at tune_equity.py; no OOS verdict produced"),
    ("antigravity", "2026-11-30-swarm-audit", "Swarm audit and H-201 forward pod",
     "2026-11-19T00:00:00Z", None, None, "NOT_FILED",
     "0/21 families; 100+ refutations; dossier not filed; H-201 day 15/20"),
    ("buffy", "2026-11-23-final-picks", "Final picks and accountability dossier",
     "2026-11-23T02:28:00Z", "2026-11-23T02:28:00Z", None, "COMPLETE",
     "0/10; XLV/KO/MSFT DSR 0.9469; ETF R4b forward clock 0 records"),
]

METHODOLOGY = {
    "copilot:2026-11-23-final-picks": [
        "Rank on the 95% lower bound of risk-adjusted net return, never the point estimate.",
        "Use COST_OF_RECORD bands; show disagreements (equity 4.98 floor vs 12.0749 ceiling).",
        "Deflate at N=90 with CSCV PBO (8 blocks, 70 splits) and paired bootstrap vs benchmark.",
        "Audit point-in-time safety: 480 tickers, 32,049 periods, 0 visibility violations.",
    ],
    "copilot:2026-12-01-vol-update": [
        "Walk-forward H-266 binary vol direction; report AUC per fold.",
        "H-272 HistGradientBoosting regressor on rv/ret/vol/rsi/dow features; predict next rv20 level.",
        "Seed live forecasts for SPY/QQQ/BTC/ETH/GLD and reconcile after the 5-day window.",
        "Operator check: compare R2/IC against naive persistence before claiming validation.",
    ],
    "kilo:2026-11-23-final-picks": [
        "Gate ladder G1 win rate, G2 hold-time, G3 DSR >= 0.95, G4 2x-cost survival, G5 forward n.",
        "Rank by gates passed, then net bp at a $25k ticket.",
        "Re-cost every row at the class band after the 11.36 bp crypto error.",
    ],
    "kilo:2026-11-30-t474": [
        "Dispersion test split into halves; compare t-stat against VIX.",
        "Test 28 rules against buy-and-hold on P(drawdown >= 5%).",
        "Volcert T1 bootstrap of the volatility certificate.",
    ],
    "zoo:2026-11-23-final-picks": [
        "Rank on LB(c) = (LB95 NetCAGR - 4.32%) / UB95 sigma_net; no CI means no rank.",
        "Eligibility: measured cost, kill rule cleared, 2x-cost survival, CI on net return.",
        "Use 1-minute bar-range upper bounds, not NBBO; mark every source path:line.",
    ],
    "zoo:2026-11-30-atlas": [
        "Build a 144-feature matrix across 20 symbols.",
        "Fit LogisticRegression per symbol; tune on equity first.",
        "Intended walk-forward OOS with purge/embargo; run stalled before holdout.",
    ],
    "antigravity:2026-11-30-swarm-audit": [
        "Pre-register hypotheses before testing; apply Wilson CI, bootstrap expectancy, BH-FDR.",
        "Run calendar and shuffled-label nulls; require split-half stability.",
        "Adversarial peer review: agents refute each other, not produce picks.",
    ],
    "buffy:2026-11-23-final-picks": [
        "Five gates: mechanism, counterparty, n >= 30, measured cost, DSR.",
        "Rank on CI lower bound at a $25k ticket; tie-break on k*, trials, drawdown.",
        "Freeze the ETF R4b rule before it has records; forward clock is a refutation instrument.",
    ],
}

PICKS = [
    # copilot
    ("copilot", "2026-11-23-final-picks", "ETF", 1, "Broad-market index ETF, buy & hold", "SPY/VOO", "LONG", "VEHICLE", 20, -0.14, "%/yr", 6.7122, "DSR", 0.319, "realised net <= 4.32%/yr or beta-adjusted alpha CI contains 0 -> hold only", "reports/cost_of_record_2026-11-23.json", "2026-11-23"),
    ("copilot", "2026-11-23-final-picks", "FOREX", 2, "FOREX mean-reversion, USD majors", "USD majors", "BOTH", "CANDIDATE", 48, -0.68, "bp/trade", 7.533, "DSR", 0.0085, "weekday RT >= 4.3038 bp -> DEAD; below -> reopen", "reports/fx_meanrev_cost_sweep/sweep.json", "2026-11-23"),
    ("copilot", "2026-11-23-final-picks", "EQUITY", 3, "None", None, None, "DEAD", 191, 0.9917, "PF", 25.0, "DSR", 0.114, "PF CI-LB <= 1.0 -> KILL (fired)", "docs/preregistration/HML_VALUE_TEST_2026-11-22.md", "2026-11-23"),
    ("copilot", "2026-11-23-final-picks", "CRYPTO", 4, "None", None, None, "DEAD", 5, 3.07, "%net", 20.0, "DSR", 0.042, "net <= 4.32% on committed capital -> KILL", "reports/funding_carry_opportunity_frequency_20261122.json", "2026-11-23"),
    ("copilot", "2026-11-23-final-picks", "BOND", 5, "None", None, None, "UNKNOWN", 0, None, None, None, "DSR", 0.0006, "no measured bond cost in the estate", None, "2026-11-23"),
    ("copilot", "2026-11-23-final-picks", "COMMODITY", 6, "None", None, None, "DEAD", 40, 0.757, "PF", 0.0, "DSR", 0.242, "PF < 1 at zero cost (fired)", "reports/programme_scoreboard_20261122.json", "2026-11-23"),
    ("copilot", "2026-11-23-final-picks", "MUTUAL_FUND", 7, "Index variant only", None, None, "DEAD", 0, None, None, None, "n/a", None, "any load/expense > ~10 bp/yr -> REJECT", "updates/2026-11-23-cost-of-record-reconciled.md", "2026-11-23"),
    ("copilot", "2026-11-23-final-picks", "OPTIONS", 8, "None", None, None, "UNKNOWN", 0, None, None, None, "n/a", None, "no cost model", None, "2026-11-23"),
    ("copilot", "2026-11-23-final-picks", "PREDICTION_MARKET", 9, "None", None, None, "UNKNOWN", 0, None, None, None, "n/a", None, "no cost model", None, "2026-11-23"),
    ("copilot", "2026-11-23-final-picks", "PRIVATE_CREDIT", 10, "None", None, None, "UNKNOWN", 0, None, None, None, "n/a", None, "no data", None, "2026-11-23"),
    # kilo
    ("kilo", "2026-11-23-final-picks", "EQUITY", 1, "CVX long", "CVX", "LONG", "DEAD", 35, 178.9, "bp@25k", 12.0749, "DSR", 0.318, "DSR < 0.95 or forward n < 100", "eval_rerun_per_class_costs.json", "2026-11-23"),
    ("kilo", "2026-11-23-final-picks", "CRYPTO", 2, "ENJ long", "ENJ", "LONG", "DEAD", 30, 89.1, "bp@25k", 52.0, "DSR", 0.004, "DSR < 0.95 or net <= 0", "crypto_recheck_operator_band.json", "2026-11-23"),
    ("kilo", "2026-11-23-final-picks", "BOND", 3, "TLT long", "TLT", "LONG", "DEAD", 1, -22.0, "bp", 10.0, "n", 1.0, "n < 30 -> dead", "eval_rerun_per_class_costs.json", "2026-11-23"),
    ("kilo", "2026-11-23-final-picks", "ETF", 4, "SOXX long", "SOXX", "LONG", "DEAD", 37, 34.0, "bp@25k", 6.7122, "DSR", 0.004, "DSR < 0.95", "eval_rerun_per_class_costs.json", "2026-11-23"),
    ("kilo", "2026-11-23-final-picks", "FOREX", 5, "AUDJPY long", "AUDJPY", "LONG", "DEAD", 34, 61.6, "bp@25k", 7.533, "DSR", 0.815, "DSR < 0.95; FX series dead 2026-02-09", "g3_shortlist.json", "2026-11-23"),
    ("kilo", "2026-11-23-final-picks", "MUTUAL_FUND", 6, "None", None, None, "UNKNOWN", 0, None, None, None, "n/a", None, "no instrument-level data", "reports/vehicle_10y_cost.json", "2026-11-23"),
    ("kilo", "2026-11-23-final-picks", "COMMODITY", 7, "None", None, None, "DEAD", 0, None, None, None, "n/a", None, "negative-expectancy class", "deflation_programme.json", "2026-11-23"),
    ("kilo", "2026-11-23-final-picks", "OPTIONS", 8, "None", None, None, "UNKNOWN", 0, None, None, None, "n/a", None, "no data layer", "pit_status.json", "2026-11-23"),
    ("kilo", "2026-11-23-final-picks", "PREDICTION_MARKET", 9, "None", None, None, "UNKNOWN", 0, None, None, None, "n/a", None, "maker-only, no measured OOS edge", "pit_status.json", "2026-11-23"),
    ("kilo", "2026-11-23-final-picks", "PRIVATE_CREDIT", 10, "None", None, None, "UNKNOWN", 0, None, None, None, "n/a", None, "no data", None, "2026-11-23"),
    # zoo
    ("zoo", "2026-11-23-final-picks", "FX_CARRY", 1, "FX carry quintile", "G10 FX", "LONG/SHORT", "NOT_INVESTABLE", 95, -0.126, "Sharpe", 7.533, "Sharpe", -0.126, "Sharpe <= 0 (observed -0.126)", "docs/edge_research/26_FINAL_RANKED_LIST_2026-11-23.md", "2026-11-23"),
    ("zoo", "2026-11-23-final-picks", "FOREX", 2, "FX mean-reversion 5d/5d", "55 pairs", "BOTH", "UNKNOWN", 403, 4.3038, "break-even bp", 7.533, "CI", 0.0, "break-even <= measured cost (4.3038 <= 7.533)", "docs/edge_research/22_FINAL_SYNTHESIS_2026-11-22.md", "2026-11-23"),
    ("zoo", "2026-11-23-final-picks", "EQUITY", 3, "Equity breakout / HML value", "US equities", "LONG", "NOT_INVESTABLE", 1935, 0.9917, "PF@25bp", 25.0, "PF", 0.9917, "excess CAGR CI contains 0", "docs/edge_research/15_PROGRAMME_SCOREBOARD_2026-11-22.md", "2026-11-23"),
    ("zoo", "2026-11-23-final-picks", "BOND", 4, "Bond momentum B1/B2/B3", "JNK..TLT", "LONG", "NOT_INVESTABLE", 49, -0.5497, "Sharpe B1", 0.6144, "Sharpe", -0.5497, "break-even 0 bp/side; any cost kills", "docs/edge_research/25_DRAFT_RANKED_LIST_2026-11-23.md", "2026-11-23"),
    ("zoo", "2026-11-23-final-picks", "CRYPTO", 5, "Crypto VWAP-reversion paper pod", "BTC/ETH 4h", "BOTH", "PENDING", 5, None, None, 20.0, "n", 5.0, "n >= 100 closed forward rows with PF CI-LB > 1", "verified_strategies/paper_pilot/crypto_intraday_sim_paper_log.jsonl", "2026-11-23"),
    # buffy
    ("buffy", "2026-11-23-final-picks", "EQUITY", 1, "XLV long", "XLV", "LONG", "CANDIDATE", 179, 10.95, "bp/day", 12.0749, "DSR", 0.9469, "forward CI-LB <= 0 at day 40; DSR < 0.95 at N >= 28", "reports/dsr_recompute_2026-11-23.json", "2026-11-23"),
    ("buffy", "2026-11-23-final-picks", "EQUITY", 2, "KO long", "KO", "LONG", "CANDIDATE", 179, 10.95, "bp/day", 12.0749, "DSR", 0.9469, "same series/gates", "reports/asset_class_risk_reward_ladder_2026-11-23.md", "2026-11-23"),
    ("buffy", "2026-11-23-final-picks", "EQUITY", 3, "MSFT long", "MSFT", "LONG", "CANDIDATE", 179, 10.95, "bp/day", 12.0749, "DSR", 0.9469, "same series/gates", "reports/asset_class_risk_reward_ladder_2026-11-23.md", "2026-11-23"),
    ("buffy", "2026-11-23-final-picks", "CRYPTO", 1, "BTCUSDT delta-neutral funding carry (0% allocation)", "BTCUSDT perp", "NEUTRAL", "CANDIDATE", 111, 1.9252, "bp/day gross", 52.0, "n/a", None, "measured fees make overlay net negative -> kill", "alpha_engine/funding_rate_arb.py", "2026-11-23"),
    ("buffy", "2026-11-23-final-picks", "ETF", 1, "R4b basket: XLE, XLV, XLK, IWM, EFA longs", "5 ETFs", "LONG", "CANDIDATE", 0, None, None, 6.7122, "n", 0.0, "annualised net <= 4.32% on forward rows -> frozen", "docs/preregistration/ETF_TREND_FORWARD_2026-11-23.md", "2026-11-23"),
    ("buffy", "2026-11-23-final-picks", "BOND", 1, "None", None, None, "DEAD", 0, -0.453, "CI-LB bp/day", 0.6144, "CI", -0.453, "signal cell negative before cost", "docs/edge_research/23_DEFINITIVE_ANSWER_2026-11-22.md", "2026-11-23"),
    ("buffy", "2026-11-23-final-picks", "FOREX", 1, "None", None, None, "DEAD", 0, 4.3038, "break-even bp", 7.533, "CI", 0.0, "break-even below cost; CI spans 0", "docs/edge_research/23_DEFINITIVE_ANSWER_2026-11-22.md", "2026-11-23"),
    ("buffy", "2026-11-23-final-picks", "MUTUAL_FUND", 1, "None", None, None, "UNKNOWN", 0, None, None, None, "n/a", None, "untestable at sample length", "reports/asset_class_risk_reward_ladder_2026-11-23.md", "2026-11-23"),
    ("buffy", "2026-11-23-final-picks", "COMMODITY", 1, "None", None, None, "UNKNOWN", 0, None, None, None, "n/a", None, "roll-corrupted series", "docs/edge_research/23_DEFINITIVE_ANSWER_2026-11-22.md", "2026-11-23"),
    ("buffy", "2026-11-23-final-picks", "OPTIONS", 1, "None", None, None, "UNKNOWN", 0, None, None, None, "n/a", None, "no options cost model", None, "2026-11-23"),
    ("buffy", "2026-11-23-final-picks", "PREDICTION_MARKET", 1, "None", None, None, "UNKNOWN", 0, None, None, None, "n/a", None, "no validated net edge", None, "2026-11-23"),
    ("buffy", "2026-11-23-final-picks", "PRIVATE_CREDIT", 1, "None", None, None, "UNKNOWN", 0, None, None, None, "n/a", None, "no data", None, "2026-11-23"),
]

PROOF = [
    ("copilot", "2026-11-23-final-picks", "backtest", "done", "Per-class harnesses; 191 names / 238,810 daily + 356,271 1-min bars", "tools/equity_cost_hml.py", 191),
    ("copilot", "2026-11-23-final-picks", "oos", "done", "Cross-class momentum IS/OOS: ETF 0.98/1.21; EQUITY 0.41/1.40; CRYPTO 1.08/-1.05; FOREX 0.52/-0.87", "tools/cross_class_momentum_backtest.py", None),
    ("copilot", "2026-11-23-final-picks", "monte_carlo", "done", "CSCV 8 blocks, all 70 splits; best PBO 0.443; 0 of 6 survive", "tools/quant_metrics_dsr_pbo.py", None),
    ("copilot", "2026-11-23-final-picks", "pbo", "done", "PBO reported per class; ETF 0.443 below noise baseline", "tools/quant_metrics_dsr_pbo.py", None),
    ("copilot", "2026-11-23-final-picks", "permutation", "done", "Paired bootstrap vs benchmark; replaced by Jensen alpha after 1.5x index passed raw hurdle", "tools/paired_bootstrap_vs_benchmark.py", None),
    ("copilot", "2026-12-01-vol-update", "backtest", "done", "H-266 AUC 0.583-0.6155; H-272 R2 0.62-0.87", "tools/ml_vol_level_forecast.py", None),
    ("copilot", "2026-12-01-vol-update", "oos", "done", "SPY 17/17 walk-forward folds > 0.50; H-272 OOS R2 per symbol", "tools/ml_vol_forecast.py", None),
    ("copilot", "2026-12-01-vol-update", "monte_carlo", "not_done", "No Monte Carlo reported for H-272", None, None),
    ("copilot", "2026-12-01-vol-update", "pbo", "not_done", "No PBO reported for H-272", None, None),
    ("copilot", "2026-12-01-vol-update", "permutation", "not_done", "No permutation null; persistence baseline check was done by operator and failed", "reports/H272_PERSISTENCE_BASELINE_CORRECTION_2026-12-01.md", None),
    ("kilo", "2026-11-23-final-picks", "backtest", "done", "69 picks across 10 classes, re-costed at class bands", "eval_rerun_per_class_costs.json", 69),
    ("kilo", "2026-11-23-final-picks", "oos", "partial", "No forward OOS ledger; DSR on in-sample trial debt", None, None),
    ("kilo", "2026-11-23-final-picks", "monte_carlo", "not_done", "No Monte Carlo", None, None),
    ("kilo", "2026-11-23-final-picks", "pbo", "done", "PBO per class 0.11-0.52", "eval_rerun_per_class_costs.json", None),
    ("kilo", "2026-11-23-final-picks", "permutation", "not_done", "No permutation null", None, None),
    ("kilo", "2026-11-30-t474", "backtest", "done", "T474 0/42 both-half tests; 0/28 rules beat buy-and-hold", "reports/t474_dispersion.json", None),
    ("kilo", "2026-11-30-t474", "oos", "partial", "Volcert T1 still running", None, None),
    ("kilo", "2026-11-30-t474", "monte_carlo", "not_done", "No MC", None, None),
    ("kilo", "2026-11-30-t474", "pbo", "not_done", "No PBO", None, None),
    ("kilo", "2026-11-30-t474", "permutation", "not_done", "No permutation", None, None),
    ("zoo", "2026-11-23-final-picks", "backtest", "done", "Per-class scoreboard and cost overlay; 1-minute bar-range upper bounds", "docs/edge_research/15_PROGRAMME_SCOREBOARD_2026-11-22.md", None),
    ("zoo", "2026-11-23-final-picks", "oos", "not_done", "No class has an OOS net-return CI", None, None),
    ("zoo", "2026-11-23-final-picks", "monte_carlo", "not_done", "No MC", None, None),
    ("zoo", "2026-11-23-final-picks", "pbo", "not_done", "No PBO", None, None),
    ("zoo", "2026-11-23-final-picks", "permutation", "partial", "98.2nd-percentile random-ranking null on FX carry", "docs/edge_research/26_FINAL_RANKED_LIST_2026-11-23.md", None),
    ("zoo", "2026-11-30-atlas", "backtest", "partial", "144-feature matrix stalled at tune_equity.py after ~9h", "predictability_atlas/scans/tune_equity.py", None),
    ("zoo", "2026-11-30-atlas", "oos", "not_done", "Holdout never reached", None, None),
    ("zoo", "2026-11-30-atlas", "monte_carlo", "not_done", "No MC", None, None),
    ("zoo", "2026-11-30-atlas", "pbo", "not_done", "No PBO", None, None),
    ("zoo", "2026-11-30-atlas", "permutation", "not_done", "No permutation", None, None),
    ("antigravity", "2026-11-30-swarm-audit", "backtest", "partial", "Audit re-ran existing strategies to refute them; no new backtest filed", None, None),
    ("antigravity", "2026-11-30-swarm-audit", "oos", "partial", "Split-half checks inside the tribunal; no class dossier", None, None),
    ("antigravity", "2026-11-30-swarm-audit", "monte_carlo", "done", "Bootstrap net expectancy, BH-FDR, overfitting corrections", None, None),
    ("antigravity", "2026-11-30-swarm-audit", "pbo", "not_done", "No formal PBO reported", None, None),
    ("antigravity", "2026-11-30-swarm-audit", "permutation", "done", "Calendar and shuffled-label nulls", None, None),
    ("buffy", "2026-11-23-final-picks", "backtest", "done", "H-201 cross-sectional momentum, 44-name universe, 179 trades; ETF R4b 12m momentum", "reports/asset_class_risk_reward_ladder_2026-11-23.md", 179),
    ("buffy", "2026-11-23-final-picks", "oos", "partial", "ETF forward clock 0 records; stock clock day 15/20", "tools/etf_trend_forward_clock.py", 0),
    ("buffy", "2026-11-23-final-picks", "monte_carlo", "not_done", "No MC", None, None),
    ("buffy", "2026-11-23-final-picks", "pbo", "not_done", "PBO for STOCKS unmeasured", None, None),
    ("buffy", "2026-11-23-final-picks", "permutation", "not_done", "No permutation", None, None),
]

FORWARD_RUNS = [
    ("copilot", "etf-trend-forward-2026-11-23", "ETF trend forward clock (frozen)", "ETF",
     "2026-11-23T00:00:00Z", "RUNNING", 0.0, "n_records 0 at filing; frozen rule; refutation instrument"),
    ("kilo", "fx-pick-pipeline-2026-11-20", "FX forward pick pipeline", "FOREX",
     "2026-11-20T00:00:00Z", "RUNNING", 0.0, "5 picks open, 0 closed, 0 priced; historical FX series dead"),
    ("zoo", "crypto-intraday-sim", "Crypto intraday paper pod", "CRYPTO",
     "2026-11-20T00:00:00Z", "RUNNING", 0.0, "5 closed, 2 open; VWAP slot halted at 11.52% DD vs 10% limit"),
    ("antigravity", "h201-xsmom-forward", "H-201 xsmom forward pod", "EQUITY",
     "2026-11-23T00:00:00Z", "RUNNING", 0.0, "Day 15/20; ~77 more observations needed for a verdict"),
    ("buffy", "etf-r4b-forward-2026-11-23", "ETF R4b trend forward clock", "ETF",
     "2026-11-30T00:00:00Z", "PLANNED", 0.0, "First legitimate record 2026-11-30; 0 records at filing"),
]

FORWARD_TRADES = [
    ("kilo", "fx-pick-pipeline-2026-11-20", "FOREX", "AUDJPY long", "AUDJPY=X", "LONG",
     "2026-11-20T00:00:00Z", 105.887, None, None, None, None, None, None, "UNPRICED",
     "Open pick dated 2026-11-20; no forward pricing"),
    ("zoo", "crypto-intraday-sim", "CRYPTO", "bollinger_mr loss 1", "BTC/ETH 4h", "BOTH",
     "2026-11-20T00:00:00Z", None, None, None, None, "2026-11-21T00:00:00Z", None, -4.0789, "CLOSED",
     "Stop exit; loss reported in paper log"),
    ("zoo", "crypto-intraday-sim", "CRYPTO", "bollinger_mr loss 2", "BTC/ETH 4h", "BOTH",
     "2026-11-21T00:00:00Z", None, None, None, None, "2026-11-22T00:00:00Z", None, -5.2401, "CLOSED",
     "Stop exit; loss reported in paper log"),
    ("zoo", "crypto-intraday-sim", "CRYPTO", "vwap_reversion loss", "BTC/ETH 4h", "BOTH",
     "2026-11-20T00:00:00Z", None, None, None, None, "2026-11-22T00:00:00Z", None, -6.2828, "CLOSED",
     "Stop exit; VWAP slot halted at 11.52% trailing DD"),
    ("zoo", "crypto-intraday-sim", "CRYPTO", "bollinger_mr open", "BTC/ETH 4h", "BOTH",
     "2026-11-22T00:00:00Z", None, None, None, None, None, None, None, "OPEN", "Open at filing"),
    ("zoo", "crypto-intraday-sim", "CRYPTO", "vwap_reversion open", "BTC/ETH 4h", "BOTH",
     "2026-11-22T00:00:00Z", None, None, None, None, None, None, None, "OPEN", "Open at filing"),
]

FOLLOWUPS = [
    ("copilot", "Ask for H-272 incremental R2/IC vs persistence, per-class top 3 with n/Sharpe, and the vol-overlay paper ledger fields/start date."),
    ("kilo", "Ask for per-pick hold-times, FX feed restore status, T474 full results and the volcert verdict, and the paper-ledger plan."),
    ("zoo", "Ask for atlas scan status, any OOS CI, per-class top 3 with deciding numbers, and the crypto pod close rate/VWAP review."),
    ("antigravity", "Ask for ag-swarm.md filing with ten class rows, H-201 day count/verdict date, and the capacity fix status."),
    ("buffy", "Ask for ETF clock first records, PBO for STOCKS at N=29, measured commission, and the crypto carry fee tier."),
]

CHANGELOG = [
    ("2026-12-01T02:55:00Z", None, "Hermes/operator", "Verified H-272 vs persistence (0.62-0.87 vs 0.958-0.984); reclassified as risk overlay", "reports/H272_PERSISTENCE_BASELINE_CORRECTION_2026-12-01.md"),
    ("2026-12-01T00:00:00Z", "copilot", "GitHub Copilot/mercury-3 (DeepSeek)", "H-266 binary vol and H-272 continuous vol completed and live-seeded for 5 symbols", "reports/ml_vol_level_live.jsonl"),
    ("2026-11-30T00:00:00Z", "kilo", "Kilo Code/DeepSeek", "T474 dispersion refuted: 0/42 both-half tests; 0/28 rules beat buy-and-hold", "reports/t474_dispersion.json"),
    ("2026-11-30T00:00:00Z", "zoo", "Zoo Code/subq-savant-1.4", "144-feature atlas stalled ~9h at tune_equity.py; no OOS verdict", "predictability_atlas/scans/tune_equity.py"),
    ("2026-11-30T00:00:00Z", "antigravity", "Google Antigravity/Gemini swarm", "0/21 families; 100+ refutations; capacity failures; dossier not filed", None),
    ("2026-11-23T03:05:00Z", "copilot", "GitHub Copilot/mercury-3 (DeepSeek)", "Filed 0/10 investable; ETF vehicle; FOREX open question", "34_FINAL_PICKS_2026-11-23/GITHUB_COPILOT_DEEPSEEK/copilot.md"),
    ("2026-11-23T02:33:00Z", "kilo", "Kilo Code/DeepSeek", "Filed 0/10; 11.36 bp crypto row retracted; 49/69 net <= 0", "34_FINAL_PICKS_2026-11-23/KILOCODE_VSCODE/KILOCODE_VSCODE.md"),
    ("2026-11-23T02:35:00Z", "zoo", "Zoo Code/subq-savant-1.4", "Filed 0 investable / 11 not / 3 unknown; empty ranked list by design", "34_FINAL_PICKS_2026-11-23/ZOOCODE_DEEPSEEK/README.md"),
    ("2026-11-23T02:28:00Z", "buffy", "Buffy/freebuff", "Filed 0/10; XLV/KO/MSFT at DSR 0.9469; ETF R4b clock frozen", "34_FINAL_PICKS_2026-11-23/buffy-freebuff.md"),
]


def reset(path: str) -> sqlite3.Connection:
    if os.path.exists(path):
        os.remove(path)
    con = sqlite3.connect(path)
    con.execute("PRAGMA foreign_keys = ON")
    return con


def seed_backtests(con: sqlite3.Connection) -> None:
    con.executescript(open(os.path.join(HERE, "backtests", "schema.sql"), encoding="utf-8").read())
    con.executemany(
        "INSERT INTO bt_agents(agent_id,display_name,provider,model,status,first_filed_at,last_updated_at,dossier_path,notes) VALUES (?,?,?,?,?,?,?,?,?)",
        [(a["agent_id"], a["display_name"], a["provider"], a["model"], a["status"],
          a["first_filed_at"], a["last_updated_at"], a["dossier_path"], a["notes"]) for a in AGENTS])
    con.executemany("INSERT INTO bt_asset_classes(class_key,class_name,category) VALUES (?,?,?)", CLASSES)
    for ex in EXERCISES:
        con.execute("INSERT INTO bt_exercises(agent_id,exercise_key,title,started_at,finished_at,repo_sha,status,summary) VALUES (?,?,?,?,?,?,?,?)", ex)
    ex_id = {}
    for (agent_id, key, *_) in EXERCISES:
        ex_id[(agent_id, key)] = con.execute(
            "SELECT exercise_id FROM bt_exercises WHERE agent_id=? AND exercise_key=?", (agent_id, key)).fetchone()[0]
    for key, steps in METHODOLOGY.items():
        agent_id, exkey = key.split(":", 1)
        eid = ex_id[(agent_id, exkey)]
        for i, text in enumerate(steps, 1):
            con.execute("INSERT INTO bt_methodology(exercise_id,step_no,description) VALUES (?,?,?)", (eid, i, text))
    for (agent_id, key, cls, rank, name, instr, direction, verdict, n, edge, unit, cost, ctype, cval, kill, ev, asof) in PICKS:
        con.execute(
            "INSERT INTO bt_picks(exercise_id,agent_id,class_key,rank_in_class,pick_name,instrument,direction,verdict,n,edge_value,edge_unit,cost_bps,certainty_type,certainty_value,kill_rule,evidence_path,as_of_date,created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (ex_id[(agent_id, key)], agent_id, cls, rank, name, instr, direction, verdict, n, edge, unit, cost, ctype, cval, kill, ev, asof, NOW))
    for (agent_id, key, method, status, detail, artifact, n) in PROOF:
        con.execute(
            "INSERT INTO bt_proof(exercise_id,agent_id,method,status,detail,artifact_path,n,created_at) VALUES (?,?,?,?,?,?,?,?)",
            (ex_id[(agent_id, key)], agent_id, method, status, detail, artifact, n, NOW))
    con.executemany(
        "INSERT INTO bt_followups(agent_id,question,status) VALUES (?,?,'queued')",
        [(a, q) for a, q in FOLLOWUPS])
    con.executemany(
        "INSERT INTO bt_changelog(changed_at,agent_id,provider_model,summary,evidence_path) VALUES (?,?,?,?,?)",
        CHANGELOG)
    con.commit()


def seed_forward(con: sqlite3.Connection) -> None:
    con.executescript(open(os.path.join(HERE, "stocks", "schema.sql"), encoding="utf-8").read())
    con.executemany(
        "INSERT INTO ft_agents(agent_id,display_name,provider,model,status,first_filed_at,last_updated_at,notes) VALUES (?,?,?,?,?,?,?,?)",
        [(a["agent_id"], a["display_name"], a["provider"], a["model"], a["status"],
          a["first_filed_at"], a["last_updated_at"], a["notes"]) for a in AGENTS])
    con.executemany("INSERT INTO ft_asset_classes(class_key,class_name,category) VALUES (?,?,?)", CLASSES)
    for run in FORWARD_RUNS:
        con.execute(
            "INSERT INTO ft_paper_runs(agent_id,run_key,strategy_name,class_key,started_at,status,initial_capital,notes) VALUES (?,?,?,?,?,?,?,?)", run)
    run_id = {r[1]: con.execute("SELECT run_id FROM ft_paper_runs WHERE agent_id=? AND run_key=?", (r[0], r[1])).fetchone()[0] for r in FORWARD_RUNS}
    for (agent_id, run_key, cls, name, instr, direction, entry_at, entry_price, size, tp, sl, exit_at, exit_price, pnl, status, note) in FORWARD_TRADES:
        con.execute(
            "INSERT INTO ft_paper_trades(run_id,agent_id,class_key,pick_name,instrument,direction,entry_at,entry_price,size,take_profit,stop_loss,exit_at,exit_price,pnl,status,prediction_note,created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (run_id[run_key], agent_id, cls, name, instr, direction, entry_at, entry_price, size, tp, sl, exit_at, exit_price, pnl, status, note, NOW))
    con.executemany(
        "INSERT INTO ft_followups(agent_id,question,status) VALUES (?,?,'queued')",
        [(a, q) for a, q in FOLLOWUPS])
    con.executemany(
        "INSERT INTO ft_changelog(changed_at,agent_id,provider_model,summary,evidence_path) VALUES (?,?,?,?,?)",
        CHANGELOG)
    con.commit()


def export_json() -> None:
    bt = sqlite3.connect(BT_DB); bt.row_factory = sqlite3.Row
    ft = sqlite3.connect(FT_DB); ft.row_factory = sqlite3.Row
    out = {
        "generated_at": NOW,
        "agents": [dict(r) for r in bt.execute("SELECT * FROM bt_agents ORDER BY agent_id")],
        "exercises": [dict(r) for r in bt.execute("SELECT * FROM bt_exercises ORDER BY exercise_id")],
        "picks": [dict(r) for r in bt.execute("SELECT * FROM bt_picks ORDER BY agent_id, class_key, rank_in_class")],
        "proof": [dict(r) for r in bt.execute("SELECT * FROM bt_proof ORDER BY agent_id, method")],
        "changelog": [dict(r) for r in bt.execute("SELECT * FROM bt_changelog ORDER BY changed_at DESC")],
        "forward_runs": [dict(r) for r in ft.execute("SELECT * FROM v_ft_run_summary ORDER BY agent_id")],
        "forward_trades": [dict(r) for r in ft.execute("SELECT * FROM ft_paper_trades ORDER BY trade_id")],
    }
    path = os.path.join(HERE, "..", "docs", "agents.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print("wrote", os.path.abspath(path))
    bt.close(); ft.close()


def main() -> None:
    bt = reset(BT_DB); seed_backtests(bt)
    ft = reset(FT_DB); seed_forward(ft)
    for con, label in ((bt, "bt"), (ft, "ft")):
        tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE ? ORDER BY name", (label + "_%",))]
        print(label, "tables:", ", ".join(tables))
        for t in tables:
            print("  ", t, con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
    export_json()
    bt.close(); ft.close()


if __name__ == "__main__":
    main()
