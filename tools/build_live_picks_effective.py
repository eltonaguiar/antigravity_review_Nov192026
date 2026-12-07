#!/usr/bin/env python3
"""Build the corrected (derived) live-picks view from the live tracker.

The live file (`docs/data/live_picks_tracker.json`) is written by another seat whose
writer refreshes marks but not structure. This builder is therefore STRICTLY
read-only with respect to that file:

  * it records the SHA-256 of the live file before it is read,
  * derives the view in memory,
  * re-checks the SHA-256 before the atomic replace,
  * and aborts (exit 3) if a single byte of the live file moved while the build ran.

The output is the `live-picks-effective/v2` view defined in
`docs/data/LIVE_PICKS_SCHEMA.md`; the derivation itself lives in exactly one place
(`tools/verify_live_picks_effective.py::derive_book`), which is also the verifier.

Usage
  python tools/build_live_picks_effective.py --check                 # is the artifact current?
  python tools/build_live_picks_effective.py                         # rebuild from the pinned ref
  python tools/build_live_picks_effective.py --source live           # rebuild from current marks
  python tools/build_live_picks_effective.py --source live --stdout  # print, write nothing
  python tools/build_live_picks_effective.py --source file --file X.json --out Y.json

Exit codes
  0  built / check passed
  1  --check found the artifact out of date with the requested source
  2  an input could not be read
  3  the live file changed while the build ran (refusing to publish a torn view)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE_REL = "docs/data/live_picks_tracker.json"
ARTIFACT_REL = "docs/data/live_picks_effective.json"
PINNED_REF = "a892cac"

FIXED_BY = [
    "PK-1 rows-vs-legs: excluded[] holds the null-entry USD basket row, n_rows - n_excluded == n_legs",
    "PK-2 SPY: by_instrument collapses 3 legs to 1 instrument at 27.273% (equal-notional)",
    "PK-3 stop breach: action = EXIT iff mark_px <= stop_px on the daily close",
    "PK-4 intraday: action_basis names the close the action was decided on",
    "PK-5 cash hurdle: excess_vs_cash_pp against the single cash_hurdle object",
]
NEXT_ACTION = (
    "Owning seat: treat this file as read-only. Refresh marks in "
    "docs/data/live_picks_tracker.json and re-run this builder; do not re-shape the book."
)


# ------------------------------------------------------------------ helpers
def git_bin() -> str:
    native = r"C:\Program Files\Git\cmd\git.exe"
    return native if os.path.exists(native) else "git"


def sha256_bytes(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def sha256_file(path: str) -> str:
    with open(path, "rb") as fh:
        return sha256_bytes(fh.read())


def load_spec_impl(root: str):
    """Import the single derivation, bound to `root`.

    live_picks_book.py is the canonical module; verify_live_picks_effective.py is the
    fallback for trees that predate the extraction. Both expose derive_book(source).
    """
    tools_dir = os.path.join(root, "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    try:
        import live_picks_book as impl  # noqa: E402
    except ImportError:
        import verify_live_picks_effective as impl  # noqa: E402

    if hasattr(impl, "ROOT"):
        impl.ROOT = root
    if hasattr(impl, "SOURCE_PATH"):
        impl.SOURCE_PATH = os.path.join(root, "docs", "data", "live_picks_tracker.json")
    return impl


def structural_signature(source: dict) -> dict:
    """Structure = the legs' identities + the exclusion set. Marks are NOT structure."""
    picks = source.get("picks") or []
    priced = []
    excluded = []
    for row in picks:
        entry = row.get("entry_px")
        if isinstance(entry, (int, float)) and not isinstance(entry, bool):
            priced.append(f"{row.get('symbol')}|{row.get('strategy')}|{entry}")
        else:
            excluded.append(str(row.get("symbol")))
    return {
        "n_rows": len(picks),
        "n_legs": len(priced),
        "legs": sorted(priced),
        "excluded": sorted(excluded),
    }


def structure_sha256(signature: dict) -> str:
    return sha256_bytes(json.dumps(signature, sort_keys=True).encode("utf-8"))


def resolve_source(kind: str, root: str, ref: str, file_path: str | None):
    """Return (source_object, raw_bytes, provenance_label)."""
    if kind == "pinned":
        rel = SOURCE_REL.replace(os.sep, "/")
        out = subprocess.run([git_bin(), "show", f"{ref}:{rel}"], cwd=root,
                             capture_output=True)
        if out.returncode != 0:
            raise SystemExit(_die(
                f"could not read {ref}:{rel} (shallow clone? fetch-depth: 0 required)\n"
                + out.stderr.decode("utf-8", "replace").strip()))
        blob = out.stdout
        label = f"git {ref}"
    elif kind == "live":
        path = os.path.join(root, SOURCE_REL)
        with open(path, "rb") as fh:
            blob = fh.read()
        label = "working tree"
    elif kind == "file":
        if not file_path:
            raise SystemExit(_die("--source file requires --file PATH"))
        with open(file_path, "rb") as fh:
            blob = fh.read()
        label = file_path
    else:  # pragma: no cover - argparse restricts
        raise SystemExit(_die(f"unknown source kind {kind!r}"))
    try:
        return json.loads(blob), blob, label
    except json.JSONDecodeError as exc:
        raise SystemExit(_die(f"source is not JSON: {exc}"))


