# Smoke test starts with a Toolset Registry check and docs follow saved evidence

Status: accepted (generated, pending human review)

## Context

The in-editor smoke test imported the toolset module directly, so it could pass without the toolsets being registered, and nothing tied documentation claims to an actual engine run. The four sibling plugins must be registered together in one project.

## Decision

tests/ue_smoke.py runs a 'registry' step first. It reads unreal.ToolsetRegistry.get_all_toolset_json_schemas(), matches toolset and tool names on their last dot-separated segment (never descriptions, which are localized) and fails naming anything missing, while the remaining steps still run. The script also writes a path-scrubbed evidence JSON with repo, commit, engine, date, passed, total and steps. Its logic lives in importable functions (the script only runs when unreal is importable) so pytest can drive it with a fake unreal. A docs test compares docs/ with evidence/: with no evidence docs must say 'Not tested inside Unreal yet' or make no engine claim; green evidence requires engine, date and untested areas in docs/root-docs-update.md; failed evidence forbids success claims.

## Consequences

Toolset registration problems are caught before any other step and named in the result. Evidence is only ever produced by the editor run and copied by a person. Docs cannot overstate results, at the cost of a heuristic sentence-level claim detector that may need tuning. The root README, llms.txt and AGENTS.md need a manual copy from docs/root-docs-update.md.
