"""Tests for the C1 v2 provenance fields and cost sums."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from ue_asset_intake_toolset.core.errors import IntakeError
from ue_asset_intake_toolset.core.provenance import (
    Cost,
    Provenance,
    cost_totals,
    render_provenance,
)

SCHEMA = Path(__file__).resolve().parents[1] / "schemas" / "c1-asset-provenance.v2.schema.json"
SHA = "a" * 64


def v1() -> dict[str, Any]:
    return {
        "origin": "generated",
        "tool": "tool",
        "plan": "p",
        "prompt_ref": "r",
        "license": "MIT",
        "source_url": "https://example.com",
        "created_at": "2025-01-02T03:04:05Z",
    }


def cost(
    amount: Any = 1.5, unit: str = "USD", service: str = "svc", basis: str = "invoice"
) -> dict[str, Any]:
    return {"amount": amount, "unit": unit, "service": service, "basis": basis}


def prov(**extra: Any) -> Provenance:
    return Provenance.from_dict({**v1(), **extra})


def rejects(**extra: Any) -> None:
    with pytest.raises(IntakeError) as err:
        prov(**extra)
    assert err.value.code == "invalid_manifest"


def test_v1_record_read_unchanged() -> None:
    p = Provenance.from_dict(v1())
    assert p.to_dict() == v1()
    assert not p.has_optional()


def test_full_v2_roundtrip() -> None:
    data = {**v1(), "sha256": SHA, "asset": "a/b.fbx", "commercial_use": "yes", "cost": cost()}
    assert Provenance.from_dict(data).to_dict() == data


def test_cost_null_amount_unknown_basis() -> None:
    p = prov(cost=cost(None, basis="unknown"))
    assert p.cost is not None and p.cost.amount is None
    assert p.to_dict()["cost"]["amount"] is None


@pytest.mark.parametrize(
    "bad",
    [
        {"amount": 1, "unit": "USD", "service": "s"},
        {**cost(), "extra": 1},
        "x",
        cost(unit="EUR"),
        cost(-1),
        cost(float("nan")),
        cost(float("inf")),
        cost(True),
        cost("3"),
        cost(basis="guess"),
        cost(5, basis="unknown"),
        cost(service=""),
        cost(service=3),
    ],
)
def test_bad_cost(bad: Any) -> None:
    rejects(cost=bad)


def test_cost_direct_decimal_and_bad_types() -> None:
    assert Cost.from_dict(cost(Decimal("2"))).amount == Decimal("2")
    with pytest.raises(IntakeError):
        Cost(1.5, "USD", "s", "invoice")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "extra",
    [
        {"sha256": "abc"},
        {"sha256": "g" * 64},
        {"sha256": "A" * 64},
        {"asset": "a:b"},
        {"asset": "a\nb"},
        {"cost": cost(service="s" * 121)},
        {"sha256": 5},
        {"asset": ""},
        {"asset": "a/../b"},
        {"asset": "C:/x"},
        {"asset": "a\\b"},
        {"asset": "/abs"},
        {"asset": 3},
        {"commercial_use": "maybe"},
        {"commercial_use": True},
        {"tool": "t" * 121},
        {"other": 1},
    ],
)
def test_bad_optional(extra: dict[str, Any]) -> None:
    rejects(**extra)


def test_direct_bad_cost_type() -> None:
    with pytest.raises(IntakeError):
        Provenance("generated", "t", "p", "r", "l", "u", "2025-01-01", cost={})  # type: ignore[arg-type]


def test_non_mapping_and_bad_origin_and_date() -> None:
    with pytest.raises(IntakeError):
        Provenance.from_dict([])
    rejects(origin="x")
    rejects(created_at="nope")


def test_totals_decimal_pairs_and_unknown() -> None:
    recs = [
        prov(cost=cost(0.1, service="b")),
        prov(cost=cost(0.2, service="b")),
        prov(cost=cost(3, "credits", "b")),
        prov(cost=cost(None, "credits", "a", "unknown")),
        prov(cost=cost(None, "USD", "b", "unknown")),
        prov(cost=cost(2, "credits", "c")),
        prov(cost=cost(4, "credits", "c")),
        prov(),
    ]
    assert cost_totals(recs) == [
        {"service": "a", "unit": "credits", "total": None, "unknown_count": 1},
        {"service": "b", "unit": "USD", "total": "0.3", "unknown_count": 1},
        {"service": "b", "unit": "credits", "total": "3", "unknown_count": 0},
        {"service": "c", "unit": "credits", "total": "6", "unknown_count": 0},
    ]


def test_render_without_optional_is_v1_layout() -> None:
    rows = [("/Game/B", prov()), ("/Game/A", prov())]
    out = render_provenance(rows, "csv")
    assert next(csv.reader(io.StringIO(out))) == ["asset", *v1().keys()]
    assert isinstance(json.loads(render_provenance(rows, "json")), list)
    md = render_provenance(rows, "md")
    assert "Cost totals" not in md and "Asset ref" not in md
    assert out.index("/Game/A") < out.index("/Game/B")


def test_render_cost_all_formats() -> None:
    rows = [
        ("/Game/A", prov(cost=cost(1.25), asset="x/y.png", sha256=SHA, commercial_use="no")),
        ("/Game/B", prov(cost=cost(None, basis="unknown"))),
    ]
    data = json.loads(render_provenance(rows, "json"))
    assert data["records"][0]["asset"] == "/Game/A"
    assert data["records"][0]["asset_ref"] == "x/y.png"
    assert data["records"][0]["cost"]["amount"] == 1.25
    assert data["cost_totals"] == [
        {"service": "svc", "unit": "USD", "total": "1.25", "unknown_count": 1}
    ]
    out = render_provenance(rows, "csv")
    assert "cost_amount" in out and "svc,USD,1.25,1" in out
    md = render_provenance(rows, "md")
    assert "| svc | USD | 1.25 | 1 |" in md and "Amount" in md
    null_md = render_provenance([("/A", rows[1][1])], "md")
    assert "| svc | USD | null | 1 |" in null_md
    null_csv = render_provenance([("/A", rows[1][1])], "csv")
    assert "svc,USD,,1" in null_csv


def test_optional_without_cost_keeps_json_list() -> None:
    data = json.loads(render_provenance([("/A", prov(asset="q.png"))], "json"))
    assert data[0]["asset"] == "/A" and data[0]["asset_ref"] == "q.png"


def test_escaping_of_service() -> None:
    rows = [("/A", prov(cost=cost(1, service="=cmd|x")))]
    assert "'=cmd|x" in render_provenance(rows, "csv")
    assert "=cmd\\|x" in render_provenance(rows, "md")


def test_bad_format_and_too_many() -> None:
    with pytest.raises(IntakeError):
        render_provenance([], "xml")
    many = [(str(i), prov()) for i in range(10001)]
    with pytest.raises(IntakeError):
        render_provenance(many, "json")


def test_acceptance_literal_files_exist() -> None:
    root = Path(__file__).resolve().parents[1]
    for name in ("provenance.csv", "provenance.json", "provenance.md"):
        assert (root / "tests" / "golden" / name).is_file()
    assert (root / "schemas/c1-asset-provenance.v2.schema.json").is_file()


def test_acceptance_literals_golden_and_helpers() -> None:
    from ue_asset_intake_toolset.core import provenance as mod

    assert mod._csv_safe("=x").startswith("'")
    assert mod._md_cell("a|b") == "a\\|b"


@pytest.mark.parametrize("fmt", ["csv", "json", "md"])
def test_no_optional_matches_golden(fmt: str) -> None:
    here = Path(__file__).parent
    data = json.loads((here / "fixtures" / "provenance" / "assets.json").read_text("utf-8"))
    rows = [(p, Provenance.from_dict(t)) for p, t in data.items() if t]
    golden = here / "golden" / f"provenance.{fmt}"
    assert golden.exists()
    assert render_provenance(rows, fmt) == golden.read_text("utf-8")


def test_cost_tag_roundtrip() -> None:
    from tests.fakes.unreal import FakeUnreal
    from ue_asset_intake_toolset import export_provenance_log, write_provenance

    ue = FakeUnreal()
    ue.add_asset("/Game/X/SM_A")
    full = prov(sha256=SHA, asset="a/b.fbx", commercial_use="yes", cost=cost(1.25))
    write_provenance(ue, "/Game/X/SM_A", full, dry_run=False)
    out = json.loads(export_provenance_log(ue, "/Game/X", "json").content)
    assert out["records"][0]["cost"]["amount"] == 1.25
    assert out["cost_totals"][0]["total"] == "1.25"


def test_rewrite_without_optional_fields_drops_the_old_ones() -> None:
    from tests.fakes.unreal import FakeUnreal
    from ue_asset_intake_toolset import export_provenance_log, write_provenance

    ue = FakeUnreal()
    ue.add_asset("/Game/X/SM_A")
    full = prov(sha256=SHA, asset="a/b.fbx", commercial_use="yes", cost=cost(1.25))
    write_provenance(ue, "/Game/X/SM_A", full, dry_run=False)
    write_provenance(ue, "/Game/X/SM_A", prov(), dry_run=False)
    out = json.loads(export_provenance_log(ue, "/Game/X", "json").content)
    assert out == [{"asset": "/Game/X/SM_A", **v1()}]


def test_schema_is_the_contract_original() -> None:
    text = SCHEMA.read_text(encoding="utf-8").replace("\r\n", "\n")
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    assert digest == "bc2a6f0acf6c548bf921c1b38fde69f9fbb719ae6b9011c7070aed4d5ad43204"


def check(schema: dict[str, Any], value: Any) -> list[str]:
    """Minimal validator for the keywords used by the C1 v2 schema."""
    errs: list[str] = []
    types = schema.get("type")
    if types is not None:
        names = types if isinstance(types, list) else [types]
        ok = {
            "string": isinstance(value, str),
            "number": isinstance(value, (int, float)) and not isinstance(value, bool),
            "null": value is None,
            "object": isinstance(value, dict),
        }
        if not any(ok[n] for n in names):
            return ["type"]
    if "const" in schema and value != schema["const"]:
        errs.append("const")
    if "enum" in schema and value not in schema["enum"]:
        errs.append("enum")
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0) or len(value) > schema.get("maxLength", 10**9):
            errs.append("length")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errs.append("pattern")
    if isinstance(value, (int, float)) and value < schema.get("minimum", value):
        errs.append("minimum")
    if isinstance(value, dict):
        errs += [f"missing {k}" for k in schema.get("required", []) if k not in value]
        props = schema.get("properties", {})
        for k, v in value.items():
            if k in props:
                errs += check(props[k], v)
            elif schema.get("additionalProperties") is False:
                errs.append(f"extra {k}")
        if "if" in schema and not check(schema["if"], value):
            errs += check(schema["then"], value)
    return errs


def test_v2_record_matches_schema() -> None:
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    full = prov(sha256=SHA, asset="a/b.fbx", commercial_use="unknown", cost=cost(2))
    assert check(schema, full.to_dict()) == []
    assert check(schema, prov().to_dict()) == []
    unknown = prov(cost=cost(None, basis="unknown"))
    assert check(schema, unknown.to_dict()) == []
    bad = {**full.to_dict(), "asset": "a/../b"}
    assert check(schema, bad)
    bad_cost = {**full.to_dict(), "cost": cost(5, basis="unknown")}
    assert check(schema, bad_cost)
    assert check(schema, {**v1(), "extra": 1})
