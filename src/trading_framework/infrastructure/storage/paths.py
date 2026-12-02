"""Storage path helpers for the user_data workspace layout.

Canonical workspace root (``--storage-root`` / operator workspace)::

    <workspace>/
      market_data/{asset_class}/{provider}/{instrument_id}/
        raw/{resolution}/v{version}/
        normalized/{resolution}/v{version}/
      research/

  Canonical market-data layout (``DatasetId.storage_stage`` set):

      market_data/{asset_class}/{provider}/{instrument_id}/{raw|normalized}/{timeframe}/v{version}/
        {data_type}.{source_id}.{metadata.json|parquet|partitions/...}

  e.g. ``market_data/crypto/binance/BTCUSDT.P/raw/1m/v1/ohlcv.binance-usdm-klines-v1.parquet``.

  The prior asset-class layout and the original legacy layout remain readable
  through references that do not carry ``storage_stage``. They are never used
  for newly constructed market-data identities.

  Legacy layout (``DatasetId.asset_class`` unset -- every identity persisted
  before the simplification; ``DatasetRef.parse()`` still resolves these):

      market_data/{metadata|normalized}/{instrument_id}/{data_type}/{timeframe}/{provider}/{source_id}/v{version}/...

  Never migrated or rewritten by this layer; only a dedicated migration
  moves a legacy dataset onto the new layout.
        market_research/
          runs/{run_id}/              # Signal Research envelopes
          experiments/{experiment_id}/
        strategy_research/
          runs/{run_id}/
        strategy_robustness/
          experiments/{experiment_id}/
        predictive_research/
          datasets/{dataset_id}/      # Predictive Research dataset envelopes
            manifest.json
            features.parquet
            folds.json
          runs/{run_id}/              # Predictive Research run envelopes
            manifest.json
            predictions.parquet
            metrics.json
            selection.json    # optional; bounded candidate selection
            importance.json   # native + permutation + train/test gap
            leaderboard.json  # optional; single-study comparison artifact
            learning_curves.json   # optional; inner-train / inner-val loss per fold
            window_accounting.json # optional; dropped windows and effective sample
            verdict.json       # optional; ADR-0032 analyst verdict sidecar
            models/fold_{n}.bin
          promoted/{artifact_fingerprint}/     # promoted predictive artifacts
            manifest.json      # PromotedArtifactManifest; independently readable
            artifact.json      # parameter payload (coefficients, statistics)
      runtime/            # execution dry-run state (operator-managed)
      reports/            # optional loose reports (prefer run-local report/)

``root`` arguments below are the **workspace root**, not the market_data
subdirectory. Dataset helpers always resolve under ``market_data/``.
"""

import re
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from pathlib import Path

from trading_framework.market.datasets import DatasetRef
from trading_framework.time.models.utc_instant import require_utc_aware

# Exchange session_date can differ from the UTC calendar day of observed_at by one
# day (CME Globex overnight). Prune with this buffer; observed_at still filters rows.
_OHLCV_SESSION_DATE_UTC_BUFFER_DAYS = 1

_SAFE_FILENAME_PART = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\Z")

_MARKET_DATA = "market_data"
_RESEARCH = "research"
_MARKET_RESEARCH = "market_research"
_STRATEGY_RESEARCH = "strategy_research"
_STRATEGY_ROBUSTNESS = "strategy_robustness"
_PREDICTIVE_RESEARCH = "predictive_research"


def market_data_root(workspace: Path) -> Path:
    """Return the market-data subtree under a workspace root."""
    return workspace / _MARKET_DATA


def market_data_raw_root(workspace: Path) -> Path:
    """Return the immutable vendor-archive root under market_data."""
    return market_data_root(workspace) / "raw"


def research_root(workspace: Path) -> Path:
    """Return the research subtree under a workspace root."""
    return workspace / _RESEARCH


def market_research_root(workspace: Path) -> Path:
    """Return the Signal / market-research subtree."""
    return research_root(workspace) / _MARKET_RESEARCH


