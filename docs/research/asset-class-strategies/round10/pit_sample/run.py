import glob, json, math, pathlib, shutil
import numpy as np
import pandas as pd

HERE = pathlib.Path(__file__).resolve().parent
TEMP = pathlib.Path(r"C:\Users\zerou\AppData\Local\Temp")
( HERE / "inputs").mkdir(exist_ok=True)
files = sorted(glob.glob(str(TEMP / "pit_*.csv")))
rows = []
for f in files:
    d = pd.read_csv(f)
    d["sym"] = pathlib.Path(f).stem[4:]
    rows.append(d)
pw = pd.concat(rows, ignore_index=True)
pw.to_csv(HERE / "inputs" / "pit_weekly.csv", index=False)
shutil.copy2(r"C:\Users\zerou\diag\pit\membership.csv", HERE / "inputs" / "membership.csv")
print("symbols with data:", pw.sym.nunique(), "rows:", len(pw))

mem = pd.read_csv(HERE / "inputs" / "membership.csv")
mem[mem.columns[0]] = pd.to_datetime(mem[mem.columns[0]])
mem = mem.sort_values(mem.columns[0])
snaps_d = mem[mem.columns[0]].to_numpy()
snaps_s = [set(str(t).split(",")) for t in mem[mem.columns[1]]]


def members_at(ts):
    k = np.searchsorted(snaps_d, np.datetime64(ts), side="right") - 1
    return snaps_s[max(k, 0)] if k >= 0 else set()


syms = json.load(open(HERE / "symbols.json"))
sample = syms["sample_current"]; removed = set(syms["removed_window"])
pw["date"] = pd.to_datetime(pw.day, unit="D")
px = pw.pivot_table(index="date", columns="sym", values="adj", aggfunc="last").sort_index()
print("panel", px.shape, px.index[0].date(), px.index[-1].date())
have = set(px.columns)
samp_have = [s for s in sample if s in have]
rem_have = sorted(removed & have)
print("sample with data", len(samp_have), "of", len(sample), "| removed with data", len(rem_have), "of", len(removed))

win = (px.index >= "2020-01-02") & (px.index <= "2026-12-11")
idx = px.index[win]
wk = px.pct_change()
surv = wk[samp_have].mean(axis=1)
pit_rows = {}
for t in idx:
    mbs = members_at(t)
    names = [s for s in samp_have if s in mbs] + [s for s in rem_have if s in mbs]
    if names:
        pit_rows[t] = wk.loc[t, names].mean()
pit = pd.Series(pit_rows)
pit_cur_rows = {}
for t in idx:
    mbs = members_at(t)
    names = [s for s in samp_have if s in mbs]
    if names:
        pit_cur_rows[t] = wk.loc[t, names].mean()
pit_cur = pd.Series(pit_cur_rows)
j = pd.concat([pit.rename("pit"), surv.rename("surv")], axis=1).dropna()
j = j[j.index >= "2020-01-02"]
delta = (j.pit - j.surv)
ann = float(delta.mean() * 52)
rng = np.random.default_rng(20261226)
blk, m = 13, len(delta)
bs = []
for _ in range(2000):
    ii = np.concatenate([np.arange(s, s + blk) % m for s in rng.integers(0, m, m // blk + 1)])[:m]
    bs.append(delta.values[ii].mean() * 52)
ci = [round(float(np.percentile(bs, 2.5)), 4), round(float(np.percentile(bs, 97.5)), 4)]
res = {"id": "R10-02", "window": [str(j.index[0].date()), str(j.index[-1].date())], "weeks": int(len(j)),
       "n_sample_current_with_data": len(samp_have), "n_removed_with_data": len(rem_have),
       "removed_minus_sample_only_effect": True,
       "survivor_ew_ann_return_pct": round(float(j.surv.mean() * 52 * 100), 2),
       "pit_ew_ann_return_pct": round(float(j.pit.mean() * 52 * 100), 2),
       "delta_ann_pp": round(ann * 100, 3), "delta_ci95_pp": [round(ci[0] * 100, 3), round(ci[1] * 100, 3)],
       "z_program": 3.7493, "n_program": 282,
       "decomp_desc": {"membership_timing_pp": round(float((pit_cur - surv).dropna().mean() * 52 * 100), 3),
                       "delisting_pp": round(float((pit - pit_cur).dropna().mean() * 52 * 100), 3),
                       "note": "pit_cur = EW of sample names while members (excludes names before they joined); surv = all sample names always; pit = pit_cur plus removed names while members. Descriptive split of the same delta, not new tests."}}
if len(rem_have) < 20:
    res["verdict"] = "INSUFFICIENT"
elif ann >= 0:
    res["verdict"] = "HYPOTHESIS-REJECTED (kill rule fired: delta >= 0)"
elif ann <= -0.01:
    res["verdict"] = "HYPOTHESIS-SUPPORTED (delta <= -1.0pp/yr)"
else:
    res["verdict"] = "NO-CONCLUSION (delta between 0 and -1pp)"
json.dump(res, open(HERE / "results.json", "w"), indent=2)
print(json.dumps(res, indent=2))
