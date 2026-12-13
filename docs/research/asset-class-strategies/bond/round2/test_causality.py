import os, sys, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run as R
px, _ = R.r1.load(True)
tb, _ = R.fred("DTB3", True); t10, _ = R.fred("DGS10", True)
idx = px.index

def feats(px_, tb_, t10_):
    ix = px_.index
    sp = R.align_lag(t10_, ix) - R.align_lag(tb_, ix)
    V = R.variants(sp)
    out = {k: V[k](px_) for k in ("TERMSPREAD", "CREDIT_TB_100", "TREND_EW_MOM63")}
    out["cash"] = R.cash_ret(tb_, ix).to_frame(); out["spread"] = sp.to_frame()
    return out

def test_causality():
    full = feats(px, tb, t10, )
    for cut in (1500, 2500, 3500, len(px) - 300):
        p2 = px.iloc[:cut]; d = p2.index[-1]
        part = feats(p2, tb[tb.index <= d], t10[t10.index <= d])
        for k in full:
            a = full[k].iloc[:cut].fillna(-9).values; b = part[k].fillna(-9).values
            assert np.allclose(a, b), (k, cut)
    print("causality OK")

def test_lag_uses_past_only():
    ix = pd.bdate_range("2020-01-01", periods=5)
    raw = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0], index=ix)
    c = R.align_lag(raw, ix)
    assert np.isnan(c.iloc[0]) and c.iloc[1] == 1.0 and c.iloc[4] == 4.0
    # rate known only on a later date than the trading day must not leak
    c2 = R.align_lag(pd.Series([9.0], index=[ix[3]]), ix)
    assert c2.iloc[:4].isna().all() and c2.iloc[4] == 9.0

def test_cash_accrues_out_of_market():
    ix = pd.bdate_range("2020-01-01", periods=30)
    p = pd.DataFrame({"A": np.linspace(100, 110, 30), "B": np.linspace(50, 40, 30)}, index=ix)
    cash = pd.Series(0.05 / 252, index=ix)
    w = pd.DataFrame(0.0, index=ix, columns=p.columns)
    net, gross, turn = R.pnl(p, w, 0.0003, cash)
    assert (net > 0).all() and abs(net.iloc[-1] - 0.05/252) < 1e-12 and turn.sum() == 0
    z, _, _ = R.pnl(p, w, 0.0003, cash * 0)
    assert (z == 0).all()
    # half invested -> half cash accrual
    w2 = w.copy(); w2["A"] = 0.5
    n2, _, _ = R.pnl(p, w2, 0.0, cash)
    assert abs(n2.iloc[-1] - (0.5 * p["A"].pct_change().iloc[-1] + 0.5 * 0.05/252)) < 1e-12

def test_monthly_benchmark_costs_and_causal():
    m = R.ew_monthly(px, 0.0003); m0 = R.ew_monthly(px, 0.0)
    assert m.sum() < m0.sum()
    assert np.allclose(m.iloc[:2000].values, R.ew_monthly(px.iloc[:2000], 0.0003).values)

if __name__ == "__main__":
    test_causality(); test_lag_uses_past_only(); test_cash_accrues_out_of_market(); test_monthly_benchmark_costs_and_causal()
    print("all tests OK")
