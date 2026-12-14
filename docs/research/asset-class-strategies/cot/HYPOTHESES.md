# HYPOTHESES (pre-registered 2026-12-13, before any strategy run)
Paper research only. Protocol: ..\PROTOCOL.md. N = 8 variants total (<=12). No variants added after results.

## Data
- COT: CFTC legacy futures-only yearly zips `https://www.cftc.gov/files/dea/history/deacot<year>.zip`, 2005..2026 (22 files, cached in raw/, SHA-256 in results.json). Legacy chosen because it covers commodity, FX and equity-index contracts with Non-commercial (speculator) and Commercial (hedger) columns in one format. (No "managed money" - that exists only in the disaggregated report, commodities only.)
- Prices: Yahoo chart ETFs (adjclose, total return). Cash: ..\data_fred\DTB3.csv (annualised %, /100/252, lagged one business day), no HTTP.
- Contract -> ETF mapping (each ETF is NOT the future; includes roll/contango drag, fees, tracking error; DBA is a basket mapped from CORN only; FXE/FXY include interest accrual):
  GOLD(088691)->GLD, SILVER(084691)->SLV, WTI CRUDE NYMEX(067651)->USO, NAT GAS NYMEX(023651)->UNG, COPPER(085692)->CPER,
  CORN(002602)->DBA, EURO FX(099741)->FXE, JAPANESE YEN(097741)->FXY, E-MINI S&P 500(13874A)->SPY, NASDAQ-100 MINI(209742)->QQQ.
- Common window starts when CPER exists (2011-11). Balanced panel of 10 assets. Survivorship: fixed liquid list.

## Timing (critical)
Value is as-of Tuesday, published Friday 15:30 ET. Effective date = Tuesday + 6 days (the following Monday). A weight dated Monday
is traded at Monday close and first earns Tuesday's return (simulator: weight[t-1] earns R[t]); so no information is used before the
Monday open. Unit-tested.

## Features (per contract, per weekly report)
spec = (NonComm long - NonComm short)/OpenInterest; comm = (Comm long - Comm short)/OpenInterest.
pct_W(x) = rank of latest value in the trailing W weekly observations (including itself), in [0,1].

## Variants
Position per asset p in {0, 0.5, 1}; asset weight = p/10; unused weight earns T-bill.
1. CONTRARIAN spec (H1): p=1 if pct_W(spec)<=0.2, p=0 if >=0.8, else 0.5. Grid W in {52,156,260} weeks (3 variants; 156 = the stated 3-year primary).
2. TREND on spec change (H2): p=1 if spec(t)-spec(t-k)>0 else 0. Grid k in {2,4,8} weeks (3 variants; k=4 primary).
3. COMMERCIAL tilt (H3): p=1 if pct_156(comm)>=0.8, p=0 if <=0.2, else 0.5 (hedgers net long = bullish). 1 variant.
4. COMBO H1+H3 (H4): p = mean(p_H1(156), p_H3(156)). 1 variant.
Total N = 8. Cost 5bp/side on |dw|; 2x stress 10bp.

## Validation
5 expanding folds starting at 30% of the window, 21-day embargo between train end and test start; per fold the variant with the best train
net Sharpe is selected (train only). OOS = concatenated fold tests. Benchmark = equal-weight of the same 10 ETFs, monthly rebalance, same costs,
fully invested. Single-index: SPY.

## Pass bar (all required; else NO-IMPROVEMENT)
(a) block-bootstrap (21d blocks, 2000 resamples) 95% CI of Sharpe(strategy)-Sharpe(EW) excludes 0 (>0);
(b) net total return >= EW; (c) maxDD <= EW maxDD + 5pp; (d) at 2x costs still Sharpe>EW and return>=EW;
(e) positive excess return in >=3 of 5 folds; (f) >=100 independent decisions (stated honestly; weekly signals imply fewer).
Report Bonferroni alpha 0.05/8 and Deflated Sharpe with true N=8. Also report gross.
Peer PF numbers (commodity/forex/equity) are signal-pick PFs, not Sharpe: indicative only.
