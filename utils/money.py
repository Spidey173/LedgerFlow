from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Optional
import pandas as pd

MONEY_QUANT = Decimal("0.01")
ZERO = Decimal("0")
LOAN_RECONCILIATION_TOLERANCE = Decimal("0.05")
_NULL_STRINGS = {"", "nan", "none", "null", "na", "<na>"}


def parse_decimal(value) -> Optional[Decimal]:
    """Parse a scalar value into Decimal via string representation without float64 math."""
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value if value.is_finite() else None
    if isinstance(value, bool):
        return None
    if isinstance(value, float):
        if pd.isna(value):
            return None
        raw = str(value)
    else:
        try:
            if pd.isna(value):
                return None
        except (TypeError, ValueError):
            pass
        raw = str(value).strip()

    if raw.lower() in _NULL_STRINGS:
        return None

    try:
        dec = Decimal(raw)
    except InvalidOperation:
        return None

    return dec if dec.is_finite() else None


def quantize_money(value) -> Optional[Decimal]:
    """Parse a scalar money value and quantize to 2 decimal places (ROUND_HALF_UP)."""
    dec = parse_decimal(value)
    if dec is None:
        return None
    return dec.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def parse_decimal_series(series: pd.Series) -> pd.Series:
    """Parse a pandas Series into an object Series of Decimal|None values."""
    if series.empty:
        return pd.Series([], index=series.index, dtype=object)
    # Iterate as object to preserve string/Decimal elements without float coercion
    values = [parse_decimal(v) for v in series.astype(object)]
    return pd.Series(values, index=series.index, dtype=object)


def quantize_money_series(series: pd.Series) -> pd.Series:
    """Parse and quantize a pandas Series of monetary values to 2 decimal places."""
    if series.empty:
        return pd.Series([], index=series.index, dtype=object)
    values = [quantize_money(v) for v in series.astype(object)]
    return pd.Series(values, index=series.index, dtype=object)
