# Failure evidence

A failed `tools/build_unit.py` stage writes here automatically:

```
reports/failures/<utc-timestamp>-<stage>/
  failure.json   stage, gate failures, exit code, exact command, git rev, output tail
  output.txt     the same output tail as text
```

This is tracked deliberately. The point is that the next session reads what broke instead of
re-running the build to find out — the pattern that produced the rediscovery commits recorded in
`docs/DEVELOPMENT.md` §21. Renders are **not** copied here (they are regenerable from the `.blend`,
and `output/` is gitignored); `failure.json` names the paths instead.

Add a row to `docs/TRAPS.md` for any failure that has happened twice, and name the gate that now
catches it. `python3 tools/trap_audit.py` reports how many rows are still ungated.
