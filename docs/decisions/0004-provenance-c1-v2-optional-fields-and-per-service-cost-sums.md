# Provenance C1 v2 optional fields and per-service cost sums

Status: accepted (generated, pending human review)

## Context

Contract C1 asset-provenance.v2 adds optional sha256, asset, commercial_use and cost to the v1 record. Exports must stay byte-identical for records without them, and cost sums must not mix services or units, nor treat unknown amounts as zero.

## Decision

Extend the frozen Provenance dataclass with optional fields defaulting to None, validated in __post_init__, and add a Cost dataclass with Decimal amounts. Exports add columns or a totals section only when optional fields or costs are present. Totals are grouped by (service, unit), sorted, added with Decimal, and unknown amounts are counted separately. The C1 asset field is exported as asset_ref to avoid the export's own asset path key. The schema ships in schemas/.

## Consequences

v1 inputs and exports are unchanged. With cost present, json export changes shape from a list to an object with records and cost_totals. Consumers of extended csv/md see extra columns. The maintainer can swap the schema copy for the original without code changes. Amounts are serialized as floats in records and as decimal strings in totals.
