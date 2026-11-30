"""Shared single-batch and chunked ETL entity pipeline execution helpers."""

import os
from datetime import datetime
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple
import pandas as pd

from utils.file_handler import read_csv_safe, save_curated_and_bad
from utils.logger import log_pipeline_summary


def _normalize_pk_series(series: pd.Series) -> pd.Series:
    """Normalize PK values to canonical strings so int64 (1) and float64 (1.0) match."""
    return series.astype(str).str.strip().str.replace(r"^([+-]?\d+)\.0+$", r"\1", regex=True)


def _apply_cross_chunk_duplicate_check(
    df: pd.DataFrame,
    pk_col: str,
    seen_ids: Set,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Quarantine rows whose PK was already emitted as clean in a prior chunk.

    Returns (remaining_df, cross_chunk_bad_df). ``seen_ids`` is NOT mutated
    here; the caller adds validated clean PKs after ``validate_fn`` runs so
    rows that fail validation or have missing PKs never pollute ``seen_ids``.

    Design note: within-chunk duplicates are caught by the validator via
    ``df.duplicated(..., keep=False)`` (rejecting all copies inside one chunk).
    Cross-chunk duplicates use keep-first semantics because chunk N is already
    streamed to curated CSV before chunk N+1 is read: only later occurrences
    matching a previously emitted clean PK are quarantined here.
    Null/blank PKs are skipped so the per-chunk validator classifies them under
    ``Schema Integrity``.
    """
    from validation.dlq import build_dlq_row

    if pk_col not in df.columns:
        return df, pd.DataFrame()

    raw_pk = df[pk_col]
    pk_series = _normalize_pk_series(raw_pk)
    non_empty = raw_pk.notna() & (pk_series != "") & (~pk_series.str.lower().isin({"nan", "none"}))
    is_cross_dup = non_empty & pk_series.isin(seen_ids)

    bad_rows = []
    for idx in df.index[is_cross_dup]:
        pk_val = pk_series.loc[idx]
        bad_rows.append(
            build_dlq_row(
                row=df.loc[idx],
                rejection_reason=f"Duplicate {pk_col} {pk_val!r} (seen in earlier chunk)",
                validation_stage="Primary Key Constraint",
                pipeline_name="cross_chunk_pk_check",
            )
        )

    cross_bad = pd.DataFrame(bad_rows) if bad_rows else pd.DataFrame()
    surviving = df[~is_cross_dup]

    return surviving, cross_bad


def load_valid_id_set(curated_path: str, id_column: str, error_hint: str = "") -> Set[int]:
    """Load integer primary-key IDs from an upstream curated CSV for referential integrity."""
    if not os.path.exists(curated_path):
        hint = f" {error_hint}" if error_hint else ""
        raise FileNotFoundError(f"Curated file not found at: {curated_path}.{hint}")
    df = pd.read_csv(curated_path, usecols=[id_column])
    return set(df[id_column].astype(int))


def run_entity_pipeline(
    pipeline_name: str,
    raw_path: str,
    curated_path: str,
    bad_path: str,
    validate_fn: Callable,
    transform_fn: Callable,
    logger,
    parent_refs: Sequence[Tuple[str, str, str]] = (),
    dtype: Optional[Dict[str, type]] = None,
    chunksize: Optional[int] = None,
    pk_col: Optional[str] = None,
) -> dict:
    """
    Execute validation -> transformation -> curated/DLQ CSV output for a banking dataset.
    Supports both single-shot in-memory loads (chunksize=None) and streaming chunked loads.

    When ``pk_col`` is supplied and ``chunksize`` is set, the runner tracks every PK it
    has already emitted as clean across chunks and quarantines later occurrences with
    stage "Primary Key Constraint" before they can pass validation.
    """
    start_time = datetime.now()
    logger.info(f"Starting {pipeline_name}. Reading from {raw_path}...")

    valid_id_sets: List[Set[int]] = []
    for ref_path, id_col, hint in parent_refs:
        ids = load_valid_id_set(ref_path, id_col, hint)
        logger.info(f"Loaded {len(ids):,} valid '{id_col}' IDs from {ref_path}.")
        valid_id_sets.append(ids)

    if chunksize is None:
        df_raw = read_csv_safe(raw_path, dtype=dtype)
        total_raw = len(df_raw)
        good_df, bad_df = validate_fn(df_raw, *valid_id_sets)
        clean_df = transform_fn(good_df)
        save_curated_and_bad(clean_df, bad_df, curated_path, bad_path)
        total_curated = len(clean_df)
        total_bad = len(bad_df)
    else:
        for out_path in (curated_path, bad_path):
            out_dir = os.path.dirname(out_path)
            if out_dir:
                os.makedirs(out_dir, exist_ok=True)

        total_raw = 0
        total_curated = 0
        total_bad = 0
        first_good = True
        first_bad = True
        seen_pks: Set = set()  # cross-chunk PK deduplication state

        for chunk_idx, chunk in enumerate(
            pd.read_csv(raw_path, chunksize=chunksize, dtype=dtype), start=1
        ):
            total_raw += len(chunk)

            # Pre-filter: remove rows whose PK was already emitted clean in a prior chunk
            if pk_col:
                chunk, cross_bad = _apply_cross_chunk_duplicate_check(chunk, pk_col, seen_pks)
            else:
                cross_bad = pd.DataFrame()

            good_chunk, bad_chunk = validate_fn(chunk, *valid_id_sets)

            # Merge cross-chunk DLQ rows with within-chunk DLQ rows
            if not cross_bad.empty:
                # Align columns: pad missing columns so concat works cleanly
                for col in bad_chunk.columns:
                    if col not in cross_bad.columns:
                        cross_bad[col] = None
                for col in cross_bad.columns:
                    if col not in bad_chunk.columns:
                        bad_chunk[col] = None
                bad_chunk = pd.concat([cross_bad, bad_chunk], ignore_index=True)

            # Update seen_pks with the PKs of rows that passed validation in this chunk
            if pk_col and not good_chunk.empty and pk_col in good_chunk.columns:
                seen_pks.update(_normalize_pk_series(good_chunk[pk_col]).tolist())

            clean_chunk = transform_fn(good_chunk)

            total_curated += len(clean_chunk)
            total_bad += len(bad_chunk)

            if not clean_chunk.empty:
                clean_chunk.to_csv(
                    curated_path,
                    mode="w" if first_good else "a",
                    index=False,
                    header=first_good,
                )
                first_good = False

            if not bad_chunk.empty:
                bad_chunk.to_csv(
                    bad_path,
                    mode="w" if first_bad else "a",
                    index=False,
                    header=first_bad,
                )
                first_bad = False

            logger.info(
                f"Chunk {chunk_idx}: processed {len(chunk):,} rows | "
                f"Curated so far: {total_curated:,} | Bad so far: {total_bad:,}"
            )

    end_time = datetime.now()
    return log_pipeline_summary(
        pipeline_name=pipeline_name,
        start_time=start_time,
        end_time=end_time,
        total_records=total_raw,
        curated_records=total_curated,
        bad_records=total_bad,
    )
