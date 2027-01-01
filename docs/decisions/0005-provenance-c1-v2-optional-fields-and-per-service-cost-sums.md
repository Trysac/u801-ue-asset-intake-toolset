# Provenance C1 v2 optional fields and per-service cost sums

Status: accepted

## Context

Contract C1 asset-provenance.v2 adds optional sha256, asset, commercial_use and cost to the v1 record. Exports must stay byte-identical for records without them, and cost sums must not mix services or units, nor treat unknown amounts as zero.

## Decision

Extend the frozen Provenance dataclass with optional fields defaulting to None, validated in __post_init__, and add a Cost dataclass with Decimal amounts. Exports add columns or a totals section only when optional fields or costs are present. Totals are grouped by (service, unit), sorted, added with Decimal, and unknown amounts are counted separately. The C1 asset field is exported as asset_ref to avoid the export's own asset path key. The schema ships in schemas/.

## Consequences

v1 inputs and exports are unchanged. With cost present, json export changes shape from a list to an object with records and cost_totals. Consumers of extended csv/md see extra columns. The schema copy is the contract original, SHA-256 `bc2a6f0acf6c548bf921c1b38fde69f9fbb719ae6b9011c7070aed4d5ad43204`; a test pins it. Validation follows it: lowercase `sha256`, no colon in `asset`, `service` up to 120 characters. Two v1 leniencies stay so that old records are still read: an empty `tool` and a date-only `created_at`, which the schema itself rejects. Writing a record replaces the previous one, so optional tags it does not set are blanked. Amounts are serialized as floats in records and as decimal strings in totals.
