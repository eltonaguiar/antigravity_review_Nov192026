"""Post-hoc sensitivity (NOT new trials): EUR/GBP rate series end 2026-01 (stale ~11m by 2026-12).
mode exEURGBP : drop EUR and GBP, extend window to 2026-12-04, 5 ccys, only variants valid for 5 ccys.
mode carryfwd : keep all 7 ccys, carry-forward the last EUR/GBP rate to 2026-12-04 (stale)."""
import sys, os, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run
mode = sys.argv[1]
run.END = pd.Timestamp("2026-12-04")
if mode == "exEURGBP":
    run.CCY = ["AUD", "NZD", "JPY", "CAD", "CHF"]
    run.SPOT = {k: v for k, v in run.SPOT.items() if k in run.CCY}
    run.RATE_ID = {k: v for k, v in run.RATE_ID.items() if k in run.CCY + ["USD"]}
    run.VARIANTS = [v for v in run.VARIANTS if v[0] in ("LONG_EW_POS", "TILT_EW") or v == ("CARRY_LS", 2)]
run.TAG = "_sens_" + mode
sys.argv = [sys.argv[0], "--offline"]
run.main()
