# ADR-0045 — Stage-Qualified Market-Data Layout

## Status

ACCEPTED — approved directly by the maintainer in conversation, 2026-12-02.

Supersedes ADR-0043's proposed physical layout and ADR-0026's
`storage_root: user_data/workspace` example. It does not supersede their
unrelated decisions.

## Context

Market data currently spans two workspace roots and two physical layouts.
The operator needs one browsable hierarchy that matches the actual pipeline:
provider OHLCV at one minute is the source for normalized higher timeframes;
provider ticks are the source for normalized one-minute OHLCV; exact futures
contracts are the source for separately versioned continuous futures.

Here **raw means immutable provider-origin market facts after decoding into
the framework's canonical market-fact schema**. It does not mean an untouched
vendor response. Retention of vendor archives remains a separate policy.

## Decision

`user_data/` is the canonical workspace root. New market datasets use:

```text
market_data/{asset_class}/{provider}/{instrument_id}/{raw|normalized}/{resolution}/v{version}/
```

The version directory contains source-qualified data and metadata files. A
`DatasetStorageStage` value is part of every new `DatasetId`; old five-field
and asset-class-only six-field references remain readable at their existing
paths.

Provider OHLCV and provider ticks are `raw`. Derived OHLCV timeframes and
continuous-futures datasets are `normalized`. Exact futures contracts retain
their own instrument identity. Continuous datasets retain lineage to exact
source dataset versions and roll policy.

Versions are independent per logical dataset series. Without an explicit
version, consumers resolve the highest `PUBLISHED` version, ignoring higher
`WORKING` or `FINALIZED` versions. A run records the resulting concrete
`DatasetRef`; explicit references always resolve exactly.

Updated provider and operator-CLI writers use the stage-qualified layout. The
generic external-file import retains deprecated five-field write compatibility
during the transition because its existing callers do not yet carry an explicit
asset class; an asset-class-qualified request without a storage stage is
rejected. Universal external-import caller migration is a separate follow-up.
No existing user data is moved or rewritten by this decision; physical
migration requires a separately reviewed dry-run and collision report.

This decision establishes identity and persistence layout only. Building the
complete `raw/1m -> normalized/1m -> normalized/{higher timeframe}` resampling
pipeline remains a separate implementation outcome.

## Consequences

- The filesystem mirrors the source-to-normalized pipeline and keeps versions
  human-readable.
- Research remains reproducible because `latest` is resolved once to a
  concrete published version.
- Three layouts coexist during compatibility: legacy five-field, ADR-0043
  six-field, and this stage-qualified seven-field identity.
- Importers must classify both asset class and storage stage explicitly.
- Raw canonical market facts must not be confused with retained vendor payloads.
- Version allocation uses an atomic, source-qualified reservation. A failed or
  crashed writer leaves that reservation as a tombstone, consuming the version
  number and preventing orphaned partial data from being reused. Gaps are
  acceptable; silent metadata overwrite is not.

## Alternatives

- One flat Parquet file per symbol was rejected because it cannot preserve
  immutable versions or distinguish raw from derived facts.
- A database-first migration was rejected because it does not solve workspace
  identity and lineage, and adds operational complexity without a measured
  query requirement.
- Immediate physical migration was rejected as unnecessarily destructive.

## Affected Components

- `market/datasets` identity and version selection,
- `infrastructure/storage` paths, registry and discovery,
- Market Data provider imports and derivations,
- operator configuration examples and workspace documentation.