def strategy_research_root(workspace: Path) -> Path:
    """Return the Strategy Research subtree."""
    return research_root(workspace) / _STRATEGY_RESEARCH


def strategy_robustness_root(workspace: Path) -> Path:
    """Return the Strategy Robustness subtree."""
    return research_root(workspace) / _STRATEGY_ROBUSTNESS


def predictive_research_root(workspace: Path) -> Path:
    """Return the Predictive Research subtree."""
    return research_root(workspace) / _PREDICTIVE_RESEARCH


def predictive_research_datasets_root(workspace: Path) -> Path:
    """Return the Predictive Research dataset envelope root."""
    return predictive_research_root(workspace) / "datasets"


def predictive_research_dataset_dir(root: Path, dataset_id: str) -> Path:
    """Return the envelope directory for one Predictive Research dataset.

    ``dataset_id`` is the first 16 hex characters of the SHA-256 dataset
    fingerprint — the same short-hex convention as Signal Research
    ``derive_run_id``. The full fingerprint is stored on the manifest.
    """
    return predictive_research_datasets_root(root) / dataset_id


def predictive_research_runs_root(workspace: Path) -> Path:
    """Return the Predictive Research run envelope root."""
    return predictive_research_root(workspace) / "runs"


def predictive_research_run_dir(root: Path, run_id: str) -> Path:
    """Return the envelope directory for one Predictive Research run.

    ``run_id`` is the first 16 hex characters of the SHA-256 run fingerprint —
    the same short-hex convention as dataset_id and Signal Research
    ``derive_run_id``. The full fingerprint is stored on the manifest.
    """
    return predictive_research_runs_root(root) / run_id


def predictive_research_run_model_path(root: Path, run_id: str, fold_id: int) -> Path:
    """Return the opaque fitted-artifact path for one fold of a predictive run."""
    return predictive_research_run_dir(root, run_id) / "models" / f"fold_{fold_id}.bin"


def predictive_research_run_metrics_path(root: Path, run_id: str) -> Path:
    """Return the metrics JSON path for one Predictive Research run."""
    return predictive_research_run_dir(root, run_id) / "metrics.json"


def predictive_research_run_report_path(root: Path, run_id: str) -> Path:
    """Return the default HTML report path for one Predictive Research run."""
    return predictive_research_run_dir(root, run_id) / "report.html"


def predictive_research_run_selection_path(root: Path, run_id: str) -> Path:
    """Return the candidate-selection trace path for one Predictive Research run."""
    return predictive_research_run_dir(root, run_id) / "selection.json"


def predictive_research_run_importance_path(root: Path, run_id: str) -> Path:
    """Return the importance-trace path for one Predictive Research run."""
    return predictive_research_run_dir(root, run_id) / "importance.json"


def predictive_research_run_leaderboard_path(root: Path, run_id: str) -> Path:
    """Return the study-leaderboard path written beside a predictive run."""
    return predictive_research_run_dir(root, run_id) / "leaderboard.json"


def predictive_research_run_verdict_path(root: Path, run_id: str) -> Path:
    """Return the analyst verdict sidecar path for one Predictive Research run (ADR-0032)."""
    return predictive_research_run_dir(root, run_id) / "verdict.json"


def predictive_research_run_learning_curves_path(root: Path, run_id: str) -> Path:
    """Return the inner-training learning-curve sidecar path for one run."""
    return predictive_research_run_dir(root, run_id) / "learning_curves.json"


def predictive_research_run_window_accounting_path(root: Path, run_id: str) -> Path:
    """Return the dropped-window accounting sidecar path for one run."""
    return predictive_research_run_dir(root, run_id) / "window_accounting.json"


def predictive_research_run_threshold_sensitivity_path(root: Path, run_id: str) -> Path:
    """Return the score-threshold sensitivity sidecar path for one run (Sprint 058 T002)."""
    return predictive_research_run_dir(root, run_id) / "threshold_sensitivity.json"


