# R3-07 HYPOTHESES (written before running)
Verbatim from ROUND3_PREREG.md:
R3-07 BD TIP/IEF breakeven relative value, sleeve {TIP,IEF,SHY}: z of log(adjTIP/adjIEF) over W; MR: z<-1 hold TIP 100%, z>+1 hold IEF 100%, else EW of the three; MOM = signs reversed; cash = T-bill. Grid W{60,126,252} x sign{MR,MOM}.
Data bond\{TIP,IEF,SHY}.csv adjusted close, bond\round2\DTB3.csv. Kill: sleeve net Sharpe minus monthly-EW(TIP,IEF,SHY, 3bp) < +0.10 OR excess return negative in >= 3 of 5 folds.

Implementation: z_t = (x_t - mean_W)/std_W of x=log(TIP/IEF), window includes t (close t). Weights decided at close t, pnl via round2 pnl (shift 2: trade t+1, earn t+2), 3bp/side, 2x also. Fully invested so cash accrual is idle (unit-tested separately). Warm-up (z NaN) = EW.
Selection: 6 variants, one per fold by train net Sharpe (train ends 21d before test). 5 expanding folds, first 4y burn-in after common start (TIP inception 2003-12-05). Benchmark: monthly (21d) EW TIP/IEF/SHY with 3bp (decides); daily-free EW side.
N=6 in this hypothesis; program N=209, z bar 3.6735. Bootstrap block 21, B=2000. Labels per prereg amendment 2.
