"""Provenance records (contract C1 v1/v2) and their md / csv / json rendering."""

from __future__ import annotations

import csv
import io
import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal, cast

from .errors import IntakeError

Origin = Literal["generated", "in_engine", "sourced"]
ORIGINS = ("generated", "in_engine", "sourced")
FIELDS = ("origin", "tool", "plan", "prompt_ref", "license", "source_url", "created_at")
OPTIONAL_STRING_FIELDS = ("sha256", "asset", "commercial_use")
COMMERCIAL_USE = ("yes", "no", "unknown")
COST_KEYS = ("amount", "unit", "service", "basis")
COST_UNITS = ("USD", "credits")
COST_BASES = ("invoice", "list_price", "estimate", "unknown")
MAX_FIELD_LENGTH = 2000
MAX_TOOL_LENGTH = 120
MAX_SERVICE_LENGTH = 120
MAX_RECORDS = 10000
_SHA256 = re.compile(r"[0-9a-f]{64}")
_COLUMNS = ("asset", *FIELDS)
_EXTRA_COLUMNS = (
    "asset_ref",
    "sha256",
    "commercial_use",
    "cost_amount",
    "cost_unit",
    "cost_service",
    "cost_basis",
)
_MD_HEAD = ("Asset", "Origin", "Tool", "Plan", "Prompt", "License", "Source", "Created")
_MD_EXTRA = ("Asset ref", "SHA-256", "Commercial use", "Amount", "Unit", "Service", "Basis")
_TOTAL_HEAD = ("service", "unit", "total", "unknown_count")


def _bad(message: str) -> IntakeError:
    return IntakeError("invalid_manifest", message)


@dataclass(frozen=True)
class Cost:
    """What an asset cost. ``amount`` is None when unknown (only with basis unknown)."""

    amount: Decimal | None
    unit: str
    service: str
    basis: str

    def __post_init__(self) -> None:
        if self.amount is not None:
            if not isinstance(self.amount, Decimal) or not self.amount.is_finite():
                raise _bad("cost amount must be a finite number")
            if self.amount < 0:
                raise _bad("cost amount must not be negative")
        if self.unit not in COST_UNITS:
            raise _bad("cost unit must be USD or credits")
        if (
            not isinstance(self.service, str)
            or not self.service
            or len(self.service) > MAX_SERVICE_LENGTH
        ):
            raise _bad("cost service must be a string of 1 to 120 chars")
        if self.basis not in COST_BASES:
            raise _bad("cost basis is not allowed")
        if self.basis == "unknown" and self.amount is not None:
            raise _bad("cost basis unknown requires a null amount")

    def to_dict(self) -> dict[str, Any]:
        """Return the four cost keys; amount is a number or None."""
        amount = None if self.amount is None else float(self.amount)
        return {"amount": amount, "unit": self.unit, "service": self.service, "basis": self.basis}

    @classmethod
    def from_dict(cls, data: Any) -> Cost:
        """Build from a mapping with exactly amount, unit, service and basis."""
        if not isinstance(data, Mapping):
            raise _bad("cost must be an object")
        if set(data) != set(COST_KEYS):
            raise _bad("cost needs exactly amount, unit, service and basis")
        raw = data["amount"]
        amount: Decimal | None
        if raw is None:
            amount = None
        elif isinstance(raw, bool) or not isinstance(raw, (int, float, Decimal)):
            raise _bad("cost amount must be a number or null")
        else:
            amount = raw if isinstance(raw, Decimal) else Decimal(str(raw))
        return cls(amount, data["unit"], data["service"], data["basis"])


