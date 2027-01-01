# Root documentation update

The root `README.md`, `llms.txt` and `AGENTS.md` are outside the paths this change may write.
The maintainer copies the text below into them.

## Status line (all three files)

Not tested inside Unreal yet. The in-editor smoke test exists, but no evidence file is saved in
`evidence/`, so no engine claim is made.

## README.md: section "In-editor smoke test"

Run the smoke script inside the editor with all four plugins installed in one project:

```
py "<repo>/tests/ue_smoke.py"
```

The first step, `registry`, reads the Toolset Registry and fails unless `AssetIntakeToolset` is
registered with `import_static_mesh`, `import_batch`, `validate_assets`, `fix_assets`,
`write_provenance` and `export_provenance_log`, and unless `CaptureToolset`,
`RenderProfilesToolset` and `PerfProbeToolset` are registered too. The other steps run even when one
step fails. The script writes `Saved/Smoke/evidence-u801-ue-asset-intake-toolset.json` with repo,
commit, engine, date, passed, total and steps; local paths are scrubbed. A person copies that file
into `evidence/`.

## llms.txt

```
Smoke evidence: tests/ue_smoke.py writes Saved/Smoke/evidence-*.json; copies live in evidence/.
Engine status: Not tested inside Unreal yet.
```

## AGENTS.md (row for the folder map)

| `evidence/` | JSON written by `tests/ue_smoke.py` inside the editor and copied here by a person. Never create or edit these files by hand. |

Also add to Conventions: docs may only claim an engine result that a file in `evidence/` proves;
`tests/test_docs_match_evidence.py` enforces it.

## When evidence exists

After a person copies an all-green evidence file into `evidence/`, replace the status line with the
engine, the date, passed over total, and the list of what was not tested (for example other engine
versions, packaged builds and real meshes from external generators). If any step failed, keep the
status line and list the failed steps instead.
