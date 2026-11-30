"""
Tests for cross-chunk primary key duplicate detection.

The pipeline_runner tracks PKs that were emitted as clean in earlier chunks
and quarantines later occurrences with stage "Primary Key Constraint", even
though each individual chunk would otherwise look valid on its own.
"""
import io
import os
import sys
import tempfile

import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.pipeline_runner import run_entity_pipeline
from validation.transaction_validation import validate_transactions
from transformation.transaction_transform import transform_transactions


# ---------------------------------------------------------------------------
# Minimal helpers
# ---------------------------------------------------------------------------

VALID_ACCOUNT_IDS = {1001, 1002, 1003}


def _make_txn_row(txn_id: int, account_id: int = 1001, amount: str = "100.00"):
    return {
        "transaction_id": txn_id,
        "account_id": account_id,
        "amount": amount,
        "txn_type": "Deposit",
        "channel": "ATM",
        "txn_date": "2026-01-01",
    }


def _write_csv(rows: list[dict], path: str):
    pd.DataFrame(rows).to_csv(path, index=False)


# ---------------------------------------------------------------------------
# 1. Cross-chunk duplicate is quarantined
# ---------------------------------------------------------------------------
def test_cross_chunk_duplicate_quarantined():
    """
    Chunk 1: txn_id=1 (clean) ← emitted to curated
    Chunk 2: txn_id=1 again   ← must be quarantined as "Primary Key Constraint"
    Chunk 2 also contains txn_id=2 (new, clean)
    Expected: curated has {1, 2}, bad has the second occurrence of txn_id=1
    """
    chunk1 = [_make_txn_row(1)]
    chunk2 = [_make_txn_row(1), _make_txn_row(2)]  # duplicate of chunk-1 PK + a new one

    with tempfile.TemporaryDirectory() as tmpdir:
        raw_path = os.path.join(tmpdir, "raw.csv")
        cur_path = os.path.join(tmpdir, "curated.csv")
        bad_path = os.path.join(tmpdir, "bad.csv")

        # Write all rows in one CSV; use chunksize=1 so they land in separate chunks
        _write_csv(chunk1 + chunk2, raw_path)

        result = run_entity_pipeline(
            pipeline_name="test_cross_chunk",
            raw_path=raw_path,
            curated_path=cur_path,
            bad_path=bad_path,
            validate_fn=lambda df: validate_transactions(df, VALID_ACCOUNT_IDS),
            transform_fn=transform_transactions,
            logger=_DummyLogger(),
            parent_refs=[],
            dtype={"amount": str},
            chunksize=1,  # one row per chunk → cross-chunk scenario is triggered
            pk_col="transaction_id",
        )

        assert os.path.exists(cur_path), "Curated file must be written"
        curated = pd.read_csv(cur_path)
        # Both unique IDs (1 and 2) should be curated
        assert set(curated["transaction_id"].astype(int).tolist()) == {1, 2}, (
            f"Expected curated IDs {{1, 2}}, got {set(curated['transaction_id'].tolist())}"
        )

        assert os.path.exists(bad_path), "DLQ file must be written (duplicate row)"
        bad = pd.read_csv(bad_path)
        assert len(bad) == 1, f"Expected 1 DLQ row, got {len(bad)}"
        assert bad.iloc[0]["validation_stage"] == "Primary Key Constraint"
        assert "1" in str(bad.iloc[0]["rejection_reason"])  # the PK value is in the message
        assert result["bad_records"] == 1
        assert result["curated_records"] == 2


