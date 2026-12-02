"""Dataset metadata persistence."""

import json
import os
import tempfile
from pathlib import Path

from trading_framework.core.exceptions import ValidationError
from trading_framework.infrastructure.storage.paths import dataset_metadata_path
from trading_framework.market.datasets import (
    DatasetId,
    DatasetLifecycleState,
    DatasetMetadata,
    DatasetRef,
    DatasetVersionAllocator,
    InMemoryDatasetVersionAllocator,
    assert_published_is_immutable,
)


class FileDatasetRegistry:
    """Persist dataset metadata to a local metadata store."""

    def __init__(
        self,
        root: Path,
        allocator: DatasetVersionAllocator | None = None,
    ) -> None:
        self._root = root
        self._allocator = allocator or InMemoryDatasetVersionAllocator()
        self._reservations: set[Path] = set()

    @staticmethod
    def _reservation_path(metadata_path: Path) -> Path:
        return metadata_path.with_name(f"{metadata_path.name}.reserved")

    def allocate_ref(self, dataset_id: DatasetId) -> DatasetRef:
        """Allocate the next dataset version for ``dataset_id``."""
        # Import locally to keep registry/discovery modules acyclic at import time.
        from trading_framework.infrastructure.storage.metadata.discovery import latest_dataset_ref

        persisted = latest_dataset_ref(self._root, dataset_id)
        persisted_version = 0 if persisted is None else persisted.version
        reserved_version = self._allocator.latest_version(dataset_id) or 0
        while reserved_version < persisted_version:
            reserved_version = self._allocator.allocate_next(dataset_id)
        while True:
            dataset_ref = DatasetRef(
                dataset_id=dataset_id,
                version=self._allocator.allocate_next(dataset_id),
            )
            metadata_path = dataset_metadata_path(self._root, dataset_ref)
            reservation_path = self._reservation_path(metadata_path)
            metadata_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                reservation_path.touch(exist_ok=False)
            except FileExistsError:
                continue
            if metadata_path.exists():
                reservation_path.unlink(missing_ok=True)
                continue
            self._reservations.add(reservation_path)
            return dataset_ref

    def register(self, metadata: DatasetMetadata) -> None:
        """Persist a WORKING dataset version."""
        if metadata.lifecycle_status is not DatasetLifecycleState.WORKING:
            msg = "registry only accepts WORKING dataset versions"
            raise ValidationError(msg)

        path = dataset_metadata_path(self._root, metadata.dataset_ref)
        path.parent.mkdir(parents=True, exist_ok=True)
        reservation_path = self._reservation_path(path)
        if reservation_path.exists() and reservation_path not in self._reservations:
            msg = f"dataset version is reserved by another writer: {metadata.dataset_ref}"
            raise ValidationError(msg)
        temp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=path.parent,
                prefix=f".{path.name}.",
                suffix=".tmp",
                delete=False,
            ) as metadata_file:
                json.dump(metadata.to_dict(), metadata_file, indent=2)
                metadata_file.flush()
                os.fsync(metadata_file.fileno())
                temp_path = Path(metadata_file.name)
            try:
                os.link(temp_path, path)
            except PermissionError:
                if os.name != "nt":
                    raise
                try:
                    os.rename(temp_path, path)
                except OSError as exc:
                    if path.exists():
                        raise FileExistsError(path) from exc
                    raise
        except FileExistsError as exc:
            msg = f"dataset metadata already exists: {metadata.dataset_ref}"
            raise ValidationError(msg) from exc
        finally:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)
        reservation_path.unlink(missing_ok=True)
        self._reservations.discard(reservation_path)

    def get(self, dataset_ref: DatasetRef) -> DatasetMetadata:
        """Load metadata for a dataset version."""
        path = dataset_metadata_path(self._root, dataset_ref)
        if not path.exists():
            msg = f"dataset metadata not found: {dataset_ref}"
            raise ValidationError(msg)
        payload = json.loads(path.read_text(encoding="utf-8"))
        return DatasetMetadata.from_dict(payload)

    def update(self, metadata: DatasetMetadata) -> None:
        """Persist an updated metadata record for an existing dataset version."""
        existing = self.get(metadata.dataset_ref)
        assert_published_is_immutable(existing.lifecycle_status)
        if metadata.dataset_ref != existing.dataset_ref:
            msg = "dataset_ref mismatch during metadata update"
            raise ValidationError(msg)

        path = dataset_metadata_path(self._root, metadata.dataset_ref)
        path.write_text(
            json.dumps(metadata.to_dict(), indent=2),
            encoding="utf-8",
        )
