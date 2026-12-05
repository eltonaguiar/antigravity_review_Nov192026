#!/usr/bin/env python3
"""Syntax-gate every inline <script> block in docs/**/*.html with `node --check`.

Extracts the text content of each inline (no src=) script tag, writes it to a
temp file, and runs `node --check` on it. Any syntax error fails the run with
exit code 1. External scripts (<script src=...>) and non-JavaScript payload
types (application/json, text/template, ...) are skipped.

Usage:
    python3 PLAN/tools/js_lint.py [FILE...]     # default: all docs/**/*.html
"""

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT_RE = re.compile(r"<script\b([^>]*)>(.*?)</script>", re.DOTALL | re.IGNORECASE)
ATTR_RE = re.compile(r"([a-zA-Z0-9-]+)\s*=\s*\"([^\"]*)\"", re.IGNORECASE)

# Content types that are data/template payloads, not JavaScript to execute.
SKIP_TYPES = {
    "application/json",
    "application/ld+json",
    "text/template",
    "text/x-template",
    "text/html",
    "text/plain",
}


def extract_inline_scripts(html: str) -> list[tuple[str, bool]]:
    """Return [(script_source, is_module)] for every inline script block."""
    blocks = []
    for match in SCRIPT_RE.finditer(html):
        attrs = dict(ATTR_RE.findall(match.group(1)))
        # External script: nothing inline to syntax-check.
        if "src" in attrs:
            continue
        script_type = attrs.get("type", "text/javascript").lower().strip()
        bare_type = script_type.split(";")[0].strip()
        if bare_type in SKIP_TYPES:
            continue
        content = match.group(2)
        if not content.strip():
            continue
        # type="module" (or bare "module") => parse as an ES module.
        is_module = bare_type == "module"
        blocks.append((content, is_module))
    return blocks


def check_file(path: Path, node: str) -> tuple[bool, list[str]]:
    """Check one HTML file. Returns (ok, messages)."""
    try:
        html = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return False, [f"  {path}: not UTF-8 decodable"]

    blocks = extract_inline_scripts(html)
    if not blocks:
        return True, [f"  {path}: no inline scripts to check"]

    ok = True
    messages = [f"  {path}: {len(blocks)} inline script block(s)"]
    for idx, (source, is_module) in enumerate(blocks, start=1):
        suffix = ".mjs" if is_module else ".js"
        with tempfile.NamedTemporaryFile(
            "w", suffix=suffix, encoding="utf-8", delete=False
        ) as tmp:
            tmp.write(source)
            tmp_path = tmp.name
        try:
            proc = subprocess.run(
                [node, "--check", tmp_path],
                capture_output=True,
                text=True,
            )
            if proc.returncode == 0:
                messages.append(f"    block {idx}: OK")
            else:
                ok = False
                messages.append(f"    block {idx}: SYNTAX ERROR")
                if proc.stderr.strip():
                    messages.append("      " + proc.stderr.strip().replace("\n", "\n      "))
        finally:
            os.unlink(tmp_path)
    return ok, messages


def main() -> int:
    node = os.environ.get("NODE_BIN", "node")
    if sys.argv[1:]:
        paths = [Path(a) for a in sys.argv[1:]]
    else:
        paths = sorted(Path("docs").rglob("*.html"))

    all_ok = True
    checked = 0
    for path in paths:
        if not path.is_file():
            print(f"NOT FOUND: {path}")
            all_ok = False
            continue
        checked += 1
        ok, messages = check_file(path, node)
        for line in messages:
            print(line)
        if not ok:
            all_ok = False

    print(f"\n{checked} file(s) checked")
    if not all_ok:
        print("JS LINT FAILED")
        return 1
    print("JS LINT PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
