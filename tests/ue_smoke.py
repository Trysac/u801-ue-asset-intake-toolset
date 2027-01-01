"""In-editor smoke test (NOT collected by pytest). Run inside Unreal Editor 5.8 with the plugins on.

Output Log > Cmd > Python:  py "<repo>/tests/ue_smoke.py"
It writes two files under ``<Project>/Saved/Smoke/``:

* ``u801-ue-asset-intake-toolset.json``: one entry per step (unchanged shape).
* ``evidence-u801-ue-asset-intake-toolset.json``: repo, commit, engine, date, passed, total and
  steps, with every local path scrubbed. A person copies this file into ``evidence/``.

The first step, ``registry``, checks the Toolset Registry before anything else is imported.
It creates assets only under /Game/__Smoke_AssetIntake__ (delete that folder by hand afterwards);
it never deletes anything.
"""

import importlib
import json
import os
import re
import time
import traceback
from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    unreal: Any = importlib.import_module("unreal")
except ImportError:  # imported by pytest outside the editor: helpers only, no run
    unreal = None

FOLDER = "/Game/__Smoke_AssetIntake__"
REPO = "u801-ue-asset-intake-toolset"
REQUIRED_TOOLSETS: Mapping[str, tuple[str, ...]] = {
    "AssetIntakeToolset": (
        "import_static_mesh",
        "import_batch",
        "validate_assets",
        "fix_assets",
        "write_provenance",
        "export_provenance_log",
    ),
    "CaptureToolset": (),
    "RenderProfilesToolset": (),
    "PerfProbeToolset": (),
}
CUBE_OBJ = """o SmokeCube
v -50 -50 0
v 50 -50 0
v 50 50 0
v -50 50 0
v -50 -50 100
v 50 -50 100
v 50 50 100
v -50 50 100
f 1 2 3 4
f 5 8 7 6
f 1 5 6 2
f 2 6 7 3
f 3 7 8 4
f 5 1 4 8
"""
PROVENANCE = {
    "origin": "in_engine",
    "tool": "ue_smoke.py",
    "plan": "n/a",
    "prompt_ref": "",
    "license": "MIT",
    "source_url": "",
    "created_at": "2026-11-10T00:00:00Z",
}

# A path may hold spaces ("C:/Users/Ann Lee/x.py"): inside quotes it runs to the closing quote,
# elsewhere to the last "/" on the line plus one word. Removing too much is safe, too little is not.
_START = r"(?:\b[A-Za-z]:/|(?<![:\w/])//|/(?:Users|home)/)"
_QUOTED = re.compile(r"(?<=[\"'])" + _START + r"[^\"'\n]*")
_BARE = re.compile(_START + r"(?:[^/<>\"'\n]*/)*[^\s<>\"']*")
_SHA = re.compile(r"^[0-9a-f]{40}$")


def scrub_text(text: str) -> str:
    """Replace drive, UNC, /Users/ and /home/ paths and every backslash in ``text``."""
    text = text.replace(chr(92), "/")
    return _BARE.sub("<path>", _QUOTED.sub("<path>", text))


