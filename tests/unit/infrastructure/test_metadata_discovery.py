"""Tests for infrastructure.storage.metadata.discovery (market-data layout
simplification: new vs. legacy layout, both must resolve via DatasetId.asset_class).
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from trading_framework.core.exceptions import ValidationError
from trading_framework.core.identifiers import Identifier
from trading_framework.infrastructure.storage.metadata.discovery import (
    latest_compatible_published_dataset_ref,
    latest_dataset_ref,
    latest_published_dataset_ref,
    list_dataset_refs,
)
from trading_framework.infrastructure.storage.metadata.registry import FileDatasetRegistry
from trading_framework.market.datasets import (
    DatasetId,
    DatasetLifecycleState,
    DatasetMetadata,
    DatasetRef,
    DatasetStorageStage,
    ValidationStatus,
)
from trading_framework.market.models.instrument import AssetClass
from trading_framework.time.models.timeframe import Timeframe

_START_AT = datetime(2024, 1, 1, tzinfo=UTC)
_END_AT = datetime(2024, 1, 2, tzinfo=UTC)


def _metadata(
    dataset_id: DatasetId, *, version: int, lifecycle: DatasetLifecycleState
) -> DatasetMetadata:
    dataset_ref = DatasetRef(dataset_id=dataset_id, version=version)
    return DatasetMetadata(
        dataset_ref=dataset_ref,
        instrument_id=dataset_id.instrument_id,
        timeframe=dataset_id.timeframe,
        provider=dataset_id.provider,
        source_id=dataset_id.source_id,
        data_type=dataset_id.data_type,
        start_at=_START_AT,
        end_at=_END_AT,
        schema_version="ohlcv.v1",
        normalization_version="utc-interval-start.v1",
        validation_status=ValidationStatus.PASSED,
        lifecycle_status=lifecycle,
        row_count=1,
        checksum="abc123",
        created_at=_START_AT,
    )


def test_list_dataset_refs_new_layout(tmp_path: Path) -> None:
    storage_root = tmp_path / "data"
    registry = FileDatasetRegistry(storage_root)
    dataset_id = DatasetId(
        instrument_id=Identifier("BTCUSDT.P"),
        data_type="ohlcv",
        timeframe=Timeframe("1m"),
        provider="binance",
        source_id="binance-usdm-klines-v1",
        asset_class=AssetClass.CRYPTO,
    )
    registry.register(_metadata(dataset_id, version=1, lifecycle=DatasetLifecycleState.WORKING))
    registry.register(_metadata(dataset_id, version=2, lifecycle=DatasetLifecycleState.WORKING))

    refs = list_dataset_refs(storage_root, dataset_id)
    latest = latest_dataset_ref(storage_root, dataset_id)

    assert [ref.version for ref in refs] == [1, 2]
    assert latest is not None
    assert latest.version == 2


def test_list_dataset_refs_legacy_layout(tmp_path: Path) -> None:
    storage_root = tmp_path / "data"
    registry = FileDatasetRegistry(storage_root)
    dataset_id = DatasetId(
        instrument_id=Identifier("ES.c.0"),
        data_type="ohlcv",
        timeframe=Timeframe("1m"),
        provider="csv",
        source_id="sample-file",
    )
    registry.register(_metadata(dataset_id, version=1, lifecycle=DatasetLifecycleState.WORKING))

    refs = list_dataset_refs(storage_root, dataset_id)

    assert [ref.version for ref in refs] == [1]
    assert refs[0].dataset_id.asset_class is None


def test_list_dataset_refs_new_layout_two_source_series_do_not_collide(
    tmp_path: Path,
) -> None:
    storage_root = tmp_path / "data"
    registry = FileDatasetRegistry(storage_root)
    series_a = DatasetId(
        instrument_id=Identifier("BTCUSDT.P"),
        data_type="ohlcv",
        timeframe=Timeframe("1m"),
        provider="binance",
        source_id="binance-usdm-klines-v1",
        asset_class=AssetClass.CRYPTO,
    )
    series_b = replace(series_a, source_id="binance-usdm-klines-v2-backfill")
    registry.register(_metadata(series_a, version=1, lifecycle=DatasetLifecycleState.WORKING))
    registry.register(_metadata(series_b, version=1, lifecycle=DatasetLifecycleState.WORKING))

    refs_a = list_dataset_refs(storage_root, series_a)
    refs_b = list_dataset_refs(storage_root, series_b)

    assert len(refs_a) == 1
    assert len(refs_b) == 1
    assert refs_a[0].dataset_id.source_id == "binance-usdm-klines-v1"
    assert refs_b[0].dataset_id.source_id == "binance-usdm-klines-v2-backfill"


def test_latest_published_dataset_ref_new_layout(tmp_path: Path) -> None:
    storage_root = tmp_path / "data"
    registry = FileDatasetRegistry(storage_root)
    dataset_id = DatasetId(
        instrument_id=Identifier("BTCUSDT.P"),
        data_type="ohlcv",
        timeframe=Timeframe("1m"),
        provider="binance",
        source_id="binance-usdm-klines-v1",
        asset_class=AssetClass.CRYPTO,
    )
    registry.register(_metadata(dataset_id, version=1, lifecycle=DatasetLifecycleState.WORKING))
    registry.update(_metadata(dataset_id, version=1, lifecycle=DatasetLifecycleState.PUBLISHED))
    registry.register(_metadata(dataset_id, version=2, lifecycle=DatasetLifecycleState.WORKING))

    latest_published = latest_published_dataset_ref(storage_root, dataset_id)

    assert latest_published is not None
    assert latest_published.version == 1


def test_canonical_layout_defaults_to_highest_published_version(tmp_path: Path) -> None:
    storage_root = tmp_path / "user_data"
    registry = FileDatasetRegistry(storage_root)
    dataset_id = DatasetId(
        instrument_id=Identifier("BTCUSDT.P"),
        data_type="ohlcv",
        timeframe=Timeframe("1m"),
        provider="binance",
        source_id="binance-usdm-klines-v1",
        asset_class=AssetClass.CRYPTO,
        storage_stage=DatasetStorageStage.RAW,
    )
    for version in (1, 2):
        registry.register(
            _metadata(dataset_id, version=version, lifecycle=DatasetLifecycleState.WORKING)
        )
        registry.update(
            _metadata(dataset_id, version=version, lifecycle=DatasetLifecycleState.PUBLISHED)
        )
    registry.register(_metadata(dataset_id, version=3, lifecycle=DatasetLifecycleState.WORKING))

    resolved = latest_published_dataset_ref(storage_root, dataset_id)

    assert resolved == DatasetRef(dataset_id=dataset_id, version=2)
    assert registry.get(DatasetRef(dataset_id=dataset_id, version=1)).dataset_ref.version == 1


def test_compatible_latest_prefers_canonical_then_falls_back_to_previous_layout(
    tmp_path: Path,
) -> None:
    storage_root = tmp_path / "user_data"
    registry = FileDatasetRegistry(storage_root)
    canonical = DatasetId(
        instrument_id=Identifier("NQ.c.0"),
        data_type="ohlcv",
        timeframe=Timeframe("1m"),
        provider="derived-trades-to-bars",
        source_id="volume-rth-close",
        asset_class=AssetClass.FUTURES,
        storage_stage=DatasetStorageStage.NORMALIZED,
    )
    previous = replace(canonical, storage_stage=None)
    legacy = replace(canonical, asset_class=None, storage_stage=None)
    legacy_working = _metadata(
        legacy,
        version=7,
        lifecycle=DatasetLifecycleState.WORKING,
    )
    legacy_metadata = replace(
        legacy_working,
        lifecycle_status=DatasetLifecycleState.PUBLISHED,
    )
    registry.register(legacy_working)
    registry.update(legacy_metadata)

    assert latest_compatible_published_dataset_ref(storage_root, canonical) == (
        legacy_metadata.dataset_ref
    )

    previous_working = _metadata(
        previous,
        version=4,
        lifecycle=DatasetLifecycleState.WORKING,
    )
    previous_metadata = replace(
        previous_working,
        lifecycle_status=DatasetLifecycleState.PUBLISHED,
    )
    registry.register(previous_working)
    registry.update(previous_metadata)

    assert latest_compatible_published_dataset_ref(storage_root, canonical) == (
        previous_metadata.dataset_ref
    )

    canonical_working = _metadata(
        canonical,
        version=1,
        lifecycle=DatasetLifecycleState.WORKING,
    )
    canonical_metadata = replace(
        canonical_working,
        lifecycle_status=DatasetLifecycleState.PUBLISHED,
    )
    registry.register(canonical_working)
    registry.update(canonical_metadata)

    assert latest_compatible_published_dataset_ref(storage_root, canonical) == (
        canonical_metadata.dataset_ref
    )


def test_default_file_allocator_continues_after_persisted_versions(tmp_path: Path) -> None:
    storage_root = tmp_path / "user_data"
    dataset_id = DatasetId(
        instrument_id=Identifier("BTCUSDT.P"),
        data_type="ohlcv",
        timeframe=Timeframe("1m"),
        provider="binance",
        source_id="binance-usdm-klines-v1",
        asset_class=AssetClass.CRYPTO,
        storage_stage=DatasetStorageStage.RAW,
    )
    first_registry = FileDatasetRegistry(storage_root)
    first_registry.register(
        _metadata(dataset_id, version=1, lifecycle=DatasetLifecycleState.WORKING)
    )

    assert FileDatasetRegistry(storage_root).allocate_ref(dataset_id).version == 2


def test_default_file_allocator_reserves_consecutive_unregistered_versions(tmp_path: Path) -> None:
    registry = FileDatasetRegistry(tmp_path / "user_data")
    dataset_id = DatasetId(
        instrument_id=Identifier("BTCUSDT.P"),
        data_type="ohlcv",
        timeframe=Timeframe("1m"),
        provider="binance",
        source_id="binance-usdm-klines-v1",
        asset_class=AssetClass.CRYPTO,
        storage_stage=DatasetStorageStage.RAW,
    )

    assert registry.allocate_ref(dataset_id).version == 1
    assert registry.allocate_ref(dataset_id).version == 2


def test_default_file_allocator_reserves_across_registry_instances(tmp_path: Path) -> None:
    storage_root = tmp_path / "user_data"
    dataset_id = DatasetId(
        instrument_id=Identifier("BTCUSDT.P"),
        data_type="ohlcv",
        timeframe=Timeframe("1m"),
        provider="binance",
        source_id="binance-usdm-klines-v1",
        asset_class=AssetClass.CRYPTO,
        storage_stage=DatasetStorageStage.RAW,
    )

    assert FileDatasetRegistry(storage_root).allocate_ref(dataset_id).version == 1
    assert FileDatasetRegistry(storage_root).allocate_ref(dataset_id).version == 2


def test_abandoned_reservation_consumes_version(tmp_path: Path) -> None:
    storage_root = tmp_path / "user_data"
    dataset_id = DatasetId(
        instrument_id=Identifier("BTCUSDT.P"),
        data_type="ohlcv",
        timeframe=Timeframe("1m"),
        provider="binance",
        source_id="binance-usdm-klines-v1",
        asset_class=AssetClass.CRYPTO,
        storage_stage=DatasetStorageStage.RAW,
    )
    FileDatasetRegistry(storage_root).allocate_ref(dataset_id)

    assert FileDatasetRegistry(storage_root).allocate_ref(dataset_id).version == 2


def test_register_publishes_complete_metadata_without_overwriting(tmp_path: Path) -> None:
    storage_root = tmp_path / "user_data"
    dataset_id = DatasetId(
        instrument_id=Identifier("BTCUSDT.P"),
        data_type="ohlcv",
        timeframe=Timeframe("1m"),
        provider="binance",
        source_id="binance-usdm-klines-v1",
        asset_class=AssetClass.CRYPTO,
        storage_stage=DatasetStorageStage.RAW,
    )
    registry = FileDatasetRegistry(storage_root)
    dataset_ref = registry.allocate_ref(dataset_id)
    metadata = _metadata(
        dataset_id,
        version=dataset_ref.version,
        lifecycle=DatasetLifecycleState.WORKING,
    )
    registry.register(metadata)

    assert registry.get(dataset_ref) == metadata
    assert not list(storage_root.rglob("*.tmp"))
    with pytest.raises(ValidationError, match="metadata already exists"):
        FileDatasetRegistry(storage_root).register(metadata)
