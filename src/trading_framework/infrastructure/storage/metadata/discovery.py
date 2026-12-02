"""Discover persisted dataset metadata by logical identity."""

from __future__ import annotations

import json
import re
from dataclasses import replace
from pathlib import Path

from trading_framework.infrastructure.storage.paths import dataset_metadata_path
from trading_framework.market.datasets import (
    DatasetId,
    DatasetLifecycleState,
    DatasetMetadata,
    DatasetRef,
)

_LEGACY_VERSION_FILENAME = re.compile(r"^v(\d+)$")
_NEW_LAYOUT_VERSION_SUFFIX = re.compile(r"\.v(\d+)$")


def list_dataset_refs(
    storage_root: Path,
    dataset_id: DatasetId,
) -> tuple[DatasetRef, ...]:
    """Return dataset versions found for one logical identity, sorted by version.

    ``dataset_id.storage_stage`` selects the canonical version-directory
    layout. Asset-class-only and five-field identities continue to scan the
    two older layouts.
    """
    first_metadata_path = dataset_metadata_path(
        storage_root,
        DatasetRef(dataset_id=dataset_id, version=1),
    )

    refs: list[DatasetRef] = []
    if dataset_id.storage_stage is not None:
        version_root = first_metadata_path.parent.parent
        if not version_root.exists():
            return ()
        for version_dir in version_root.glob("v*"):
            match = _LEGACY_VERSION_FILENAME.match(version_dir.name)
            if match is None or not version_dir.is_dir():
                continue
            dataset_ref = DatasetRef(dataset_id=dataset_id, version=int(match.group(1)))
            path = dataset_metadata_path(storage_root, dataset_ref)
            if not path.is_file():
                continue
            payload = json.loads(path.read_text(encoding="utf-8"))
            refs.append(DatasetMetadata.from_dict(payload).dataset_ref)
    elif dataset_id.asset_class is not None:
        metadata_dir = first_metadata_path.parent
        if not metadata_dir.exists():
            return ()
        prefix = f"{dataset_id.data_type}.{dataset_id.source_id}."
        for path in metadata_dir.glob(f"{prefix}v*.json"):
            match = _NEW_LAYOUT_VERSION_SUFFIX.search(path.stem)
            if match is None:
                continue
            payload = json.loads(path.read_text(encoding="utf-8"))
            refs.append(DatasetMetadata.from_dict(payload).dataset_ref)
    else:
        metadata_dir = first_metadata_path.parent
        if not metadata_dir.exists():
            return ()
        for path in metadata_dir.glob("v*.json"):
            if _LEGACY_VERSION_FILENAME.match(path.stem) is None:
                continue
            payload = json.loads(path.read_text(encoding="utf-8"))
            refs.append(DatasetMetadata.from_dict(payload).dataset_ref)
    return tuple(sorted(refs, key=lambda ref: ref.version))


def latest_dataset_ref(
    storage_root: Path,
    dataset_id: DatasetId,
) -> DatasetRef | None:
    """Return the highest-version dataset ref for one identity when present."""
    refs = list_dataset_refs(storage_root, dataset_id)
    if not refs:
        return None
    return refs[-1]


def latest_published_dataset_ref(
    storage_root: Path,
    dataset_id: DatasetId,
) -> DatasetRef | None:
    """Return the highest-version published dataset ref for one identity."""
    refs = list_dataset_refs(storage_root, dataset_id)
    for dataset_ref in reversed(refs):
        metadata_path = dataset_metadata_path(storage_root, dataset_ref)
        metadata = DatasetMetadata.from_dict(
            json.loads(metadata_path.read_text(encoding="utf-8")),
        )
        if metadata.lifecycle_status is DatasetLifecycleState.PUBLISHED:
            return dataset_ref
    return None


def latest_compatible_published_dataset_ref(
    storage_root: Path,
    dataset_id: DatasetId,
) -> DatasetRef | None:
    """Resolve latest published data across canonical, previous, then legacy identity.

    Callers opt into this compatibility fallback when one logical series spans
    the stage-qualified seven-field identity and either older persisted shape.
    A canonical match always wins; versions are not compared across identities.
    """
    candidates = [dataset_id]
    if dataset_id.storage_stage is not None:
        candidates.append(replace(dataset_id, storage_stage=None))
    if dataset_id.asset_class is not None:
        candidates.append(replace(dataset_id, asset_class=None, storage_stage=None))

    seen: set[DatasetId] = set()
    for candidate in candidates:
        if candidate in seen:
            continue
        seen.add(candidate)
        dataset_ref = latest_published_dataset_ref(storage_root, candidate)
        if dataset_ref is not None:
            return dataset_ref
    return None
