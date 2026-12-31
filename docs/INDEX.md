# Asset pipeline — documentation index

Every document for this project lives under `docs/`. Base governing (agent-state) docs are in
`docs/governance/` and are gitignored. This map is the entry point; a new doc must be added here in
the same change (`~/.pi/agent/docs/DOC_PROTOCOL.md`).

## Owner docs (current method and state)

| doc | owns |
|---|---|
| `PIPELINE.md` | current method, decisions, scope and capability state |
| `BAR.md` | the measured 2009 DoW2 acceptance bar and the one-command gate |
| `ENGINE_TESTING.md` | how the combat renderer is proved: test layers, per-element gates, negative controls, limits |
| `IMPLEMENTATION_SPEC.md` | ordered implementation stages and stop conditions |
| `AUDIT.md` | evidence, corrections and remaining gaps of the component-method correction |
| `REFERENCE.md` | measured inputs, historical observations and primary standards |
| `TRAPS.md` | trap ledger: symptom → cause → gate (checked by `tools/trap_audit.py --strict`) |
| `BOARD.md` | board, map grammar and prefab method |
| `GENERATION.md` | generation routes (ChatGPT Plus), the 168-entry material library, concept-material registry |
| `ASSET_SPEC.md` | delivery policy and measurement scope (machine data: `asset_spec.json`) |
| `AUDIO_PIPELINE.md` | licensed libraries (archived), SFX design, mixing, delivery |
| `HISTORY.md` | superseded material — **not current instructions** |

Generated reviewer briefs (`docs/governance/Frontiermodelhelp.md`, `…_core.md`) are built from the
owners above by `tools/build_frontier_brief.py`; never edit them by hand.

## Governance (`docs/governance/`, gitignored)

| doc | owns |
|---|---|
| `AGENTS.md` | rules, method, gates, documentation owners |
| `FACTS.md` | certified state and dated session ledger (top = current) |
| `TODO.md` | work register |
| `KNOWN-ISSUES.md` | recorded defects |
| `PIPELINE_REVIEW_BRIEF.md` | historical review brief |
| `Frontiermodelhelp.md`, `Frontiermodelhelp_core.md` | generated reviewer briefs |

## Related (outside this repo)

- Harness-wide rules: `~/.pi/agent/AGENTS.md` · documentation law: `~/.pi/agent/docs/DOC_PROTOCOL.md`
- Workstation archive, disk report, 2026-12-22 audit: `../../docs/governance/`
- Game docs: `../../Imperium-of-Ash/docs/INDEX.md`
