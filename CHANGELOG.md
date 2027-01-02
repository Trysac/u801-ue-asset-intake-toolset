# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Decision record 0006: function by function comparison with the official toolsets of Unreal Engine 5.8.4. It only proposes; no function changed.
- Provenance records accept the C1 v2 optional fields (`sha256`, `asset`, `commercial_use`, `cost`) and the export sums cost per service and unit with decimal arithmetic; ships `schemas/c1-asset-provenance.v2.schema.json`.
- In-editor smoke test now starts with a Toolset Registry step (AssetIntakeTools and its 6 functions plus the three sibling toolsets), writes path-scrubbed `evidence-*.json`, and a docs test keeps documentation in line with the saved evidence.

### Fixed

- The smoke test asserts the names the engine registry reports (class names, not plugin names).
- Docs state the smoke run of 2027-01-01 in Unreal Editor 5.8.4, with its JSON in `evidence/`.
- Writing a provenance record blanks the optional tags of the previous one, so an old cost no longer stays in the export
- `sha256`, `asset` and `cost.service` are validated as strictly as the C1 v2 contract; the schema copy is the original


## [0.2.0] - 2026-11-08

### Added

- Unreal plugin `plugin/AssetIntakeToolset/` (Python only): `AssetIntakeTools` toolset registered in the Toolset Registry with six documented tools.
- `mcp` module: flat parameters, JSON string results with `summary` first, errors returned as data.
- Post-import normalization (`ImportOptions`): Nanite auto/on/off, box collision, material instance, texture size cap.
- `compat` module: prefers `StaticMeshEditorSubsystem` and the renamed collision enum, falls back to the legacy library.
- `tools/build_plugin.py` (plugin zip with the vendored package), `tests/ue_smoke.py` (in-editor check), `skill/SKILL.md`, ADR 0003.

### Changed

- `docs/AGENT_USAGE.md` describes real `call_tool` usage; `docs/TESTING.md` lists the in-editor acceptance steps.

## [0.1.0] - 2026-11-08

### Added

- Add pure asset-intake core (naming, Nanite, manifest, validation, provenance) and an Unreal adapter with dry-run defaults, batch cursors and non-destructive fixes.
- Initial project structure from the factory utility template.
