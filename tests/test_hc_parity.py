#!/usr/bin/env python3
"""
HC gate parity test: asserts JS getHcGateParams() == Python get_hc_gate_params()
key-by-key. Both read config/hc_gate_params.json as single source of truth,
shallow-merging over embedded defaults.
"""
import json
import re
import sys
from copy import deepcopy
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CONFIG = REPO / "config" / "hc_gate_params.json"
JS_PATH = REPO / "audit_dashboard" / "hc_filter.js"
PY_PATH = REPO / "tools" / "hc_gates_python.py"


def shallow_merge(base, over):
    out = dict(base)
    if not over:
        return out
    for k, v in over.items():
        if k == "_doc":
            continue
        out[k] = v
    return out


def js_embedded_defaults():
    """Extract HC_GATE_PARAMS_EMBEDDED from hc_filter.js."""
    text = JS_PATH.read_text(encoding="utf-8")
    m = re.search(r"var HC_GATE_PARAMS_EMBEDDED\s*=\s*(\{[\s\S]*?\n\});", text)
    if not m:
        raise ValueError("Could not find HC_GATE_PARAMS_EMBEDDED in " + str(JS_PATH))
    import subprocess
    r = subprocess.run(
        ["node", "-e",
         f"const obj = ({m.group(1)}); console.log(JSON.stringify(obj));"],
        capture_output=True, text=True, timeout=15)
    if r.returncode != 0:
        raise RuntimeError(f"Node.js eval failed: {r.stderr}")
    return json.loads(r.stdout.strip())


def js_params():
    embedded = js_embedded_defaults()
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    return shallow_merge(embedded, {k: v for k, v in config.items() if k != "_doc"})


def py_params():
    import importlib.util
    spec = importlib.util.spec_from_file_location("hc_gates_python", str(PY_PATH))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.reset_hc_gate_params_cache()
    return mod.get_hc_gate_params()


def main():
    jp = js_params()
    pp = py_params()

    jk, pk = set(jp), set(pp)
    only_js = sorted(jk - pk)
    only_py = sorted(pk - jk)
    mismatches = {k: (jp[k], pp[k]) for k in (jk & pk) if jp[k] != pp[k]}

    assert not only_js, f"Keys only in JS: {only_js}"
    assert not only_py, f"Keys only in Python: {only_py}"
    assert not mismatches, f"Mismatched keys: {mismatches}"

    print(f"PASS: JS and Python gate params identical ({len(jp)} keys)")


if __name__ == "__main__":
    main()
