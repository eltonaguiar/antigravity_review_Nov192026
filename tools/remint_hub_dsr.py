#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Re-mint / verify ``evidence.dsr`` in the published hub from its own ledger.

Why this exists
---------------
``docs/strategies_hub.json`` publishes a deflated Sharpe per row. That number is
a measurement of ``evidence.trades[]``. The 2026-12-07 cost-basis restatement
(t_59dd65e5) republished ``net_pct`` and restated mean/t/PF/win-rate/holdout on
34 rows, but left ``evidence.dsr`` at the value minted from the pre-restatement
ledger: 14 published rows then disagreed with a DSR recomputed from the ledger
the same file carries (measured by the review repo's
``docs/dsr_sensitivity.json -> reconciliation``: 210/224 reproduced, 14 did not).

This tool closes the gap from both sides:

  --check   fail if ANY published evidence.dsr does not reproduce from the
            row's own embedded trades (and report dsr_sr0 mismatches too).
  default   re-mint every row that carries a ledger, stamp the previous value
            and the reason on the row (``evidence.dsr_remint``), write the hub
            back in its existing byte shape, and emit
            ``docs/review_2026-12-07/dsr_remint.json`` with the before/after
            reconciliation. Exits non-zero if the post-write audit still has a
            residual.

The mint itself lives in ``tools/dsr_mint.py`` so the cost-restatement writer
uses the same implementation rather than a second copy.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import dsr_mint  # noqa: E402
import hub_freshness as HF  # noqa: E402  (owns the hub's freshness stamp)

HUB = os.path.join(ROOT, "docs", "strategies_hub.json")
ARTIFACT = os.path.join(ROOT, "docs", "review_2026-12-07", "dsr_remint.json")
DEFAULT_REASON = "re-mint evidence.dsr from the row's own published ledger"


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _shape(path):
    """(indent, crlf, trailing_newline) of the JSON already on disk.

    The hub has been committed both compact and pretty; rewriting it in the
    other shape turns every unrelated row into a diff line. Preserve the shape
    so the change is visibly confined to the rows this tool touched.
    """
    with open(path, "rb") as fh:
        head = fh.read(8192)
        fh.seek(-2, os.SEEK_END)
        tail = fh.read(2)
    text = head.decode("utf-8", "replace")
    lines = text.split("\n")
    indent = (len(lines[1]) - len(lines[1].lstrip(" "))) if len(lines) > 1 else 1
    return indent or 1, (b"\r\n" in head), tail.endswith(b"\n")


def _dump_like(obj, indent, crlf, trailing):
    text = json.dumps(obj, ensure_ascii=True, indent=indent)
    if crlf:
        text = text.replace("\n", "\r\n")
    if trailing and not text.endswith(("\n", "\r\n")):
        text += "\r\n" if crlf else "\n"
    return text


