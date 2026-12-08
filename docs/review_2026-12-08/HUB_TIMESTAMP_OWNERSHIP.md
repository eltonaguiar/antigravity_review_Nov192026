# The hub's clocks: who owns each one, and why identity beats time

Status: implemented 2026-12-08 (`tools/hub_freshness.py`,
`tools/check_hub_freshness.py`, `tests/test_hub_freshness.py`).
Artifact: `docs/strategies_hub.json`.

## Symptom

Commit `a84cb76` (2026-12-08T01:57:23-05:00 = 06:57Z) shipped the seven class
panels and recomputed **every** row's `benchmark` block, added
`class_benchmarks` for 10 classes, and dropped `"SPY used"` from 234 rows to 0.
The same commit added a stamp:

```json
"regenerated_at": "2026-12-08T06:53:11+00:00"
```

The hub on `origin/main` then still read:

```json
"generated_at": "2026-12-08T00:26:58+00:00"
```

So the file's content was newer than the only top-level date it published, and
the FTE source (`generated_at` `2026-12-08T05:31:04Z`) looked **newer** than the
review mirror. Anything sorting or filtering hubs by `generated_at`, or a gate
comparing the two repos' stamps, concluded the review side was older - the
opposite of the facts.

## Correction to the report that opened this card

`regenerated_at` was **not** lost or clobbered. It was, and still is, nested at
`benchmark_provenance.regenerated_at`, and it is present on `origin/main` at
`a84cb76`:

```
benchmark_provenance.regenerated_at = 2026-12-08T06:53:11+00:00
top-level generated_at              = 2026-12-08T00:26:58+00:00
```

The "field vanished" reading came from checking the **top-level** key set. The
defect is real, but it is an ordering bug between writers plus a field nobody
reads - not a lost write.

## The ordering bug, named

| writer | what it rewrites | stamps it set before this fix |
| --- | --- | --- |
| `tools/mirror_upstream_ledger.py` | adopts upstream ledger deltas into the hub's rows | `generated_at` (run time), `mirror.mirrored_at` |
| `tools/regen_class_benchmarks.py` | every row's `benchmark`, `class_benchmarks`, `class_performance[*].benchmark` | `benchmark_provenance.regenerated_at` only |
| `tools/gate_pbo_dsr.py --repair` | row `status` on a failed PBO/DSR claim | `gate_applied_at` only |

The mirror is idempotent: with no ledger delta it exits without writing, so
`generated_at` is **not a heartbeat** - it only moves when rows are adopted.
The class-benchmark regen rewrites the benchmark half of the same file and
stamped a clock inside a sub-dict. Run the regen after a mirror and the content
is newer than `generated_at` with no top-level field saying so. That is exactly
`a84cb76`.

## Field ownership (do not infer it)

| field | owner | meaning |
| --- | --- | --- |
| `generated_at` | `tools/mirror_upstream_ledger.py` | the ledger-mirror run that last adopted upstream rows. Which ledger content this is; **not** a rewrite clock. |
| `regenerated_at` | `hub_freshness.advance()` (`tools/hub_freshness.py`) | **freshness**. Every content-mutating rewrite calls it. Monotonic: `max(previous, generated_at, now)`. |
| `gate_applied_at` | `tools/gate_pbo_dsr.py --repair` | when a CANDIDATE claim failed the PBO/DSR gate and was demoted. Absent until a repair happens. |
| `gate_rerun_at` | no in-repo producer | stamped by hand when the gate was re-run (commit `9da87c5`). Provenance only - never read it as freshness. If a writer is added, it must own it here. |
| `benchmark_provenance.regenerated_at` | `tools/regen_class_benchmarks.py` | the class-benchmark recompute; must be `<=` the top-level `regenerated_at`. |

### Where the stamp lives matters as much as the stamp

`generated_at` is the second key in the file, ~55 bytes in. A writer that
assigns `regenerated_at` after loading the hub used to append it **after 40 MB
of rows** - carried, but invisible to the two readers that matter: the state
page probes the served hub with `Range: bytes=0-262143`
(`tools/build_state.py: SERVED_HUB_HEAD`), and a human reads the first screen.

`hub_freshness.advance()` therefore calls `order_stamps()`, which keeps the
stamp block (`generated_at`, `regenerated_at`, `gate_applied_at`,
`gate_rerun_at`) together at the head of the document. JSON key order carries
no meaning and `content_digest()` sorts keys, so this is not a content change -
`test_stamp_block_sits_at_the_head_of_the_document` and
`test_published_hub_freshness_is_inside_the_served_head_window` pin it.

Consumers that display "how new is this artifact" must read
`hub_freshness.freshness(doc)` (i.e. `regenerated_at`, falling back to
`generated_at` only for pre-field documents), not `generated_at` directly.

`regenerated_at` invariant, asserted by `tests/test_hub_freshness.py` and
`tools/check_hub_freshness.py`:

```
regenerated_at >= generated_at
regenerated_at >= benchmark_provenance.regenerated_at
content changed  =>  regenerated_at strictly advanced
```

A rewrite whose clock is behind an existing stamp keeps the newer value rather
than publishing a regression; a pure re-stamp (no content change) is allowed.

## Identity, not time

The hub already carried the strongest signal in the artifact:
`benchmark_provenance.generator_commit`, `generator_blob_sha1`, `map_sha256` and
a sha256 per panel. Consumers comparing two hubs must compare that identity, not
`generated_at` across two repositories (two clocks, two writers).

`tools/hub_identity_pins.json` records the expected identity.
`tools/check_hub_freshness.py` fails when the hub's provenance differs from the
pins, when the map/panel hashes do not re-derive from committed bytes, or (with
`--base origin/main`) when content changed without the stamp advancing.

```
python tools/check_hub_freshness.py                     # gate
python tools/check_hub_freshness.py --base origin/main  # + rewrite check
python tools/check_hub_freshness.py --pin               # after a deliberate change
```

`generator_commit` is an FTE commit. It is verified the same way any git object
is: `git -C <fte> rev-parse <commit>:tools/strategy_hub.py` must equal
`generator_blob_sha1` (it does for `327c7dac...` -> `ecbde159...`).

### A second defect found while wiring the identity gate

The first vintage of `benchmark_provenance` hashed **raw working-tree bytes**.
The recorded `map_sha256` and panel hashes reproduce on a Windows checkout
(CRLF, `autocrlf=true`) and match **no committed blob** - a Linux CI checkout
reads LF and re-derives different hashes. An identity field must be
checkout-independent, so the tools now hash LF-normalised bytes (CRLF folded to
LF), and the shipped provenance was re-stated under that definition
(`tools/regen_class_benchmarks.py --rehash`). The generator identity
(`generator_commit`, `generator_blob_sha1`) is unchanged: only the input-hash
definition moved.

## Applying this to the next writer

Any new tool that rewrites `docs/strategies_hub.json` must:

1. call `hub_freshness.advance(hub)` before the write (monotonic; never hand-set);
2. write with `hub_freshness.write_like(path, hub)` so the JSON shape on disk is
   preserved (the hub is indent=1, ~1.5M lines; an indent=2 rewrite is noise);
3. if it owns a provenance clock of its own, keep it inside
   `benchmark_provenance` and let the top-level field be the outer bound.