def promoted_artifacts_root(workspace: Path) -> Path:
    """Return the promoted-artifact store root (ADR-0029 §2, D-S049-03).

    Content-addressed by ``artifact_fingerprint`` only — no index, no
    ``latest`` pointer, no registry lives under this root.
    """
    return predictive_research_root(workspace) / "promoted"


def promoted_artifact_dir(root: Path, artifact_fingerprint: str) -> Path:
    """Return the content-addressed directory for one promoted artifact."""
    return promoted_artifacts_root(root) / artifact_fingerprint


def promoted_artifact_manifest_path(root: Path, artifact_fingerprint: str) -> Path:
    """Return the manifest path for one promoted artifact."""
    return promoted_artifact_dir(root, artifact_fingerprint) / "manifest.json"


def promoted_artifact_payload_path(root: Path, artifact_fingerprint: str) -> Path:
    """Return the parameter-payload path for one promoted artifact."""
    return promoted_artifact_dir(root, artifact_fingerprint) / "artifact.json"


def _canonical_layout_version_dir(root: Path, dataset_ref: DatasetRef) -> Path:
    """Return the canonical version directory for a stage-qualified dataset."""
    dataset_id = dataset_ref.dataset_id
    assert dataset_id.asset_class is not None
    assert dataset_id.storage_stage is not None
    for part in (
        dataset_id.provider,
        dataset_id.instrument_id.value,
        dataset_id.data_type,
        dataset_id.source_id,
    ):
        if part in (".", "..") or _SAFE_FILENAME_PART.fullmatch(part) is None:
            msg = f"unsafe market-data path component: {part!r}"
            raise ValueError(msg)
    return (
        market_data_root(root)
        / dataset_id.asset_class.value
        / dataset_id.provider
        / dataset_id.instrument_id.value
        / dataset_id.storage_stage.value
        / dataset_id.timeframe.value
        / f"v{dataset_ref.version}"
    )


def _previous_layout_dataset_dir(root: Path, dataset_ref: DatasetRef, *, kind: str) -> Path:
    """Return the asset-class layout used before storage stages were explicit."""
    dataset_id = dataset_ref.dataset_id
    assert dataset_id.asset_class is not None
    for part in (dataset_id.provider, dataset_id.instrument_id.value, dataset_id.source_id):
        if part in (".", "..") or _SAFE_FILENAME_PART.fullmatch(part) is None:
            msg = f"unsafe market-data path component: {part!r}"
            raise ValueError(msg)
    return (
        market_data_root(root)
        / kind
        / dataset_id.asset_class.value
        / dataset_id.provider
        / dataset_id.instrument_id.value
        / dataset_id.timeframe.value
    )


def _legacy_layout_identity_dir(root: Path, dataset_ref: DatasetRef, *, kind: str) -> Path:
    """Identity directory for a LEGACY-layout dataset (``asset_class`` unset),
    WITHOUT a version segment -- the legacy metadata layout always named the
    version straight into the leaf filename (``v{version}.json``), never a
    directory. Never used for a newly constructed identity; exists only so an
    old ``DatasetRef`` still resolves."""
    dataset_id = dataset_ref.dataset_id
    return (
        market_data_root(root)
        / kind
        / dataset_id.instrument_id.value
        / dataset_id.data_type
        / dataset_id.timeframe.value
        / dataset_id.provider
        / dataset_id.source_id
    )


def _legacy_layout_dataset_dir(root: Path, dataset_ref: DatasetRef, *, kind: str) -> Path:
    """Directory for a LEGACY-layout dataset (``asset_class`` unset), including
    the ``v{version}`` segment the legacy normalized layout always used (bars,
    partitions, manifests). Never used for a newly constructed identity;
    exists only so an old ``DatasetRef`` still resolves."""
    return _legacy_layout_identity_dir(root, dataset_ref, kind=kind) / f"v{dataset_ref.version}"