def scrub(value: Any) -> Any:
    """Return a copy of a JSON-like value with every string passed through scrub_text."""
    if isinstance(value, str):
        return scrub_text(value)
    if isinstance(value, dict):
        return {scrub_text(str(k)): scrub(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [scrub(v) for v in value]
    return value


def read_commit(repo_root: Path | None, environ: Mapping[str, str]) -> str | None:
    """Return the commit from FABRICA_COMMIT/GITHUB_SHA or the .git files; None when unknown."""
    for key in ("FABRICA_COMMIT", "GITHUB_SHA"):
        candidate = environ.get(key, "").strip().lower()
        if _SHA.match(candidate):
            return candidate
    if repo_root is None:
        return None
    git = repo_root / ".git"
    try:
        head = (git / "HEAD").read_text(encoding="utf-8").strip()
        if head.startswith("ref: "):
            ref = head[5:].strip()
            ref_file = git / ref
            head = ""
            if ref_file.is_file():
                head = ref_file.read_text(encoding="utf-8").strip()
            elif (git / "packed-refs").is_file():
                for line in (git / "packed-refs").read_text(encoding="utf-8").splitlines():
                    parts = line.split(" ")
                    if len(parts) == 2 and parts[1] == ref:
                        head = parts[0]
    except OSError:
        return None
    return head if _SHA.match(head) else None


def _index(data: Any) -> dict[str, set[str]]:
    """Map last-segment toolset names to the set of last-segment tool names."""
    if not isinstance(data, list):
        raise ValueError("registry payload is not a list")
    index: dict[str, set[str]] = {}
    for entry in data:
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
            continue
        tools = index.setdefault(entry["name"].rsplit(".", 1)[-1], set())
        raw_tools = entry.get("tools")
        for tool in raw_tools if isinstance(raw_tools, list) else []:
            name = tool.get("name") if isinstance(tool, dict) else tool
            if isinstance(name, str):
                tools.add(name.rsplit(".", 1)[-1])
    return index


def registry_step(unreal_mod: Any) -> dict[str, Any]:
    """Check the Toolset Registry for the four toolsets and the 6 AssetIntakeToolset functions."""
    started = time.time()
    step: dict[str, Any] = {"step": "registry"}
    try:
        payload = unreal_mod.ToolsetRegistry.get_all_toolset_json_schemas()
        registered = _index(json.loads(payload))
    except Exception as exc:  # any failure reading the registry fails the step
        step["ok"] = False
        step["error"] = f"cannot read the Toolset Registry: {type(exc).__name__}"
    else:
        missing: list[str] = []
        for toolset, tools in REQUIRED_TOOLSETS.items():
            if toolset not in registered:
                missing.append(toolset)
                continue
            missing.extend(f"{toolset}.{t}" for t in tools if t not in registered[toolset])
        step["ok"] = not missing
        step["result"] = {"registered": sorted(registered), "missing": missing}
        if missing:
            step["error"] = "not registered: " + ", ".join(missing)
    step["seconds"] = round(time.time() - started, 3)
    return step


def _mcp() -> Any:
    from ue_asset_intake_toolset import mcp

    return mcp


def _compat() -> Any:
    from ue_asset_intake_toolset import compat

    return compat


def run_smoke(unreal_mod: Any, saved_dir: Path, commit: str | None, date: str) -> dict[str, Any]:
    """Run every step, write the raw report and the scrubbed evidence, return the report."""
    out_dir = saved_dir / "Smoke"
    out_dir.mkdir(parents=True, exist_ok=True)
    cube = out_dir / "smoke_cube.obj"
    cube.write_text(CUBE_OBJ, encoding="utf-8")
    results: list[dict[str, Any]] = [registry_step(unreal_mod)]

    def step(name: str, fn: Callable[[], Any]) -> None:
        started = time.time()
        try:
            value = fn()
            parsed = json.loads(value) if isinstance(value, str) else value
            ok = not (isinstance(parsed, dict) and "error" in parsed)
            results.append({"step": name, "ok": ok, "result": parsed})
        except Exception:  # the smoke test records every failure instead of stopping
            results.append({"step": name, "ok": False, "error": traceback.format_exc()[-2000:]})
        results[-1]["seconds"] = round(time.time() - started, 3)

    step(
        "api: static mesh",
        lambda: {"api": type(_compat().static_mesh_api(unreal_mod)).__name__},
    )
    step(
        "api: collision enum",
        lambda: {"box": str(_compat().box_collision_shape(unreal_mod))},
    )
    step(
        "toolset module imports",
        lambda: {"module": importlib.import_module("asset_intake_toolset_mcp").__name__},
    )
    step("dry run import", lambda: _mcp().import_static_mesh(unreal_mod, str(cube), FOLDER))
    step(
        "real import",
        lambda: _mcp().import_static_mesh(
            unreal_mod,
            str(cube),
            FOLDER,
            "SmokeCube",
            provenance_json=json.dumps(PROVENANCE),
            dry_run=False,
        ),
    )
    step("validate", lambda: _mcp().validate_assets(unreal_mod, FOLDER))
    step(
        "fix dry run",
        lambda: _mcp().fix_assets(
            unreal_mod,
            json.dumps(
                [{"fix": "toggle_nanite", "asset": f"{FOLDER}/SM_SmokeCube", "enabled": True}]
            ),
        ),
    )
    step("export provenance", lambda: _mcp().export_provenance_log(unreal_mod, FOLDER, "json"))

    try:
        engine: str | None = str(unreal_mod.SystemLibrary.get_engine_version())
    except Exception:
        engine = None
    passed = sum(1 for r in results if r["ok"])
    report = {
        "repo": REPO,
        "engine": engine,
        "passed": passed,
        "total": len(results),
        "steps": results,
    }
    (out_dir / f"{REPO}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    evidence = scrub(
        {
            "repo": REPO,
            "commit": commit,
            "engine": engine,
            "date": date,
            "passed": passed,
            "total": len(results),
            "steps": results,
        }
    )
    (out_dir / f"evidence-{REPO}.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    return report


def main() -> None:
    """Entry point inside the editor."""
    try:
        root: Path | None = Path(__file__).resolve().parent.parent
    except NameError:
        root = None
    date = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    saved = Path(unreal.Paths.project_saved_dir())
    report = run_smoke(unreal, saved, read_commit(root, os.environ), date)
    unreal.log(
        f"[smoke] {REPO}: {report['passed']}/{report['total']} ok -> "
        f"{saved / 'Smoke'} (evidence-{REPO}.json)"
    )


if unreal is not None:
    main()
