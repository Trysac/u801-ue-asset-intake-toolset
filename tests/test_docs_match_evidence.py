"""Docs may claim an engine test only as far as the evidence saved in evidence/ proves it."""

import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
MARKER = "Not tested inside Unreal yet"
ROOT_DOC = "docs/root-docs-update.md"
_CLAIM = re.compile(
    r"\b(tested|verified|validated|confirmed)\b[^.\n]{0,60}\b(unreal|ue ?5|editor|engine)\b"
    r"|\b(tested|verified)\s+(successfully|green|ok)\b",
    re.IGNORECASE,
)
# Only a negation right before the verb cancels a claim: "tested successfully, no issues" is a claim.
_NEGATED = re.compile(
    r"\b(?:not|never)\s+(?:yet\s+)?(?:been\s+)?(?:tested|verified|validated|confirmed)\b",
    re.IGNORECASE,
)


def claims(text: str) -> list[str]:
    """Return the sentences that assert a successful engine test."""
    found = []
    for sentence in re.split(r"(?<=[.!?])\s+|\n", text):
        if _CLAIM.search(_NEGATED.sub("", sentence)):
            found.append(sentence.strip())
    return found


def is_green(evidence: Mapping[str, Any]) -> bool:
    """True when the registry step came first, every step is ok and passed equals total."""
    steps = evidence.get("steps")
    if not isinstance(steps, list) or not steps:
        return False
    if not all(isinstance(s, dict) and s.get("ok") is True for s in steps):
        return False
    if steps[0].get("step") != "registry":
        return False
    return evidence.get("passed") == evidence.get("total") == len(steps)


def check_docs(docs: Mapping[str, str], evidence: Mapping[str, Mapping[str, Any]]) -> list[str]:
    """Return the problems found between the docs and the evidence files."""
    problems: list[str] = []
    all_claims = [(n, c) for n, t in docs.items() for c in claims(t)]
    if not evidence:
        if not any(MARKER in t for t in docs.values()):
            problems.extend(f"{n}: engine claim without evidence: {c}" for n, c in all_claims)
        return problems
    for name, ev in evidence.items():
        if is_green(ev):
            root_doc = docs.get(ROOT_DOC, "")
            for key in ("engine", "date"):
                if not ev.get(key) or str(ev[key]) not in root_doc:
                    problems.append(f"{ROOT_DOC} must state the {key} of {name}")
            if not re.search(r"not tested", root_doc, re.IGNORECASE):
                problems.append(f"{ROOT_DOC} must state what was not tested ({name})")
        else:
            problems.extend(f"{n}: claim contradicts failed {name}: {c}" for n, c in all_claims)
    return problems


def load_docs() -> dict[str, str]:
    docs_dir = ROOT / "docs"
    return {
        p.relative_to(ROOT).as_posix(): p.read_text(encoding="utf-8")
        for p in sorted(docs_dir.rglob("*.md"))
    }


def load_evidence() -> dict[str, Mapping[str, Any]]:
    folder = ROOT / "evidence"
    if not folder.is_dir():
        return {}
    return {
        p.name: json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))
    }


GREEN = {"engine": "5.8.4", "date": "2026-12-30T10:00:00Z", "passed": 2, "total": 2}
GREEN["steps"] = [{"step": "registry", "ok": True}, {"step": "validate", "ok": True}]
RED = {"engine": "5.8.4", "date": "d", "passed": 1, "total": 2}
RED["steps"] = [{"step": "registry", "ok": False}, {"step": "validate", "ok": True}]


def test_repository_docs_match_evidence() -> None:
    assert check_docs(load_docs(), load_evidence()) == []


def test_no_evidence_with_marker_passes() -> None:
    docs = {"docs/a.md": f"{MARKER}. The toolset was tested in Unreal."}
    assert check_docs(docs, {}) == []


def test_no_evidence_without_claim_passes() -> None:
    assert check_docs({"docs/a.md": "Plain text about imports."}, {}) == []


def test_no_evidence_with_claim_and_no_marker_fails() -> None:
    docs = {"docs/a.md": "The toolset was tested successfully in Unreal 5.8."}
    assert check_docs(docs, {}) != []


def test_negated_sentence_is_not_a_claim() -> None:
    assert claims("Not tested inside Unreal yet.") == []
    assert claims("It was verified in the editor.") != []
    assert claims("The toolset was tested successfully, no issues found.") != []
    assert claims("Tested in Unreal 5.8; not tested in packaged builds.") != []


def test_green_evidence_needs_engine_date_and_gaps() -> None:
    ev = {"e.json": GREEN}
    assert len(check_docs({ROOT_DOC: "nothing"}, ev)) == 3
    good = {ROOT_DOC: "Engine 5.8.4 on 2026-12-30T10:00:00Z. Not tested: packaging."}
    assert check_docs(good, ev) == []


def test_green_evidence_without_engine_fails() -> None:
    ev = {"e.json": {**GREEN, "engine": None}}
    assert check_docs({ROOT_DOC: "2026-12-30T10:00:00Z Not tested: x"}, ev) != []


def test_failed_evidence_rejects_success_claims() -> None:
    ev = {"e.json": RED}
    bad = {"docs/a.md": "The toolset was tested successfully."}
    assert check_docs(bad, ev) != []
    ok = {"docs/a.md": "The registry step failed; not tested successfully."}
    assert check_docs(ok, ev) == []


def test_is_green_edge_cases() -> None:
    assert is_green(GREEN)
    assert not is_green(RED)
    assert not is_green({"steps": []})
    assert not is_green({"steps": "x"})
    assert not is_green({**GREEN, "passed": 1})
    steps = [{"step": "validate", "ok": True}, {"step": "registry", "ok": True}]
    assert not is_green({**GREEN, "steps": steps})
    assert not is_green({**GREEN, "steps": [{"step": "validate", "ok": True}] * 2})