def _dataset_stem(dataset_ref: DatasetRef) -> str:
    """New-layout filename stem: ``{data_type}.{source_id}.v{version}``.

    Disambiguates data type, source series and version in the filename
    itself, so two source series for the same instrument/timeframe never
    collide in one directory.
    """
    dataset_id = dataset_ref.dataset_id
    return f"{dataset_id.data_type}.{dataset_id.source_id}.v{dataset_ref.version}"


def _dataset_filename(dataset_ref: DatasetRef, extension: str) -> str:
    """New-layout filename: ``{_dataset_stem(dataset_ref)}.{extension}``."""
    return f"{_dataset_stem(dataset_ref)}.{extension}"


def dataset_metadata_path(root: Path, dataset_ref: DatasetRef) -> Path:
    """Return the metadata file path for a dataset version."""
    dataset_id = dataset_ref.dataset_id
    if dataset_id.storage_stage is not None:
        return _canonical_layout_version_dir(root, dataset_ref) / (
            f"{dataset_id.data_type}.{dataset_id.source_id}.metadata.json"
        )
    if dataset_id.asset_class is not None:
        return _previous_layout_dataset_dir(root, dataset_ref, kind="metadata") / _dataset_filename(
            dataset_ref, "json"
        )
    legacy_dir = _legacy_layout_identity_dir(root, dataset_ref, kind="metadata")
    return legacy_dir / f"v{dataset_ref.version}.json"


def dataset_bars_path(root: Path, dataset_ref: DatasetRef) -> Path:
    """Return the Parquet bars path for a dataset version."""
    dataset_id = dataset_ref.dataset_id
    if dataset_id.storage_stage is not None:
        return _canonical_layout_version_dir(root, dataset_ref) / (
            f"{dataset_id.data_type}.{dataset_id.source_id}.parquet"
        )
    if dataset_id.asset_class is not None:
        return _previous_layout_dataset_dir(
            root, dataset_ref, kind="normalized"
        ) / _dataset_filename(
            dataset_ref,
            "parquet",
        )
    return _legacy_layout_dataset_dir(root, dataset_ref, kind="normalized") / "bars.parquet"


def dataset_ohlcv_partitions_dir(root: Path, dataset_ref: DatasetRef) -> Path:
    """Return the session-date partition root for a partitioned OHLCV dataset version.

    Partitioned datasets keep a directory either way (one file per session
    date); the new layout names it after the dataset's own disambiguated
    stem instead of a bare ``partitions`` segment, since the new layout has
    no per-version directory to hold it.
    """
    dataset_id = dataset_ref.dataset_id
    if dataset_id.storage_stage is not None:
        dirname = f"{dataset_id.data_type}.{dataset_id.source_id}.partitions"
        return _canonical_layout_version_dir(root, dataset_ref) / dirname
    if dataset_id.asset_class is not None:
        dirname = f"{_dataset_stem(dataset_ref)}.partitions"
        return _previous_layout_dataset_dir(root, dataset_ref, kind="normalized") / dirname
    return _legacy_layout_dataset_dir(root, dataset_ref, kind="normalized") / "partitions"


def dataset_ohlcv_partition_path(
    root: Path,
    dataset_ref: DatasetRef,
    session_date: date,
) -> Path:
    """Return the Parquet path for one session-date OHLCV partition."""
    partition_dir = (
        dataset_ohlcv_partitions_dir(root, dataset_ref) / f"session_date={session_date.isoformat()}"
    )
    return partition_dir / "bars.parquet"


def list_ohlcv_session_dates(root: Path, dataset_ref: DatasetRef) -> list[date]:
    """Return sorted session dates present for a partitioned OHLCV dataset version."""
    partitions_dir = dataset_ohlcv_partitions_dir(root, dataset_ref)
    if not partitions_dir.exists():
        return []
    session_dates: list[date] = []
    for partition_dir in partitions_dir.iterdir():
        if not partition_dir.is_dir() or not partition_dir.name.startswith("session_date="):
            continue
        session_dates.append(date.fromisoformat(partition_dir.name.split("=", 1)[1]))
    return sorted(session_dates)


