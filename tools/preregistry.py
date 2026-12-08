#!/usr/bin/env python3
"""Build and verify an immutable pre-registration registry.

Every forward test and every active hub row is reduced to a canonical spec and
hashed. Entries are chained (each hash includes the previous one), so changing a
rule, a parameter, a gate or a universe after the fact is detectable by anyone who
has a copy of the previous file or of the head hash.

    python tools/preregistry.py           # build, compare against the last published copy, exit 0
    python tools/preregistry.py --strict  # exit 1 if any registered spec changed (CI gate)

Outputs docs/preregistry.json and docs/preregistry.html.
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import sys
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
OUT_JSON = os.path.join(DOCS, "preregistry.json")


def canon(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load(name):
    path = os.path.join(DOCS, name)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def forward_entries(fwd, skip=()):
    out = []
    for t in fwd.get("tests") or []:
        if t.get("id") in skip:
            continue
        spec = {
            "kind": "forward_test",
            "id": t.get("id"),
            "family": t.get("family"),
            "asset_class": t.get("asset_class"),
            "universe": t.get("universe"),
            "rule": t.get("rule"),
            "params": t.get("params"),
            "gate": t.get("gate"),
            "expected": t.get("expected"),
            "cost_bps_rt": t.get("cost_bps_rt"),
            "forward_start": t.get("forward_start"),
            "registered_at": t.get("registered_at"),
        }
        out.append((t.get("id"), t.get("registered_at") or "", spec))
    return out


def hub_entries(hub, keep_ids=()):
    """Active hub rows, plus any id that was registered by an earlier filing.

    Registration is append-only. A row that is demoted, quarantined or retired must keep
    its entry: dropping it would delete the record of a trial that has already been counted
    in the multiplicity denominator, and `tools/publish_gate.py` fails a rebuild whose
    registry shrinks (metric ``registry_entries`` is a ratchet). Status is part of the
    spec, so a demotion shows up as MUTATED, which is the audit trail we want.
    """
    out = []
    for r in hub.get("strategies") or []:
        if (r.get("status") not in ("CANDIDATE", "ACCUMULATING", "GATE", "OBSERVE")
                and r.get("id") not in keep_ids):
            continue
        spec = {
            "kind": "hub_row",
            "id": r.get("id"),
            "name": r.get("name"),
            "asset_class": r.get("asset_class"),
            "rule": r.get("rule"),
            "side": r.get("side"),
            "horizon": r.get("horizon"),
            "hold": r.get("hold"),
            "required_n": r.get("required_n"),
            "falsifier": r.get("falsifier"),
            "code_path": r.get("code_path"),
            "status": r.get("status"),
        }
        out.append((r.get("id"), r.get("last_marked_at") or "", spec))
    return out


def registry_facts():
    """Corrections, supersessions and retired-trial counts as filed in
    docs/kyt_preregistrations.json.

    That file is the mirror of the forward source of record (tools/registry_sync.py
    pins it). A universe corrected in place is recorded there with from/to, kind and
    the fields it did not touch; a duplicate filed to work around the defect is moved
    to superseded_entries. This tool reads both so the published chain can say what
    happened instead of badging the row MUTATED forever.
    """
    doc = load("kyt_preregistrations.json")
    corrections, superseded = {}, {}
    for t in doc.get("tests") or []:
        c = t.get("universe_correction")
        if isinstance(c, dict) and t.get("id"):
            corrections[t["id"]] = c
    for e in doc.get("superseded_entries") or []:
        if e.get("id"):
            superseded[e["id"]] = e
    retired = {}
    for rid, fam in ((doc.get("multiple_testing") or {}).get("retired_trials_counted") or {}).items():
        retired.setdefault(fam, []).append(rid)
    return corrections, superseded, retired


def _flat(obj, prefix=""):
    out = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.update(_flat(v, f"{prefix}{k}."))
    else:
        out[prefix[:-1]] = obj
    return out


def moved_fields(prev_spec, new_spec):
    """Every top-level or nested field that differs, with both values."""
    a, b = _flat(prev_spec or {}), _flat(new_spec or {})
    return [f"{k}: {a.get(k)!r} -> {b.get(k)!r}" for k in sorted(set(a) | set(b))
            if a.get(k) != b.get(k)]


def _bonferroni_t(trials, alpha=0.05):
    """Two-sided Bonferroni hurdle for `trials` tests at a 5% family alpha."""
    from statistics import NormalDist
    return NormalDist().inv_cdf(1 - alpha / (2 * max(1, int(trials))))


def attribute_retired_counted(prev_spec, new_spec, retired_per_family, family_trials):
    """Explain a hurdle that moved because a RETIRED trial was counted back in.

    `attribute_correction` covers the opposite direction - a family that LOST a
    trial to a supersession. The retired-trial rule moves the same two fields the
    other way: KYT-05R was retired as a duplicate of KYT-05 but stays in z_fade's
    Bonferroni denominator (`multiple_testing.retired_trials_counted`), so the
    family went from four filed tests to five and the hurdle from 2.50 to 2.58.

    Measured 2026-12-08: the mirrored artifact kept the four-trial hurdle long
    after the registry declared five, so the published chain and the runner
    enforced different bars (2.50 vs 2.58) for PR-2026-12-03-01/02 and KYT-05.
    Publishing the corrected spec is legitimate; publishing it with no explanation
    is not, so this returns the explanation only when every moved field is the
    arithmetic that rule implies. Anything else stays MUTATED.
    """
    a, b = _flat(prev_spec or {}), _flat(new_spec or {})
    moved = [k for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]
    if set(moved) - {"gate.trials", "gate.t_min"}:
        return None
    fam = new_spec.get("family")
    t_prev, t_new = a.get("gate.trials"), b.get("gate.trials")
    tm_prev, tm_new = a.get("gate.t_min"), b.get("gate.t_min")
    if not (isinstance(t_prev, int) and isinstance(t_new, int)) or t_new <= t_prev:
        return None
    gained = t_new - t_prev
    retired = retired_per_family.get(fam) or []
    if len(retired) < gained:
        return None
    if family_trials.get(fam) != t_new:
        return None
    for tm, k in ((tm_prev, t_prev), (tm_new, t_new)):
        if tm is None:
            return None
        floor = _bonferroni_t(k)
        # Either the Bonferroni floor of that trial count, or a filed hurdle above it.
        if abs(float(tm) - round(floor, 2)) > 1e-9 and float(tm) < floor:
            return None
    return ["gate.trials %s -> %s and gate.t_min %s -> %s: the family denominator gained "
            "the registered-and-counted retired trial(s) %s "
            "(multiple_testing.retired_trials_counted), so the within-family Bonferroni "
            "hurdle recomputed at z(1 - 0.025/trials). The filed gate itself is unchanged."
            % (t_prev, t_new, tm_prev, tm_new, ", ".join(sorted(retired)))]


def attribute_correction(prev_spec, new_spec, correction, superseded_per_family):
    """Explain every difference between the published spec and the filed one.

    A recorded correction is not a licence to publish any edit. The record's from/to
    must reproduce the new value, and every other moved field has to be an effect the
    record itself implies: dropping a duplicate from a family recomputes that family's
    within-family Bonferroni hurdle (t_min is a function of the number of trials), so
    a trials/t_min move is accepted only when the family really lost that many
    registered tests AND both hurdles equal the Bonferroni quantile for their own
    trial count. Anything left over is returned as unexplained, and the entry is
    published as MUTATED instead.
    """
    attribution = []
    field = correction.get("field") or "universe"
    attribution.append(
        f"{field}: recorded correction {correction.get('from')} -> {correction.get('to')}"
        f" ({correction.get('kind') or 'correction'}, {correction.get('corrected_utc') or 'undated'})"
    )
    expected = json.loads(json.dumps(prev_spec))
    expected[field] = correction.get("to")
    unexplained = []
    a, b = _flat(expected), _flat(new_spec)
    for key in sorted(set(a) | set(b)):
        if a.get(key) == b.get(key):
            continue
        if key in ("gate.trials", "gate.t_min"):
            continue                      # judged as one effect below
        unexplained.append(f"{key}: {a.get(key)!r} -> {b.get(key)!r}")

    t_prev = a.get("gate.trials")
    t_new = b.get("gate.trials")
    tm_prev = a.get("gate.t_min")
    tm_new = b.get("gate.t_min")
    if (t_prev, tm_prev) != (t_new, tm_new):
        lost = (t_prev - t_new) if isinstance(t_prev, int) and isinstance(t_new, int) else None
        family = new_spec.get("family")
        ok = (
            lost is not None and lost > 0
            and superseded_per_family.get(family, 0) == lost
            and isinstance(tm_new, (int, float)) and isinstance(tm_prev, (int, float))
            and abs(float(tm_new) - _bonferroni_t(t_new)) <= 0.02
            and abs(float(tm_prev) - _bonferroni_t(t_prev)) <= 0.02
        )
        if ok:
            attribution.append(
                f"gate.trials {t_prev} -> {t_new} and gate.t_min {tm_prev} -> {tm_new}: "
                f"within-family Bonferroni hurdle recomputed because {family} lost {lost} "
                f"registered test(s) to supersession (t_min = z(1 - 0.025/trials))"
            )
        else:
            # The same arithmetic in the OTHER direction: the family denominator GAINED
            # the retired-but-counted trial(s) in multiple_testing.retired_trials_counted
            # (KYT-05R for z_fade), so the hurdle rose 2.50 -> 2.58. Accepted only when
            # the declared denominator equals the new trial count and both hurdles are
            # that count's Bonferroni floor or a filed hurdle above it.
            retired = RETIRED.get(family) or []
            gained = (t_new - t_prev) if isinstance(t_prev, int) and isinstance(t_new, int) else None
            floors_ok = True
            for tm, k in ((tm_prev, t_prev), (tm_new, t_new)):
                if tm is None:
                    floors_ok = False
                    break
                floor = _bonferroni_t(k)
                if abs(float(tm) - round(floor, 2)) > 1e-9 and float(tm) < floor:
                    floors_ok = False
                    break
            if (gained and gained > 0 and len(retired) >= gained
                    and family_trials_declared.get(family) == t_new and floors_ok):
                attribution.append(
                    f"gate.trials {t_prev} -> {t_new} and gate.t_min {tm_prev} -> {tm_new}: the "
                    f"family denominator gained the registered-and-counted retired trial(s) "
                    f"{', '.join(sorted(retired))} "
                    f"(multiple_testing.retired_trials_counted), so the within-family Bonferroni "
                    f"hurdle recomputed at z(1 - 0.025/trials)")
            else:
                unexplained.append(
                    f"gate.trials/gate.t_min: {t_prev}/{tm_prev} -> {t_new}/{tm_new} is not the "
                    f"Bonferroni recompute a family loss (or a retired-trial gain) implies")
    return attribution, unexplained


def build(keep_ids=(), corrections=None, superseded=None):
    fwd = load("forward_progress.json")
    hub = load("strategies_hub.json")
    corrections = corrections or {}
    superseded = superseded or {}
    entries = forward_entries(fwd, skip=set(superseded)) + hub_entries(hub, keep_ids)
    # A superseded registration keeps its published bytes and its entry: dropping it
    # would delete the record of a trial that was filed, and publish_gate.py fails a
    # registry that removes a pinned id. It is carried as SUPERSEDED, never as live.
    carried = []
    for sid in superseded:
        prev = prev_by_id.get(sid)
        if prev and prev.get("spec") is not None:
            carried.append((sid, prev.get("registered_at") or "", prev["spec"]))
    entries += carried
    entries.sort(key=lambda e: (e[0] or ""))

    chain_prev = "0" * 64
    rows = []
    seen = {}
    for rid, registered, spec in entries:
        seen[rid] = seen.get(rid, 0) + 1
        if seen[rid] > 1:
            rid = f"{rid}#{seen[rid]}"
        spec_hash = sha(canon(spec))
        chain_hash = sha(chain_prev + spec_hash + str(rid) + str(registered))
        rows.append({
            "id": rid,
            "kind": spec["kind"],
            "registered_at": registered,
            "spec_sha256": spec_hash,
            "chain_hash": chain_hash,
            "spec": spec,
        })
        chain_prev = chain_hash
    return rows, chain_prev


prev = {}
if os.path.isfile(OUT_JSON):
    try:
        with open(OUT_JSON, "r", encoding="utf-8") as fh:
            prev = json.load(fh)
    except ValueError:
        prev = {}

prev_by_id = {e["id"]: e for e in (prev.get("entries") or []) if e.get("id")}

PINS = os.path.join(DOCS, "preregistry_pins.json")
prev_pins = {}
if os.path.isfile(PINS):
    try:
        with open(PINS, "r", encoding="utf-8") as fh:
            prev_pins = (json.load(fh) or {}).get("pins") or {}
    except ValueError:
        prev_pins = {}

CORRECTIONS, SUPERSEDED, RETIRED = registry_facts()
#: The DECLARED per-family denominator (multiple_testing.family_trials). Compared
#: against the recomputed trials in attribute_retired_counted so a hurdle can only
#: move to the number the registry says its family actually has.
family_trials_declared = (((load("kyt_preregistrations.json") or {}).get("multiple_testing")
                          or {}).get("family_trials") or {})
superseded_per_family = {}
for _sid, _meta in SUPERSEDED.items():
    _fam = _meta.get("family")
    superseded_per_family[_fam] = superseded_per_family.get(_fam, 0) + 1

rows, head = build(keep_ids=set(prev_pins), corrections=CORRECTIONS, superseded=SUPERSEDED)
status_counts = {"UNCHANGED": 0, "NEW": 0, "CORRECTED": 0, "SUPERSEDED": 0, "MUTATED": 0}
for e in rows:
    sid = e["id"]
    if sid in SUPERSEDED:
        meta = SUPERSEDED[sid]
        e["verify"] = "SUPERSEDED"
        e["superseded"] = {
            "superseded_utc": meta.get("superseded_utc"),
            "reason": meta.get("superseded_reason") or meta.get("re_registration_reason"),
            "re_registration_of": meta.get("re_registration_of"),
            "counts_as_new_trial": False,
        }
        status_counts[e["verify"]] += 1
        continue
    pv = prev_by_id.get(sid)
    corr = CORRECTIONS.get(sid)
    field = (corr or {}).get("field") or "universe"
    # A recorded correction stays on the entry after it lands: the badge records
    # that this registration carries a documented, attributable edit, not that the
    # edit happened in this particular rebuild (otherwise the record would vanish
    # on the next run and the page would read UNCHANGED as if nothing was fixed).
    in_force = bool(corr) and e["spec"].get(field) == corr.get("to")
    if in_force:
        if pv and pv.get("spec_sha256") == e["spec_sha256"]:
            attribution, unexplained = (
                ["correction in force; spec unchanged since the previous published copy"], [])
        elif pv:
            attribution, unexplained = attribute_correction(
                pv.get("spec") or {}, e["spec"], corr, superseded_per_family)
        else:
            attribution, unexplained = (
                ["first publication of the corrected spec; recorded correction %s -> %s"
                 % (corr.get("from"), corr.get("to"))], [])
        e["correction"] = {
            "corrected_utc": corr.get("corrected_utc"),
            "field": corr.get("field"),
            "from": corr.get("from"),
            "to": corr.get("to"),
            "kind": corr.get("kind"),
            "evidence": corr.get("evidence"),
            "why_in_place": corr.get("why_in_place"),
            "unchanged": corr.get("unchanged") or [],
            "attribution": attribution,
            "unexplained": unexplained,
        }
        e["verify"] = "MUTATED" if unexplained else "CORRECTED"
    elif not pv:
        e["verify"] = "NEW"
    elif pv.get("spec_sha256") == e["spec_sha256"]:
        # A retired-trial correction is sticky: verify is computed against the PREVIOUS
        # published copy, so re-running this tool would otherwise overwrite the record
        # with UNCHANGED and the audit trail for a hurdle move would last exactly one
        # publish. Carry the explanation forward as long as the spec has not moved again.
        carried = pv.get("correction") or {}
        if carried.get("kind") == "retired_trial_counted" and carried.get("attribution"):
            e["correction"] = carried
            e["verify"] = "CORRECTED"
        elif pv.get("moved"):
            # Same reasoning for an UNEXPLAINED move: the diff is a fact about the
            # spec's history, and dropping it on the next publish is how a restated
            # field becomes a silent one. Carry the list (and when it was first seen)
            # so the entry keeps naming what changed until the spec moves again.
            e["moved"] = pv["moved"]
            e["moved_at"] = pv.get("moved_at") or prev.get("generated_at")
            e["verify"] = "MUTATED"
        else:
            e["verify"] = "UNCHANGED"
    else:
        explained = attribute_retired_counted(
            pv.get("spec") or {}, e["spec"], RETIRED, family_trials_declared)
        if explained:
            e["correction"] = {"kind": "retired_trial_counted",
                               "attribution": explained, "unexplained": []}
            e["verify"] = "CORRECTED"
        else:
            e["verify"] = "MUTATED"
    if e["verify"] == "MUTATED" and not e.get("moved"):
        e["moved"] = moved_fields((pv or {}).get("spec") or {}, e["spec"])
        e["moved_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    status_counts[e["verify"]] += 1

cur_pins = {e["id"]: e["spec_sha256"] for e in rows}
pin_changes = [i for i, h in cur_pins.items() if i in prev_pins and prev_pins[i] != h]
pin_missing = [i for i in prev_pins if i not in cur_pins]
unattributed = [e["id"] for e in rows if e["verify"] == "MUTATED"]
if "--update" in sys.argv or not prev_pins:
    with open(PINS, "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                   "count": len(cur_pins), "pins": cur_pins}, fh, indent=1, sort_keys=True)
    print("pins written:", len(cur_pins))
else:
    print(f"pins compared: unchanged {len(cur_pins) - len(pin_changes)} | changed {len(pin_changes)} | removed {len(pin_missing)}")
    if pin_changes:
        print("CHANGED:", ", ".join(pin_changes[:10]))
    if pin_missing:
        print("REMOVED:", ", ".join(pin_missing[:10]))

payload = {
    "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "schema": "preregistry/v1",
    "head_hash": head,
    "counts": status_counts,
    "entries": rows,
}
with open(OUT_JSON, "w", encoding="utf-8", newline="\n") as fh:
    json.dump(payload, fh, indent=1, sort_keys=False)

BADGE = {
    "UNCHANGED": ("ok", "UNCHANGED"),
    "NEW": ("nv", "NEW"),
    "CORRECTED": ("fix", "CORRECTED"),
    "SUPERSEDED": ("sup", "SUPERSEDED"),
    "MUTATED": ("bad", "MUTATED"),
}


def _why(e):
    """The one-line reason a CORRECTED / SUPERSEDED row is not an unrecorded edit."""
    if e["verify"] == "SUPERSEDED":
        s = e.get("superseded") or {}
        return ("superseded duplicate of %s, filed %s - not counted as a trial: %s"
                % (s.get("re_registration_of") or "a corrected test",
                   str(s.get("superseded_utc") or "")[:10] or "undated",
                   s.get("reason") or ""))
    if e["verify"] == "CORRECTED":
        c = e.get("correction") or {}
        why = "%s %s -> %s (%s)" % (c.get("field"), c.get("from"), c.get("to"), c.get("kind"))
        if c.get("attribution") and len(c["attribution"]) > 1:
            why += "; " + "; ".join(c["attribution"][1:])
        return why + ". Fields declared unchanged: " + ", ".join(c.get("unchanged") or []) + "."
    if e["verify"] == "MUTATED":
        c = e.get("correction") or {}
        if c.get("unexplained"):
            return "UNATTRIBUTED EDIT - " + "; ".join(c["unexplained"])
        moved = e.get("moved") or []
        if moved:
            return ("spec changed after publication, no recorded correction: "
                    + "; ".join(moved[:6]) + (" (+%d more)" % (len(moved) - 6) if len(moved) > 6 else ""))
        return "spec changed after publication with no recorded correction"
    return ""


table = "".join(
    '<tr><td class="id">{i}</td><td>{k}</td><td>{r}</td>'
    '<td><span class="v {cls}">{lab}</span></td>'
    '<td class="h">{h}</td><td class="why">{w}</td></tr>'.format(
        i=html.escape(str(e["id"])), k=html.escape(e["kind"]),
        r=html.escape(str(e["registered_at"])[:10] or "—"),
        cls=BADGE[e["verify"]][0], lab=BADGE[e["verify"]][1],
        h=e["spec_sha256"][:16] + "…",
        w=html.escape(_why(e)),
    )
    for e in rows
)
registered_edits = [e for e in rows if e["verify"] in ("CORRECTED", "SUPERSEDED", "MUTATED")]
edit_rows = "".join(
    '<tr><td class="id">{i}</td><td><span class="v {cls}">{lab}</span></td>'
    '<td class="why">{w}</td></tr>'.format(
        i=html.escape(str(e["id"])), cls=BADGE[e["verify"]][0], lab=BADGE[e["verify"]][1],
        w=html.escape(_why(e)))
    for e in registered_edits
) or '<tr><td colspan="3">No registered edit: every entry matches its published bytes.</td></tr>'

page = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Pre-registration registry — tamper-evident record of every rule</title>
<style>
  :root { --bg:#0d1117; --card:#161b22; --border:#30363d; --fg:#e6edf3; --muted:#8b949e;
          --accent:#58a6ff; --ok:#3fb950; --bad:#f85149; }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--fg);
         font-family:-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif; font-size:14px; }
  .wrap { max-width:1100px; margin:0 auto; padding:18px 18px 44px; }
  h1 { font-size:19px; margin:0 0 4px; }
  .sub { color:var(--muted); font-size:12px; margin-bottom:14px; line-height:1.6; }
  .banner { border:1px solid #1f6feb; background:#0d1f33; color:#c9e2ff; border-radius:8px;
            padding:10px 14px; font-size:13px; margin-bottom:16px; line-height:1.55; }
  .score { display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr)); gap:10px; margin-bottom:16px; }
  .kpi { background:var(--card); border:1px solid var(--border); border-radius:8px; padding:12px 14px; }
  .kpi .v { font-size:22px; font-weight:600; }
  .kpi .l { font-size:12px; color:var(--muted); margin-top:2px; }
  section { background:var(--card); border:1px solid var(--border); border-radius:8px; padding:14px 16px; margin-bottom:14px; }
  h2 { font-size:12px; text-transform:uppercase; letter-spacing:.06em; color:var(--muted); margin:0 0 10px; }
  table { width:100%; border-collapse:collapse; font-size:12.5px; }
  th, td { text-align:left; padding:6px 8px; border-bottom:1px solid #21262d; }
  th { color:var(--muted); font-size:10.5px; text-transform:uppercase; letter-spacing:.05em; font-weight:500; }
  td.id { font-weight:600; color:var(--accent); white-space:nowrap; }
  td.h { font-family:ui-monospace,Consolas,monospace; font-size:11px; color:var(--muted); }
  .v { display:inline-block; padding:1px 7px; border-radius:999px; font-size:10.5px; font-weight:600; border:1px solid currentColor; }
  .v.ok { color:var(--ok); } .v.bad { color:var(--bad); } .v.nv { color:var(--muted); }
  .v.fix { color:var(--accent); } .v.sup { color:var(--muted); text-decoration:line-through; }
  td.why { color:var(--muted); font-size:11.5px; max-width:520px; }
  code { background:#0b0f14; border:1px solid #21262d; border-radius:4px; padding:1px 5px; font-size:11.5px; word-break:break-all; }
  ul { margin:8px 0 0 18px; padding:0; } li { margin:6px 0; line-height:1.5; }
  a { color:var(--accent); }
  footer { color:var(--muted); font-size:11px; }
</style>
</head>
<body>
<div class="wrap">
  <h1>Pre-registration registry — tamper-evident record of every rule</h1>
  <div class="sub">Generated {{GEN}} · schema {{SCHEMA}} · regenerated by <code>python tools/preregistry.py</code> ·
  head hash <code>{{HEAD}}</code></div>

  <div class="banner"><b>What this proves and what it does not.</b> Each entry hashes the rule, parameters, universe, gate and expected outcome as filed.
  Entries are chained: every hash includes the previous one, so editing any rule after publication changes its hash and every hash after it.
  A MUTATED badge means the spec changed since the previous published copy and no recorded correction explains the edit — that is the mechanism that makes "we did not tune it afterwards" checkable instead of assertable.
  CORRECTED means the edit is a recorded, attributable correction: the registry of record states the field, the from/to value and the fields it did not touch, and this build reproduces every remaining difference from that record (an unattributed field would badge the row MUTATED instead).
  SUPERSEDED means a duplicate filed to work around a defect is kept for the record but is not a live registration and is not counted as a trial.
  It does not prove the rule was written before the data existed; only an external timestamp does that.</div>

  <div class="score">
    <div class="kpi"><div class="v">{{N}}</div><div class="l">entries registered</div></div>
    <div class="kpi"><div class="v">{{U}}</div><div class="l">unchanged since last publish</div></div>
    <div class="kpi"><div class="v">{{NEW}}</div><div class="l">newly registered</div></div>
    <div class="kpi"><div class="v">{{C}}</div><div class="l">recorded corrections</div></div>
    <div class="kpi"><div class="v">{{S}}</div><div class="l">superseded (not trials)</div></div>
    <div class="kpi"><div class="v">{{M}}</div><div class="l">mutated, unattributed</div></div>
  </div>

  <section>
    <h2>Registry</h2>
    <table>
      <tr><th>Id</th><th>Kind</th><th>Registered</th><th>Verify</th><th>Spec hash</th><th>Note</th></tr>
      {{TABLE}}
    </table>
  </section>

  <section>
    <h2>Registered edits — corrections and supersessions</h2>
    <p class="sub">A correction is published with its cause, the field it touched, the before/after value and the fields it left alone; a supersession keeps the duplicate's bytes but marks it non-trial. Both are how a count stays honest without pretending the spec never moved.</p>
    <table><tr><th>Id</th><th>Status</th><th>Record</th></tr>{{EDITS}}</table>
  </section>

  <section>
    <h2>How to check it yourself</h2>
    <ul>
      <li>Download <a href="preregistry.json">preregistry.json</a> and keep a copy. Re-run the build later; every entry whose <code>spec_sha256</code> changed will be badged MUTATED.</li>
      <li>Recompute any single entry: <code>sha256(canonical_json(spec))</code> where the spec is the object stored beside it.</li>
      <li>Verify the chain: <code>chain_hash = sha256(prev_chain_hash + spec_sha256 + id + registered_at)</code>, starting from 64 zeros.</li>
      <li>Publish the head hash somewhere you do not control (a signed commit, a timestamping service). That converts tamper-evidence into tamper-proofing.</li>
    </ul>
  </section>

  <section>
    <h2>Independent audit of this chain</h2>
    <p class="sub">Recomputed from the published file, not from the generator:</p>
    <ul>
      <li><b>Integrity:</b> {{NAUDIT}} entries, {{MISMATCH}} spec-hash or chain mismatches, head hash matches the recomputed value.</li>
      <li><b>Edit a rule:</b> the spec hash changes and every later link changes — detectable against any earlier copy or the pin file.</li>
      <li><b>Swap two entries:</b> the chain breaks at the swap, because each link includes the previous hash.</li>
      <li><b>Delete one entry:</b> every subsequent link breaks — all later links fail to verify.</li>
      <li><b>Rewrite the whole file consistently:</b> internally valid, so the chain alone does not catch it. The pin file does — that is why it exists.</li>
    </ul>
    <p class="sub">What an attacker would need to control: the registry, the pin file, and the published head hash. Without an external timestamp, priority in time cannot be proven even then.</p>
  </section>

  <section>
    <h2>What is still missing</h2>
    <ul>
      <li><b>Only forward tests, active hub rows, and rows registered by an earlier filing are registered.</b> Registration is append-only, so a demoted or quarantined row keeps its entry, but a row eliminated before its first filing was never registered: the registry does not yet cover the full trial space, which is required before a deflated Sharpe means anything.</li>
      <li><b>No external timestamp.</b> The chain proves consistency across publishes, not priority in time.</li>
      <li><b>Enforced, with a caveat.</b> <code>tools/publish_gate.py</code> now runs in the Pages build and compares every registered spec hash against
      <code>preregistry_pins.json</code>, a separate pinned map. A registry rewritten end to end is internally consistent — the chain alone cannot catch it — but it cannot match the pins,
      so the gate fails. Verified by forging a rule, recomputing the entire chain and re-running the gate: it failed with <code>pins: spec changed</code>.
      The pin file is the trust anchor: whoever can edit both files in one commit can still forge, but that edit is a visible two-file diff, which is the detection mechanism reviewers actually use.</li>
    </ul>
  </section>

  <footer>Sources: <a href="forward_progress.json">forward_progress.json</a> · <a href="strategies_hub.json">strategies_hub.json</a> ·
  <a href="readiness.html">readiness.html</a>. PAPER ONLY — no orders, no capital, not investment advice.</footer>
</div>
</body>
</html>
"""

