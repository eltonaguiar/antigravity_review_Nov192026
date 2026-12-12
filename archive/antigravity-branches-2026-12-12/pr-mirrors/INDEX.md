# PR-mirror branches — 2026-12-12

Two branches whose only unique commit was a merge of main into an old PR branch.
`git format-patch` prints nothing for a merge, so these are plain diffs against main.
Restore with `git apply`:

```
gunzip -c <file>.diff.gz | git apply -3
```

| branch | source SHA | size |
|---|---|---|
| `pr/1580` | `0c05f45d86c6` | 17 KB |
| `pr/1634` | `10b0276a6b84` | 19 KB |