def ohlcv_session_dates_overlapping_range(
    session_dates: Sequence[date],
    start_at: datetime,
    end_at: datetime,
) -> list[date]:
    """Return session-date partitions that may contain bars in the closed UTC range.

    Partition keys are exchange ``session_date`` values, not UTC calendar days.
    A one-day buffer on each side keeps CME overnight bars visible; callers still
    filter rows by ``observed_at``.
    """
    start_day = require_utc_aware(start_at).date() - timedelta(
        days=_OHLCV_SESSION_DATE_UTC_BUFFER_DAYS
    )
    end_day = require_utc_aware(end_at).date() + timedelta(days=_OHLCV_SESSION_DATE_UTC_BUFFER_DAYS)
    return [session_date for session_date in session_dates if start_day <= session_date <= end_day]


def continuous_ohlcv_manifest_path(root: Path, dataset_ref: DatasetRef) -> Path:
    """Return the continuous OHLCV manifest path for one dataset version."""
    dataset_id = dataset_ref.dataset_id
    if dataset_id.storage_stage is not None:
        filename = f"{dataset_id.data_type}.{dataset_id.source_id}.continuous_ohlcv_manifest.json"
        return _canonical_layout_version_dir(root, dataset_ref) / filename
    if dataset_id.asset_class is not None:
        filename = f"{_dataset_stem(dataset_ref)}.continuous_ohlcv_manifest.json"
        return _previous_layout_dataset_dir(root, dataset_ref, kind="normalized") / filename
    return (
        _legacy_layout_dataset_dir(root, dataset_ref, kind="normalized")
        / "continuous_ohlcv_manifest.json"
    )


def signal_research_run_dir(root: Path, run_id: str) -> Path:
    """Return the run envelope directory for one Signal Research run."""
    return market_research_root(root) / "runs" / run_id


def signal_research_analytics_dir(root: Path, run_id: str) -> Path:
    """Return the analytics sidecar directory for one Signal Research run."""
    return signal_research_run_dir(root, run_id) / "analytics"


def signal_research_analytics_summary_path(root: Path, run_id: str) -> Path:
    """Return the cached analytics summary path for one Signal Research run."""
    return signal_research_analytics_dir(root, run_id) / "summary.json"


def signal_research_analytics_parquet_path(root: Path, run_id: str, table_name: str) -> Path:
    """Return one analytics Parquet table path under a Signal Research run."""
    return signal_research_analytics_dir(root, run_id) / f"{table_name}.parquet"


def signal_research_report_dir(root: Path, run_id: str) -> Path:
    """Return the report output directory for one Signal Research run."""
    return signal_research_run_dir(root, run_id) / "report"


def signal_research_report_path(root: Path, run_id: str) -> Path:
    """Return the default HTML report path for one Signal Research run."""
    return signal_research_report_dir(root, run_id) / "report.html"


def signal_research_family_experiment_dir(root: Path, experiment_id: str) -> Path:
    """Return the storage directory for one bounded model-family experiment."""
    return market_research_root(root) / "experiments" / experiment_id


def strategy_research_run_dir(root: Path, run_id: str) -> Path:
    """Return the run envelope directory for one Strategy Research run."""
    return strategy_research_root(root) / "runs" / run_id


def strategy_research_analytics_dir(root: Path, run_id: str) -> Path:
    """Return the analytics sidecar directory for one Strategy Research run."""
    return strategy_research_run_dir(root, run_id) / "analytics"


def strategy_research_summary_metrics_path(root: Path, run_id: str) -> Path:
    """Return the dashboard KPI Parquet path for one Strategy Research run."""
    return strategy_research_analytics_dir(root, run_id) / "summary_metrics.parquet"


def strategy_research_drawdown_episodes_path(root: Path, run_id: str) -> Path:
    """Return the drawdown-episodes Parquet path for one Strategy Research run."""
    return strategy_research_analytics_dir(root, run_id) / "drawdown_episodes.parquet"