def _write_atomic(path, text, tries=6):
    import time
    tmp = os.path.join(os.path.dirname(path),
                       ".%s.tmp-%d" % (os.path.basename(path), os.getpid()))
    with open(tmp, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    last = None
    for i in range(tries):
        try:
            os.replace(tmp, path)
            return
        except OSError as exc:          # indexer / scanner lock on Windows
            last = exc
            time.sleep(0.4 * (i + 1))
    try:
        os.unlink(tmp)
    except OSError:
        pass
    raise last


def _parse_annotations(values):
    out = {}
    for v in values or []:
        if "=" not in v:
            raise SystemExit("--annotate expects ID=TEXT, got %r" % v)
        rid, text = v.split("=", 1)
        out[rid.strip()] = text.strip()
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--hub", default=HUB, help="hub JSON to read/write")
    ap.add_argument("--check", action="store_true",
                    help="verify only; exit 1 if any published DSR does not reproduce")
    ap.add_argument("--only", nargs="*", default=None,
                    help="restrict the re-mint to these row ids")
    ap.add_argument("--reason", default=DEFAULT_REASON,
                    help="why the ledger moved (stored on each changed row)")
    ap.add_argument("--annotate", action="append", default=[],
                    metavar="ID=TEXT",
                    help="append TEXT to that row's status_source (idempotent); use for "
                         "a stale cause that was not the cost restatement")
    ap.add_argument("--artifact", default=ARTIFACT)
    ap.add_argument("--no-write", action="store_true",
                    help="do everything except rewrite the hub")
    a = ap.parse_args()

    with open(a.hub, "r", encoding="utf-8") as fh:
        payload = json.load(fh)

    before = dsr_mint.audit_payload(payload)
    print("hub: %s" % a.hub)
    print("published evidence.dsr rows: %d; reproduce: %d; residual: %d"
          % (before["rows_with_published_dsr"], before["rows_reproduced"],
             before["residual_rows"]))
    for r in before["residual"]:
        print("  residual %-30s N=%s published %s recomputed %s delta %s n=%s"
              % (r["strategy_id"], r["n_trials"], r["published"], r["recomputed"],
                 r["delta"], r["n"]))
    if before["sr0_mismatches"]:
        print("  dsr_sr0 mismatches: %d" % len(before["sr0_mismatches"]))

    if a.check:
        if before["residual_rows"] or before["sr0_mismatches"]:
            print("BLOCKED: evidence.dsr does not reproduce from its own ledger")
            return 1
        print("OK: every published evidence.dsr reproduces from its own ledger")
        return 0

    notes = _parse_annotations(a.annotate)
    before_sha = _sha(a.hub)
    result = dsr_mint.remint_payload(payload, reason=a.reason, only=a.only)
    applied_notes = dsr_mint.annotate_status_source(payload, notes)
    after = dsr_mint.audit_payload(payload)

    changed = result["changed"]
    print("re-minted %d of %d ledger rows" % (len(changed), result["checked"]))
    for c in changed:
        print("  %-30s %s -> %s (n=%d, N=%d)"
              % (c["id"], c["before"]["dsr"], c["after"]["dsr"],
                 c["n"], c["n_trials"]))
    if applied_notes:
        print("status_source annotated: %s" % ", ".join(applied_notes))

    if after["residual_rows"] or after["sr0_mismatches"]:
        print("REFUSING TO WRITE: post-mint audit still has %d residual / %d sr0 mismatch"
              % (after["residual_rows"], len(after["sr0_mismatches"])))
        return 1

    # Write even when no VALUE moved: the mint also stamps the disclosure
    # fields (dsr_basis / dsr_v / dsr_sd / dsr_n / dsr_impl / dsr_at_n), and a
    # hub that predates them must receive them or the DSR is unreproducible
    # (docs/DSR_PBO_CONTRACT.md: V, SD, N and construction beside every count).
    if not a.no_write:
        # A re-mint rewrites row evidence, so the hub's freshness field must move
        # with it; tools/check_hub_freshness.py fails a rewrite that leaves the old
        # stamp behind (the a84cb76 shape).
        HF.advance(payload)
        indent, crlf, trailing = _shape(a.hub)
        _write_atomic(a.hub, _dump_like(payload, indent, crlf, trailing))
        after_sha = _sha(a.hub)
    else:
        after_sha = before_sha

    if not a.no_write:
        os.makedirs(os.path.dirname(a.artifact), exist_ok=True)
        artifact = {
            "schema": "hub-dsr-remint/v1",
            "tool": "tools/remint_hub_dsr.py",
            "generated_at": dsr_mint._now(),
            "reason": a.reason,
            "hub": {"path": os.path.relpath(a.hub, ROOT).replace("\\", "/"),
                    "sha256_before": before_sha, "sha256_after": after_sha},
            "reconciliation_before": before,
            "reconciliation_after": after,
            "checked": result["checked"],
            "residual_rows_repaired": before["residual_rows"],
            "rows_changed": len(changed),
            "note": ("rows_changed can exceed residual_rows_repaired: a value inside "
                     "the 2e-4 rounding tolerance is also rewritten to its exact "
                     "recomputation. Re-running this tool on the repaired hub is a no-op."),
            "changes": changed,
            "status_source_annotations": notes,
        }
        with open(a.artifact, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(artifact, fh, indent=1, ensure_ascii=True)
            fh.write("\n")
        print("wrote %s" % a.artifact)

    print("reconciliation after: %d/%d reproduce, %d residual"
          % (after["rows_reproduced"], after["rows_with_published_dsr"],
             after["residual_rows"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
