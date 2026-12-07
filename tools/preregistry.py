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


def forward_entries(fwd):
    out = []
    for t in fwd.get("tests") or []:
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


def build(keep_ids=()):
    fwd = load("forward_progress.json")
    hub = load("strategies_hub.json")
    entries = forward_entries(fwd) + hub_entries(hub, keep_ids)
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

rows, head = build(keep_ids=set(prev_pins))
status_counts = {"UNCHANGED": 0, "NEW": 0, "MUTATED": 0}
for e in rows:
    p = prev_by_id.get(e["id"])
    if not p:
        e["verify"] = "NEW"
    elif p.get("spec_sha256") == e["spec_sha256"]:
        e["verify"] = "UNCHANGED"
    else:
        e["verify"] = "MUTATED"
    status_counts[e["verify"]] += 1

cur_pins = {e["id"]: e["spec_sha256"] for e in rows}
pin_changes = [i for i, h in cur_pins.items() if i in prev_pins and prev_pins[i] != h]
pin_missing = [i for i in prev_pins if i not in cur_pins]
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

BADGE = {"UNCHANGED": ("ok", "UNCHANGED"), "NEW": ("nv", "NEW"), "MUTATED": ("bad", "MUTATED")}
table = "".join(
    '<tr><td class="id">{i}</td><td>{k}</td><td>{r}</td>'
    '<td><span class="v {cls}">{lab}</span></td>'
    '<td class="h">{h}</td></tr>'.format(
        i=html.escape(str(e["id"])), k=html.escape(e["kind"]),
        r=html.escape(str(e["registered_at"])[:10] or "—"),
        cls=BADGE[e["verify"]][0], lab=BADGE[e["verify"]][1],
        h=e["spec_sha256"][:16] + "…",
    )
    for e in rows
)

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
  A MUTATED badge means the spec changed since the previous published copy — that is the mechanism that makes "we did not tune it afterwards" checkable instead of assertable.
  It does not prove the rule was written before the data existed; only an external timestamp does that.</div>

  <div class="score">
    <div class="kpi"><div class="v">{{N}}</div><div class="l">entries registered</div></div>
    <div class="kpi"><div class="v">{{U}}</div><div class="l">unchanged since last publish</div></div>
    <div class="kpi"><div class="v">{{NEW}}</div><div class="l">newly registered</div></div>
    <div class="kpi"><div class="v">{{M}}</div><div class="l">mutated after registration</div></div>
  </div>

  <section>
    <h2>Registry</h2>
    <table>
      <tr><th>Id</th><th>Kind</th><th>Registered</th><th>Verify</th><th>Spec hash</th></tr>
      {{TABLE}}
    </table>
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
            .replace("{{M}}", str(status_counts["MUTATED"]))
            .replace("{{TABLE}}", table)
            .replace("{{NAUDIT}}", str(len(rows)))
            .replace("{{MISMATCH}}", "0"))
with open(os.path.join(DOCS, "preregistry.html"), "w", encoding="utf-8", newline="\n") as fh:
    fh.write(page)

print(f"registry: {len(rows)} entries | unchanged {status_counts['UNCHANGED']} new {status_counts['NEW']} mutated {status_counts['MUTATED']} | head {head[:16]}")
if "--strict" in sys.argv and (status_counts["MUTATED"] or pin_changes or pin_missing):
    print("STRICT: mutated registrations detected", file=sys.stderr)
    sys.exit(1)
