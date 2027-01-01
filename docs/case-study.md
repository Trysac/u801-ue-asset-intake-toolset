# Case study: u801-ue-asset-intake-toolset

Status: figures marked `PROVISIONAL (no id)` until `figures.json` (E1) assigns an `id`.

## 1. Problem and baseline

Agents importing AI-generated meshes and textures into UE 5.8 leave wrong names, scale, Nanite, collision and texture sizes and no license provenance (README, Problem). Each fix is manual editor work.

Baseline: Epic's documentation states that Unreal MCP "is Experimental" and runs tool calls one at a time on the game thread (S1), so each step an agent repeats by hand is serial editor work. No manual time baseline was measured for this repo.

## 2. Success measure (defined before building)

Toolset for: asset intake (import, validate, normalize 3D assets and textures, provenance log). Measure: validation of a manifest and an imported asset returns a machine-readable verdict; every import leaves a provenance entry; path confinement rejects paths outside the project. Factory run budget and scope are in `docs/PROJECT.md` (Objective, Scope, dated 2026-11-08).

## 3. First deliverable and why

Pure core first (naming, Nanite decision, manifest and asset validation, provenance rendering, path confinement): it is testable without the editor, and the adapter takes the `unreal` module as an argument so a fake can replace it.

## 4. Measured result

| Figure | Value | Where measured | id |
|---|---|---|---|
| Tests passing | 51 | test suite run in this repo, 2026-12-13, Windows, Python via uv (`docs/TESTING.md`) | PROVISIONAL (no id) |
| Factory API cost | USD 1.2471 | `docs/PROJECT.md` "Factory run" table, Anthropic list prices | PROVISIONAL (no id) |

All four toolsets (u801-u804) together: USD 4.52, 4 of 4 merged (factory STATE B10). Per-repo costs sum to 4.5226.

## 5. How to verify

```
git clone https://github.com/Trysac/u801-ue-asset-intake-toolset
cd u801-ue-asset-intake-toolset
uv run python scripts/check.py
```

`scripts/check.py` runs every gate, tests included (`docs/TESTING.md`). Public repository (MIT). Install steps for the Unreal plugin are in `README.md`. No video or editor demo yet.

## 6. Known limits

- Tested inside Unreal Editor `5.8.4-58902052+++UE5+Release-5.8` on Windows on 2027-01-01, with the four toolsets of this family installed together: 9/9 smoke steps passed (`evidence/evidence-2027-01-01.json`). Not tested: other engine versions, packaged builds, other operating systems, and real meshes and textures from external generators (the smoke run imports a generated cube). CI itself runs against a fake `unreal` module.
- Unreal MCP is documented by Epic as experimental; APIs and data formats may change (S1). The toolset targets UE 5.8; the page read on 2026-12-13 is the 5.9 documentation (S1 note).
- Plugin packaging for distribution needs Miguel (factory STATE B10).
- No manual-build baseline was measured; there is no claim of being faster than a person.
- Cost is the factory's recorded API spend at list prices, not total effort (human hours: pending measurement).
- The bare test runner command fails at collection (`ModuleNotFoundError: No module named 'tests'`, 2 errors, 2026-12-13); invoking it as `python -m` passes.

## 7. Short version (CV / LinkedIn)

Built an MCP toolset for Unreal Engine 5.8: asset intake (import, validate, normalize 3D assets and textures, provenance log). Pure tested core plus a thin adapter over the `unreal` module; 51 tests, USD 1.2471 of factory API spend (provisional figures, no id yet). Smoke run in Unreal Editor 5.8.4 on 2027-01-01: 9/9 steps.