@dataclass(frozen=True)
class Provenance:
    """Where an asset came from. ``created_at`` is an ISO 8601 string.

    The optional C1 v2 fields default to None (absent).
    """

    origin: Origin
    tool: str
    plan: str
    prompt_ref: str
    license: str
    source_url: str
    created_at: str
    sha256: str | None = None
    asset: str | None = None
    commercial_use: str | None = None
    cost: Cost | None = None

    def __post_init__(self) -> None:
        if self.origin not in ORIGINS:
            raise _bad("provenance origin is not allowed")
        try:
            datetime.fromisoformat(self.created_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise _bad("created_at must be ISO 8601") from exc
        if self.sha256 is not None and not (
            isinstance(self.sha256, str) and _SHA256.fullmatch(self.sha256)
        ):
            raise _bad("sha256 must be 64 lowercase hex characters")
        if self.asset is not None:
            a = self.asset
            if (
                not isinstance(a, str)
                or not a
                or len(a) > MAX_FIELD_LENGTH
                or "\\" in a
                or ".." in a
                or a.startswith("/")
                or ":" in a
                or "\n" in a
            ):
                raise _bad("asset must be a relative path without .., a colon or a backslash")
        if self.commercial_use is not None and self.commercial_use not in COMMERCIAL_USE:
            raise _bad("commercial_use must be yes, no or unknown")
        if self.cost is not None and not isinstance(self.cost, Cost):
            raise _bad("cost must be a Cost")

    def to_dict(self) -> dict[str, Any]:
        """Return the C1 record: the seven fields plus the optional ones that are set."""
        out: dict[str, Any] = {f: str(getattr(self, f)) for f in FIELDS}
        for f in OPTIONAL_STRING_FIELDS:
            value = getattr(self, f)
            if value is not None:
                out[f] = value
        if self.cost is not None:
            out["cost"] = self.cost.to_dict()
        return out

    def has_optional(self) -> bool:
        """True when any C1 v2 optional field is set."""
        return any(getattr(self, f) is not None for f in (*OPTIONAL_STRING_FIELDS, "cost"))

    @classmethod
    def from_dict(cls, data: Any) -> Provenance:
        """Build from a mapping; missing v1 fields become empty strings."""
        if not isinstance(data, Mapping):
            raise _bad("provenance must be an object")
        allowed = (*FIELDS, *OPTIONAL_STRING_FIELDS, "cost")
        unknown = sorted(str(k)[:30] for k in data if k not in allowed)
        if unknown:
            raise _bad(f"unknown provenance keys: {unknown[:5]}")
        values: dict[str, str] = {}
        for field in FIELDS:
            value = data.get(field, "")
            if not isinstance(value, str) or len(value) > MAX_FIELD_LENGTH:
                raise _bad(f"provenance field {field} must be a string up to 2000 chars")
            values[field] = value
        if len(values["tool"]) > MAX_TOOL_LENGTH:
            raise _bad("provenance field tool must be up to 120 chars")
        optional: dict[str, str | None] = {}
        for field in OPTIONAL_STRING_FIELDS:
            value = data.get(field)
            if field in data and (not isinstance(value, str) or len(value) > MAX_FIELD_LENGTH):
                raise _bad(f"provenance field {field} must be a string up to 2000 chars")
            optional[field] = value if field in data else None
        cost = Cost.from_dict(data["cost"]) if "cost" in data else None
        return cls(
            origin=cast(Origin, values["origin"]),
            tool=values["tool"],
            plan=values["plan"],
            prompt_ref=values["prompt_ref"],
            license=values["license"],
            source_url=values["source_url"],
            created_at=values["created_at"],
            sha256=optional["sha256"],
            asset=optional["asset"],
            commercial_use=optional["commercial_use"],
            cost=cost,
        )


def cost_totals(records: Iterable[Provenance]) -> list[dict[str, Any]]:
    """Sum known amounts per (service, unit), ordered by service then unit.

    Amounts are added with ``Decimal``. A null amount is counted in ``unknown_count``
    and never added as 0; ``total`` is None when the pair has no known amount.
    """
    sums: dict[tuple[str, str], tuple[Decimal | None, int]] = {}
    for prov in records:
        if prov.cost is None:
            continue
        key = (prov.cost.service, prov.cost.unit)
        total, unknown = sums.get(key, (None, 0))
        if prov.cost.amount is None:
            unknown += 1
        else:
            total = prov.cost.amount if total is None else total + prov.cost.amount
        sums[key] = (total, unknown)
    return [
        {
            "service": s,
            "unit": u,
            "total": None if t is None else format(t, "f"),
            "unknown_count": n,
        }
        for (s, u), (t, n) in sorted(sums.items())
    ]


def _csv_safe(cell: str) -> str:
    return "'" + cell if cell and cell[0] in "=+-@\t\r" else cell


def _md_cell(cell: str) -> str:
    return cell.replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def _core(prov: Provenance) -> list[str]:
    return [str(getattr(prov, f)) for f in FIELDS]


def _extra(prov: Provenance) -> list[str]:
    cost = prov.cost
    amount = "" if cost is None or cost.amount is None else format(cost.amount, "f")
    return [
        prov.asset or "",
        prov.sha256 or "",
        prov.commercial_use or "",
        amount,
        "" if cost is None else cost.unit,
        "" if cost is None else cost.service,
        "" if cost is None else cost.basis,
    ]


def _json_record(asset: str, prov: Provenance) -> dict[str, Any]:
    data = prov.to_dict()
    if "asset" in data:
        data["asset_ref"] = data.pop("asset")
    return {"asset": asset, **data}


def render_provenance(records: Iterable[tuple[str, Provenance]], fmt: str) -> str:
    """Render ``(asset_path, Provenance)`` records, sorted by path, as md, csv or json.

    Without optional fields the output has the v1 layout. With optional fields, md and csv
    gain extra columns (the C1 ``asset`` is exported as ``asset_ref``). With any cost,
    cost totals are added: a second table (md), a second section (csv) or a json object
    ``{"records": [...], "cost_totals": [...]}``.
    """
    if fmt not in ("md", "csv", "json"):
        raise IntakeError("invalid_manifest", "format must be md, csv or json")
    rows = sorted(records, key=lambda r: r[0])
    if len(rows) > MAX_RECORDS:
        raise IntakeError("invalid_manifest", "too many provenance records")
    extended = any(p.has_optional() for _, p in rows)
    totals = cost_totals(p for _, p in rows)
    if fmt == "json":
        data = [_json_record(a, p) for a, p in rows]
        if not totals:
            return json.dumps(data, indent=2, sort_keys=True) + "\n"
        obj = {"records": data, "cost_totals": totals}
        return json.dumps(obj, indent=2, sort_keys=True) + "\n"
    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow((*_COLUMNS, *_EXTRA_COLUMNS) if extended else _COLUMNS)
        for asset, prov in rows:
            cells = [asset, *_core(prov), *(_extra(prov) if extended else [])]
            writer.writerow([_csv_safe(c) for c in cells])
        if totals:
            writer.writerow([])
            writer.writerow(_TOTAL_HEAD)
            for t in totals:
                total = "" if t["total"] is None else t["total"]
                writer.writerow(
                    [_csv_safe(t["service"]), t["unit"], total, str(t["unknown_count"])]
                )
        return buf.getvalue()
    head = (*_MD_HEAD, *_MD_EXTRA) if extended else _MD_HEAD
    lines = [
        "# Provenance log",
        "",
        "| " + " | ".join(head) + " |",
        "|" + "---|" * len(head),
    ]
    for asset, prov in rows:
        raw = [asset, *_core(prov), *(_extra(prov) if extended else [])]
        lines.append("| " + " | ".join(_md_cell(c) for c in raw) + " |")
    if totals:
        lines += [
            "",
            "## Cost totals",
            "",
            "| Service | Unit | Total | Unknown amounts |",
            "|---|---|---|---|",
        ]
        for t in totals:
            total = "null" if t["total"] is None else t["total"]
            cells = [_md_cell(t["service"]), t["unit"], total, str(t["unknown_count"])]
            lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"