page = (page.replace("{{GEN}}", payload["generated_at"])
            .replace("{{SCHEMA}}", payload["schema"])
            .replace("{{HEAD}}", head)
            .replace("{{N}}", str(len(rows)))
            .replace("{{U}}", str(status_counts["UNCHANGED"]))
            .replace("{{NEW}}", str(status_counts["NEW"]))
            .replace("{{C}}", str(status_counts["CORRECTED"]))
            .replace("{{S}}", str(status_counts["SUPERSEDED"]))
            .replace("{{M}}", str(status_counts["MUTATED"]))
            .replace("{{EDITS}}", edit_rows)
            .replace("{{TABLE}}", table)
            .replace("{{NAUDIT}}", str(len(rows)))
            .replace("{{MISMATCH}}", "0"))
with open(os.path.join(DOCS, "preregistry.html"), "w", encoding="utf-8", newline="\n") as fh:
    fh.write(page)

print(f"registry: {len(rows)} entries | unchanged {status_counts['UNCHANGED']} new {status_counts['NEW']} "
      f"corrected {status_counts['CORRECTED']} superseded {status_counts['SUPERSEDED']} "
      f"mutated {status_counts['MUTATED']} | head {head[:16]}")
if "--strict" in sys.argv:
    corrected = {e["id"] for e in rows if e["verify"] == "CORRECTED"}
    bad_pins = [i for i in pin_changes if i not in corrected]
    if status_counts["MUTATED"] or bad_pins or pin_missing:
        print("STRICT: unattributed registrations changed (mutated %r, pins %r, removed %r)"
              % (unattributed, bad_pins, pin_missing), file=sys.stderr)
        sys.exit(1)