def strategy_research_exposure_path(root: Path, run_id: str) -> Path:
    """Return the exposure-ratio Parquet path for one Strategy Research run."""
    return strategy_research_analytics_dir(root, run_id) / "exposure.parquet"


def strategy_research_context_expectancy_path(root: Path, run_id: str) -> Path:
    """Return the context-expectancy Parquet path for one Strategy Research run."""
    return strategy_research_analytics_dir(root, run_id) / "context_expectancy.parquet"


def robustness_experiment_dir(root: Path, experiment_id: str) -> Path:
    """Return the storage directory for one robustness experiment."""
    return strategy_robustness_root(root) / "experiments" / experiment_id


def robustness_experiment_stress_dir(root: Path, experiment_id: str) -> Path:
    """Return the stress directory for one robustness experiment."""
    return robustness_experiment_dir(root, experiment_id) / "stress"


def robustness_experiment_monte_carlo_dir(root: Path, experiment_id: str) -> Path:
    """Return the Monte Carlo directory for one robustness experiment."""
    return robustness_experiment_dir(root, experiment_id) / "monte_carlo"


def robustness_experiment_report_dir(root: Path, experiment_id: str) -> Path:
    """Return the report directory for one robustness experiment."""
    return robustness_experiment_dir(root, experiment_id) / "report"


def robustness_experiment_folds_dir(root: Path, experiment_id: str) -> Path:
    """Return the folds directory for one robustness experiment."""
    return robustness_experiment_dir(root, experiment_id) / "folds"


def robustness_experiment_analytics_dir(root: Path, experiment_id: str) -> Path:
    """Return the analytics directory for one robustness experiment."""
    return robustness_experiment_dir(root, experiment_id) / "analytics"


def robustness_experiment_analytics_parquet_path(
    root: Path,
    experiment_id: str,
    table_name: str,
) -> Path:
    """Return one analytics Parquet table path under a robustness experiment."""
    return robustness_experiment_analytics_dir(root, experiment_id) / f"{table_name}.parquet"


def trade_event_partition_day(event_at: datetime) -> date:
    """Return the UTC calendar day used for trade dataset partitioning."""
    return require_utc_aware(event_at).date()


def partition_days_in_range(start_at: datetime, end_at: datetime) -> list[date]:
    """Return UTC calendar days overlapping a closed time range."""
    start_day = require_utc_aware(start_at).date()
    end_day = require_utc_aware(end_at).date()
    if end_day < start_day:
        return []
    days: list[date] = []
    current = start_day
    while current <= end_day:
        days.append(current)
        current += timedelta(days=1)
    return days


def dataset_trades_version_dir(root: Path, dataset_ref: DatasetRef) -> Path:
    """Return the version directory for a trade dataset."""
    dataset_id = dataset_ref.dataset_id
    if dataset_id.storage_stage is not None:
        return _canonical_layout_version_dir(root, dataset_ref)
    return (
        market_data_root(root)
        / "normalized"
        / dataset_id.instrument_id.value
        / dataset_id.data_type
        / dataset_id.timeframe.value
        / dataset_id.provider
        / dataset_id.source_id
        / f"v{dataset_ref.version}"
    )


def dataset_contract_trades_partitions_dir(root: Path, dataset_ref: DatasetRef) -> Path:
    """Return the session-date partition root for a contract trade dataset version."""
    dataset_id = dataset_ref.dataset_id
    if dataset_id.storage_stage is not None:
        return dataset_trades_version_dir(root, dataset_ref) / (
            f"{dataset_id.data_type}.{dataset_id.source_id}.partitions"
        )
    return dataset_trades_version_dir(root, dataset_ref) / "partitions"


def dataset_contract_trades_partition_path(
    root: Path,
    dataset_ref: DatasetRef,
    session_date: date,
) -> Path:
    """Return the Parquet path for one session-date partition."""
    partition_dir = (
        dataset_contract_trades_partitions_dir(root, dataset_ref)
        / f"session_date={session_date.isoformat()}"
    )
    return partition_dir / "trades.parquet"


