#!/usr/bin/env python3
"""Compatibility entry point for the anchor gate. It holds NO canon.

The anchor canon lives in exactly one file in this repository:
``tools/ci_anchor_gate.py`` - a byte-for-byte vendored copy of FTE's
``tools/ci_anchor_gate.py`` (the authority). See
``tools/shared_modules_authority.json`` and
``tests/test_shared_module_authority.py``.

This module used to carry a second copy of ``CANONICAL`` and it silently went
stale: PC-09 still carried the superseded SPY-proxy stamp after the
2026-12-08 correction, so the gate rejected the corrected hub and would have
passed the regression it exists to catch. The copies diverged because nothing compared them, and
``tests/test_class_benchmark_regeneration.py`` put this directory FIRST on
``sys.path`` (two ``insert(0, ...)`` calls), so the stale copy was the one that
ran. It now re-exports the authority and delegates ``__main__`` to it: a canon
edit belongs in tools/, never here.

Deprecated: call ``python tools/ci_anchor_gate.py <hub> [flags]`` instead. The
shim stays so existing callers keep working; deleting it is safe once nothing
references this path.
"""

import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
AUTHORITY = os.path.join(ROOT, "tools", "ci_anchor_gate.py")

_spec = importlib.util.spec_from_file_location("_ci_anchor_gate_authority", AUTHORITY)
if _spec is None or _spec.loader is None:  # pragma: no cover - a missing authority is fatal
    raise ImportError("anchor gate authority is missing: %s" % AUTHORITY)
_gate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_gate)

CANONICAL = _gate.CANONICAL
AUTHORITY_CHANGED = _gate.AUTHORITY_CHANGED
TOLERANCE = _gate.TOLERANCE
canon = _gate.canon
canon_banner = _gate.canon_banner
canon_document = _gate.canon_document
load_hub = _gate.load_hub
check_anchors = _gate.check_anchors
check_ann_method = _gate.check_ann_method
check_fwd_window = _gate.check_fwd_window
check_oos_rows = _gate.check_oos_rows
check_bench_method = _gate.check_bench_method
print_table = _gate.print_table


if __name__ == "__main__":
    _gate.main()
