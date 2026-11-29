"""Shared single-batch and chunked ETL entity pipeline execution helpers."""

import os
from datetime import datetime
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple
import pandas as pd

from utils.file_handler import read_csv_safe, save_curated_and_bad
from utils.logger import log_pipeline_summary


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
) -> dict:
    """
    Execute validation -> transformation -> curated/DLQ CSV output for a banking dataset.
    Supports both single-shot in-memory loads (chunksize=None) and streaming chunked loads.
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

        for chunk_idx, chunk in enumerate(
            pd.read_csv(raw_path, chunksize=chunksize, dtype=dtype), start=1
        ):
            total_raw += len(chunk)
            good_chunk, bad_chunk = validate_fn(chunk, *valid_id_sets)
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