def dataset_trades_partitions_dir(root: Path, dataset_ref: DatasetRef) -> Path:
    """Return the day-partition root for a trade dataset version."""
    dataset_id = dataset_ref.dataset_id
    if dataset_id.storage_stage is not None:
        return dataset_trades_version_dir(root, dataset_ref) / (
            f"{dataset_id.data_type}.{dataset_id.source_id}.partitions"
        )
    return dataset_trades_version_dir(root, dataset_ref) / "partitions"


def dataset_trades_partition_path(root: Path, dataset_ref: DatasetRef, day: date) -> Path:
    """Return the Parquet path for one UTC day partition."""
    partition_dir = dataset_trades_partitions_dir(root, dataset_ref) / f"day={day.isoformat()}"
    return partition_dir / "trades.parquet"


def dataset_import_manifest_path(root: Path, dataset_ref: DatasetRef) -> Path:
    """Return the import manifest path for a trade dataset version."""
    dataset_id = dataset_ref.dataset_id
    if dataset_id.storage_stage is not None:
        return dataset_trades_version_dir(root, dataset_ref) / (
            f"{dataset_id.data_type}.{dataset_id.source_id}.import_manifest.json"
        )
    return dataset_trades_version_dir(root, dataset_ref) / "import_manifest.json"


def list_contract_session_dates(root: Path, dataset_ref: DatasetRef) -> list[date]:
    """Return sorted session dates present for a contract trade dataset version."""
    partitions_dir = dataset_contract_trades_partitions_dir(root, dataset_ref)
    if not partitions_dir.exists():
        return []
    session_dates: list[date] = []
    for partition_dir in partitions_dir.iterdir():
        if not partition_dir.is_dir() or not partition_dir.name.startswith("session_date="):
            continue
        session_dates.append(date.fromisoformat(partition_dir.name.split("=", 1)[1]))
    return sorted(session_dates)


def roll_schedules_base_dir(root: Path, *, product: str, policy_slug: str) -> Path:
    """Return the roll-schedule directory for one product and policy."""
    return market_data_root(root) / "continuous" / "schedules" / product / policy_slug


def roll_schedule_version_dir(
    root: Path,
    *,
    product: str,
    policy_slug: str,
    version: int,
) -> Path:
    """Return the storage directory for one roll schedule version."""
    return roll_schedules_base_dir(root, product=product, policy_slug=policy_slug) / f"v{version}"


def roll_schedule_parquet_path(
    root: Path,
    *,
    product: str,
    policy_slug: str,
    version: int,
) -> Path:
    """Return the Parquet path for one roll schedule version."""
    return (
        roll_schedule_version_dir(
            root,
            product=product,
            policy_slug=policy_slug,
            version=version,
        )
        / "schedule.parquet"
    )


def roll_schedule_manifest_path(
    root: Path,
    *,
    product: str,
    policy_slug: str,
    version: int,
) -> Path:
    """Return the manifest path for one roll schedule version."""
    return (
        roll_schedule_version_dir(
            root,
            product=product,
            policy_slug=policy_slug,
            version=version,
        )
        / "manifest.json"
    )


def continuous_trades_manifest_path(root: Path, dataset_ref: DatasetRef) -> Path:
    """Return the continuous trades manifest path for one dataset version."""
    dataset_id = dataset_ref.dataset_id
    if dataset_id.storage_stage is not None:
        return dataset_trades_version_dir(root, dataset_ref) / (
            f"{dataset_id.data_type}.{dataset_id.source_id}.continuous_manifest.json"
        )
    return dataset_trades_version_dir(root, dataset_ref) / "continuous_manifest.json"


def list_continuous_session_dates(root: Path, dataset_ref: DatasetRef) -> list[date]:
    """Return sorted session dates present for a continuous trade dataset version."""
    return list_contract_session_dates(root, dataset_ref)
