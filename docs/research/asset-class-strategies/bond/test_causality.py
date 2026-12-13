import numpy as np, pandas as pd
import run

def test_causality():
    px, _ = run.load(True)
    cut = len(px) - 700
    for name, f in run.variants().items():
        full = f(px); part = f(px.iloc[:cut])
        a = full.iloc[:cut].values; b = part.values
        assert np.allclose(a, b, atol=1e-12), name
    # also execution lag: pnl on truncated equals pnl on full
    f = run.variants()["TREND_210"]
    r1 = run.pnl(px, f(px), 3e-4)[0].iloc[:cut]; r2 = run.pnl(px.iloc[:cut], f(px.iloc[:cut]), 3e-4)[0]
    assert np.allclose(r1.values, r2.values)

if __name__ == "__main__":
    test_causality(); print("causality OK")
