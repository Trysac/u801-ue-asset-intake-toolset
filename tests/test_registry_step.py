"""The registry step and the evidence helpers of tests/ue_smoke.py, driven with a fake unreal."""

import importlib.util
import json
import re
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

SCRIPT = Path(__file__).parent / "ue_smoke.py"
FUNCTIONS = [
    "import_static_mesh",
    "import_batch",
    "validate_assets",
    "fix_assets",
    "write_provenance",
    "export_provenance_log",
]
TOOLSETS = ["AssetIntakeToolset", "CaptureToolset", "RenderProfilesToolset", "PerfProbeToolset"]


@pytest.fixture()
def smoke(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    monkeypatch.setitem(sys.modules, "unreal", None)
    spec = importlib.util.spec_from_file_location("ue_smoke_under_test", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def payload(
    drop_function: str | None = None,
    drop_toolset: str | None = None,
    qualified: bool = True,
) -> list[dict[str, Any]]:
    sets = []
    for name in TOOLSETS:
        if name == drop_toolset:
            continue
        full = f"pkg.toolsets.mod.{name}" if qualified else name
        tools = FUNCTIONS if name == "AssetIntakeToolset" else ["do_it"]
        sets.append(
            {
                "name": full,
                "description": "localized text",
                "tools": [{"name": f"{full}.{t}"} for t in tools if t != drop_function],
            }
        )
    return sets


def fake_unreal(data: Any) -> SimpleNamespace:
    raw = data if isinstance(data, str) else json.dumps(data)
    return SimpleNamespace(
        ToolsetRegistry=SimpleNamespace(get_all_toolset_json_schemas=lambda: raw),
        SystemLibrary=SimpleNamespace(get_engine_version=lambda: "5.8.4-test"),
    )


def test_all_present_passes(smoke: ModuleType) -> None:
    step = smoke.registry_step(fake_unreal(payload()))
    assert step["step"] == "registry"
    assert step["ok"] is True
    assert step["result"]["missing"] == []
    assert "error" not in step


def test_unqualified_names_pass(smoke: ModuleType) -> None:
    assert smoke.registry_step(fake_unreal(payload(qualified=False)))["ok"] is True


def test_removed_function_fails_naming_it(smoke: ModuleType) -> None:
    step = smoke.registry_step(fake_unreal(payload(drop_function="import_batch")))
    assert step["ok"] is False
    assert "AssetIntakeToolset.import_batch" in step["error"]


def test_missing_toolset_fails_naming_it(smoke: ModuleType) -> None:
    for name in TOOLSETS:
        step = smoke.registry_step(fake_unreal(payload(drop_toolset=name)))
        assert step["ok"] is False
        assert name in step["error"]


def test_odd_shapes_are_tolerated(smoke: ModuleType) -> None:
    data = [*payload(), "junk", {"name": 3}, {"name": "x.Other", "tools": "no"}]
    data.append({"name": "x.Strs", "tools": ["a.b", 7]})
    assert smoke.registry_step(fake_unreal(data))["ok"] is True


@pytest.mark.parametrize("raw", ["not json", "{}", "null"])
def test_unreadable_registry_fails(smoke: ModuleType, raw: str) -> None:
    step = smoke.registry_step(fake_unreal(raw))
    assert step["ok"] is False
    assert "Toolset Registry" in step["error"]


def test_registry_without_api_fails(smoke: ModuleType) -> None:
    step = smoke.registry_step(SimpleNamespace())
    assert step["ok"] is False


def test_run_smoke_runs_registry_first_and_continues(smoke: ModuleType, tmp_path: Path) -> None:
    fake = fake_unreal(payload(drop_function="fix_assets"))
    report = smoke.run_smoke(fake, tmp_path, "a" * 40, "2026-01-01T00:00:00Z")
    assert report["steps"][0]["step"] == "registry"
    assert report["steps"][0]["ok"] is False
    assert len(report["steps"]) > 5
    names = [s["step"] for s in report["steps"]]
    assert names.index("registry") < names.index("toolset module imports")
    assert (tmp_path / "Smoke" / "u801-ue-asset-intake-toolset.json").is_file()
    files = list((tmp_path / "Smoke").glob("evidence-*.json"))
    assert len(files) == 1
    text = files[0].read_text(encoding="utf-8")
    data = json.loads(text)
    for key in ("repo", "commit", "engine", "date", "passed", "total", "steps"):
        assert key in data
    assert data["commit"] == "a" * 40
    assert data["engine"] == "5.8.4-test"
    assert data["total"] == len(data["steps"])
    assert not re.search(r"\b[A-Za-z]:[\\/]", text)
    assert chr(92) * 2 not in text
    assert "/Users/" not in text
    assert "/home/" not in text


def test_engine_unknown_is_null(smoke: ModuleType, tmp_path: Path) -> None:
    fake = SimpleNamespace(
        ToolsetRegistry=SimpleNamespace(get_all_toolset_json_schemas=lambda: "[]")
    )
    report = smoke.run_smoke(fake, tmp_path, None, "2026-01-01T00:00:00Z")
    assert report["engine"] is None


def test_scrub_removes_paths(smoke: ModuleType) -> None:
    bs = chr(92)
    samples = [
        "C:" + bs + "Users" + bs + "bob" + bs + "x.py",
        bs * 2 + "srv" + bs + "share" + bs + "a",
        'File "/home/runner/a.py", line 3',
        "see /Users/bob/project/file.txt now",
        "D:/work/x",
    ]
    for sample in samples:
        out = smoke.scrub_text(sample)
        assert not re.search(r"\b[A-Za-z]:[\\/]", out)
        assert bs not in out
        assert "/Users/" not in out and "/home/" not in out
        assert "<path>" in out
    assert smoke.scrub_text("/Game/Imported/SM_Cube") == "/Game/Imported/SM_Cube"
    assert smoke.scrub_text("https://example.test/a") == "https://example.test/a"


def test_scrub_removes_paths_with_spaces(smoke: ModuleType) -> None:
    for sample in (
        'File "C:\\Users\\Bob Lee\\my game\\x y.py", line 3',
        "cannot open C:/Users/Bob Lee/my game/x.py",
        "cannot open /home/bob lee/my game/x.py",
        "cannot open \\\\server\\Bob Lee\\x.py",
    ):
        out = smoke.scrub_text(sample)
        assert "<path>" in out
        for leaked in ("Bob", "bob", "Lee", "lee", "game", "server", "x.py", "y.py"):
            assert leaked not in out, out
    assert smoke.scrub_text('File "C:/a b/x.py", line 3') == 'File "<path>", line 3'


def test_scrub_recurses(smoke: ModuleType) -> None:
    out = smoke.scrub({"a": ["/home/x/y", 3, {"/Users/q/z": None}], "b": (True, "ok")})
    assert out == {"a": ["<path>", 3, {"<path>": None}], "b": [True, "ok"]}


def test_read_commit_environment(smoke: ModuleType) -> None:
    sha = "b" * 40
    assert smoke.read_commit(None, {"FABRICA_COMMIT": sha}) == sha
    assert smoke.read_commit(None, {"GITHUB_SHA": sha.upper()}) == sha
    assert smoke.read_commit(None, {"FABRICA_COMMIT": "nothex"}) is None


def test_read_commit_from_git_files(smoke: ModuleType, tmp_path: Path) -> None:
    git = tmp_path / ".git"
    (git / "refs" / "heads").mkdir(parents=True)
    sha = "c" * 40
    (git / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    assert smoke.read_commit(tmp_path, {}) is None
    (git / "refs" / "heads" / "main").write_text(sha + "\n", encoding="utf-8")
    assert smoke.read_commit(tmp_path, {}) == sha
    (git / "refs" / "heads" / "main").unlink()
    (git / "packed-refs").write_text(f"# pack\n{sha} refs/heads/main\n", encoding="utf-8")
    assert smoke.read_commit(tmp_path, {}) == sha
    (git / "HEAD").write_text("d" * 40 + "\n", encoding="utf-8")
    assert smoke.read_commit(tmp_path, {}) == "d" * 40


def test_acceptance_files_exist() -> None:
    root = SCRIPT.parent.parent
    for rel in ("tests/test_registry_step.py", "tests/test_docs_match_evidence.py", "uv.lock"):
        assert (root / rel).is_file()


def test_read_commit_without_git(smoke: ModuleType, tmp_path: Path) -> None:
    assert smoke.read_commit(tmp_path, {}) is None
