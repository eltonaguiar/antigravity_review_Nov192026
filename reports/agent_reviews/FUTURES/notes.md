# FUTURES review (IS fit <=2019-12-31, OOS 2020-01-01.., real FRED rf, 4bp RT)

Hold (9 futures, equal-weight): CAGR 15.81%, maxDD -26.4%, Sharpe 0.913.
OLS baseline best (cap1.0/t0.10/f0): CAGR 7.87%, DD -10.2%, Sharpe 1.288 (replicated exactly).
Naive 20d trailing, same config: CAGR 8.34%, DD -8.7%, Sharpe 1.426 (replicated). OLS adds nothing over trailing vol here.

## Tried
- Finer grid cap{1,1.25,1.5,1.75,2} x target{.05,.075,.10,.125,.15,.20,.25,.30} x floor{0,.25,.5,.75,1}: 2000 configs incl. regime variants.
- Families: OLS full, OLS-3feat, trail20, trail60, EWMA(.94), 50/50 OLS+trail20 blend; regime = halve exposure when pred vol > per-symbol IS p90.
- Weighting: inverse-vol cross-symbol weights; drop IS-worst symbol (NG_F, IS-picked). 2x-cost stress on every candidate.

## Found
- Winner (OOS-grid artefact by construction): trail20+regime cap1.0/t0.05/f0: CAGR 5.64%, DD -4.1%, Sharpe 2.012; 2x cost Sharpe 1.974.
- It beats OLS baseline Sharpe by +0.724 and naive-20d by +0.586; it does NOT dominate hold (CAGR << 15.81%, bootstrap P(CAGR>hold)=0.07).
- BUT Sharpe rises monotonically as target falls in every family (t0.02 would give ~3.4): the max is a corner. Matched-vol static blend already Sharpe 1.836 at w*=0.15 (~85% cash); timing+regime add only ~0.18.
- Regime halving helps consistently (all families/targets, IS + OOS: IS trail20 t.05 Sharpe 1.171->1.220) - a real but small de-risking effect, not a spike.
- Plateau check: trail20+regime t0.075 Sharpe 1.652 (CAGR 6.93%, DD -6.1%) and t0.10 Sharpe 1.481 - neighbours also beat naive; caps tie at t0.05 (cap never binds).
- Leave-one-out Sharpe range 1.816..2.065: not one-symbol driven. Subperiods: 2020-22 SR 1.26, 2023-26 SR 2.64 (hold 0.99/0.85).
- Dominance trade-off: 108 finer-grid configs dominate hold; best-Sharpe of them (trail20, regime=True, cap2.0/t0.25/f0.5) CAGR 16.54%, DD -22.2%, Sharpe 1.118 - dominates hold, loses to OLS baseline on Sharpe.
- Did not work: OLS-3feat (1.278@t.10) and blend (1.870@t.05) never beat plain trail20; inv-vol weights raise CAGR but cut Sharpe (1.875); dropping IS-worst NG_F cuts Sharpe to 1.28-1.82 (it was OOS's best symbol).
- Costs are not the binding constraint (4bp; 2x stress costs ~0.03 Sharpe). The binding artefact is rf-on-idle-cash dilution at low targets.

## Caveats
- Winner selected by OOS Sharpe over ~2000 configs: grid-search artefact (brief rule 1). IS selection points the same way only because IS Sharpe also rises toward zero target - i.e. both periods reward dilution, not timing skill.
- IS diagnostic rf is bfilled pre-2019 (repo FRED file starts 2019-01-02); OOS numbers use real daily FRED throughout.
- Trust statement: trust trail20+regime as a de-risked futures sleeve (timing edge ~+0.18 Sharpe over matched static blend, regime adds in both periods). Distrust the 2.012 headline as evidence of vol-forecast skill.