def _die(msg: str) -> int:
    print(msg, file=sys.stderr)
    return 2


def build(root: str, source: dict, raw: bytes, provenance: dict) -> dict:
    impl = load_spec_impl(root)
    view = impl.derive_book(source)
    sig = structural_signature(source)
    view["source"] = SOURCE_REL
    view["source_ref"] = provenance["ref"]
    view["source_file_sha256"] = sha256_bytes(raw)
    view["source_structure_sha256"] = structure_sha256(sig)
    view["structure"] = sig
    view["why_derived"] = (
        "The live tracker is written by a marks-only refresher. This is a derived, "
        "non-mutating view built from it; the builder never writes the live file."
    )
    view["fixed_by"] = FIXED_BY
    view["next_action_for_owner"] = NEXT_ACTION
    return view


def comparable(view: dict) -> dict:
    """Drop the wall-clock field so two builds of the same source compare equal."""
    out = json.loads(json.dumps(view))
    out.pop("generated", None)
    return out


# ------------------------------------------------------------------ main
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--root", default=ROOT, help="repo root (default: this tool's parent)")
    ap.add_argument("--source", choices=("pinned", "live", "file"), default="pinned")
    ap.add_argument("--ref", default=PINNED_REF, help=f"git ref for --source pinned ({PINNED_REF})")
    ap.add_argument("--file", help="JSON source when --source file")
    ap.add_argument("--out", default=None, help=f"output path (default {ARTIFACT_REL})")
    ap.add_argument("--stdout", action="store_true", help="print the view, write nothing")
    ap.add_argument("--check", action="store_true", help="exit 1 if the artifact is not current")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    root = os.path.abspath(args.root)
    out_path = os.path.abspath(
        args.out or os.path.join(root, "docs", "data", "live_picks_effective.json")
    )
    live_path = os.path.join(root, SOURCE_REL)

    if os.path.realpath(out_path) == os.path.realpath(live_path):
        return _die("refusing to write the derived view over the live tracker")

    live_before = sha256_file(live_path) if os.path.exists(live_path) else None

    source, raw, label = resolve_source(args.source, root, args.ref, args.file)
    provenance = {
        "ref": args.ref if args.source == "pinned" else (
            "working-tree" if args.source == "live" else args.file
        )
    }
    view = build(root, source, raw, provenance)

    if args.stdout:
        print(json.dumps(view, indent=2))
        return 0

    book = view["book"]
    if not args.quiet:
        print(f"source      : {label} (as_of {view.get('source_as_of')})")
        print(f"derived     : {book['n_legs']} legs / {book['n_instruments']} instruments / "
              f"mean {book['mean_pnl_pct']}% / {book['n_exit']} EXIT")

    if args.check:
        try:
            with open(out_path, encoding="utf-8") as fh:
                current = json.load(fh)
        except OSError as exc:
            print(f"FAIL check: artifact unreadable ({exc})")
            return 1
        if current.get("schema") != view.get("schema"):
            print(f"FAIL check: artifact schema {current.get('schema')!r} != "
                  f"{view.get('schema')!r} (rebuild required)")
            return 1
        if comparable(current) != comparable(view):
            print("FAIL check: artifact is not the view this source produces "
                  "(run without --check to rebuild)")
            for key in ("source_as_of",):
                if current.get(key) != view.get(key):
                    print(f"  {key}: artifact {current.get(key)!r} -> source {view.get(key)!r}")
            return 1
        print("OK check: artifact is current for this source")
        return 0

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".live_picks_effective.", suffix=".tmp",
                               dir=os.path.dirname(out_path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(view, fh, indent=1)
            fh.write("\n")
        if live_before is not None:
            live_now = sha256_file(live_path)
            if live_now != live_before:
                print("ABORT: the live tracker changed while the view was built "
                      f"({live_before[:12]} -> {live_now[:12]}); nothing was written.",
                      file=sys.stderr)
                return 3
        os.replace(tmp, out_path)
        tmp = None
    finally:
        if tmp and os.path.exists(tmp):
            os.unlink(tmp)

    if live_before is not None and sha256_file(live_path) != live_before:
        print("ABORT: the live tracker changed during the write; the live file was NOT "
              "written by this tool, but the view may be torn.", file=sys.stderr)
        return 3

    if not args.quiet:
        print(f"wrote       : {os.path.relpath(out_path, root)} "
              f"({os.path.getsize(out_path)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
