"""Shared Dead Letter Queue (DLQ) splitting and audit annotation helper."""

from typing import Callable, List, Tuple, Union
import pandas as pd

RuleSpec = Tuple[pd.Series, str, Union[str, Callable[[object], str]]]


def build_dlq_row(
    row: pd.Series,
    rejection_reason: str,
    validation_stage: str,
    pipeline_name: str,
) -> dict:
    """Build a single DLQ dict row from a raw data Series and audit metadata."""
    now_str = pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S")
    d = row.to_dict()
    d["rejection_reason"] = rejection_reason
    d["validation_stage"] = validation_stage
    d["pipeline_name"] = pipeline_name
    d["processed_at"] = now_str
    return d


def split_and_annotate_dlq(
    df_raw: pd.DataFrame,
    rules: List[RuleSpec],
    pipeline_name: str,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Split df_raw into (good_df, bad_df) from boolean rules and attach DLQ audit metadata."""
    is_bad = rules[0][0]
    for mask, _, _ in rules[1:]:
        is_bad = is_bad | mask

    bad_df = df_raw[is_bad].copy()
    good_df = df_raw[~is_bad].copy()

    if not bad_df.empty:
        now_str = pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S")
        reasons_list = []
        stages_list = []

        for idx in bad_df.index:
            reasons = []
            stages = []
            for mask, stage, reason_or_fn in rules:
                if mask.loc[idx]:
                    reasons.append(reason_or_fn(idx) if callable(reason_or_fn) else reason_or_fn)
                    stages.append(stage)

            reasons_list.append("; ".join(reasons))
            stages_list.append("; ".join(dict.fromkeys(stages)))

        bad_df["rejection_reason"] = reasons_list
        bad_df["validation_stage"] = stages_list
        bad_df["pipeline_name"] = pipeline_name
        bad_df["processed_at"] = now_str

    return good_df, bad_df