# ---------------------------------------------------------------------------
# 2. Cross-chunk detection does NOT fire when PKs are genuinely unique
# ---------------------------------------------------------------------------
def test_no_false_positives_unique_pks_across_chunks():
    """
    Chunks of size 1, all unique PKs: none should be quarantined.
    """
    rows = [_make_txn_row(i) for i in range(1, 6)]

    with tempfile.TemporaryDirectory() as tmpdir:
        raw_path = os.path.join(tmpdir, "raw.csv")
        cur_path = os.path.join(tmpdir, "curated.csv")
        bad_path = os.path.join(tmpdir, "bad.csv")

        _write_csv(rows, raw_path)

        result = run_entity_pipeline(
            pipeline_name="test_no_fp",
            raw_path=raw_path,
            curated_path=cur_path,
            bad_path=bad_path,
            validate_fn=lambda df, *_: validate_transactions(df, VALID_ACCOUNT_IDS),
            transform_fn=transform_transactions,
            logger=_DummyLogger(),
            parent_refs=[],
            dtype={"amount": str},
            chunksize=1,
            pk_col="transaction_id",
        )

        curated = pd.read_csv(cur_path)
        assert len(curated) == 5
        assert result["bad_records"] == 0


# ---------------------------------------------------------------------------
# 3. Within-chunk duplicates are still caught by the existing validator
# ---------------------------------------------------------------------------
def test_within_chunk_duplicate_still_caught():
    """
    Two rows with the same PK in the same chunk must both be quarantined
    by the existing within-chunk validator (keep=False).
    """
    rows = [_make_txn_row(99), _make_txn_row(99)]  # same ID, same chunk

    with tempfile.TemporaryDirectory() as tmpdir:
        raw_path = os.path.join(tmpdir, "raw.csv")
        cur_path = os.path.join(tmpdir, "curated.csv")
        bad_path = os.path.join(tmpdir, "bad.csv")

        _write_csv(rows, raw_path)

        result = run_entity_pipeline(
            pipeline_name="test_within_chunk",
            raw_path=raw_path,
            curated_path=cur_path,
            bad_path=bad_path,
            validate_fn=lambda df, *_: validate_transactions(df, VALID_ACCOUNT_IDS),
            transform_fn=transform_transactions,
            logger=_DummyLogger(),
            parent_refs=[],
            dtype={"amount": str},
            chunksize=100,  # both rows fit in one chunk
            pk_col="transaction_id",
        )

        assert result["bad_records"] == 2
        assert result["curated_records"] == 0


# ---------------------------------------------------------------------------
# 4. Duplicate spanning 3 chunks: first occurrence clean, later two quarantined
# ---------------------------------------------------------------------------
def test_triple_cross_chunk_duplicates():
    """
    PK=42 appears in chunks 1, 3, and 5 (chunksize=1).
    Only the first occurrence should be curated; the other two are DLQ.
    """
    rows = [
        _make_txn_row(42),  # chunk 1 → clean
        _make_txn_row(10),  # chunk 2 → clean
        _make_txn_row(42),  # chunk 3 → cross-chunk dup → DLQ
        _make_txn_row(11),  # chunk 4 → clean
        _make_txn_row(42),  # chunk 5 → cross-chunk dup → DLQ
    ]

    with tempfile.TemporaryDirectory() as tmpdir:
        raw_path = os.path.join(tmpdir, "raw.csv")
        cur_path = os.path.join(tmpdir, "curated.csv")
        bad_path = os.path.join(tmpdir, "bad.csv")

        _write_csv(rows, raw_path)

        result = run_entity_pipeline(
            pipeline_name="test_triple_cross_chunk",
            raw_path=raw_path,
            curated_path=cur_path,
            bad_path=bad_path,
            validate_fn=lambda df, *_: validate_transactions(df, VALID_ACCOUNT_IDS),
            transform_fn=transform_transactions,
            logger=_DummyLogger(),
            parent_refs=[],
            dtype={"amount": str},
            chunksize=1,
            pk_col="transaction_id",
        )

        curated = pd.read_csv(cur_path)
        assert set(curated["transaction_id"].astype(int).tolist()) == {42, 10, 11}
        assert result["bad_records"] == 2  # the two later occurrences of 42


# ---------------------------------------------------------------------------
# Minimal logger stub
# ---------------------------------------------------------------------------
class _DummyLogger:
    def info(self, msg):
        pass

    def warning(self, msg):
        pass

    def error(self, msg, **kw):
        pass
