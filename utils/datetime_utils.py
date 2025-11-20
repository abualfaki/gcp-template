"""Datetime utilities for timezone-aware operations."""
import re
import pandas as pd
from datetime import datetime
from typing import Union, Optional

# Timezone configuration (single source of truth)
# USE UTC FOR ALL DATA PIPELINE OPERATIONS
LOCAL_TZ = "UTC"

# DST handling (only matters for non-UTC timezones)
# - TZ_AMBIGUOUS: How to handle times that occur twice (e.g., DST "fall back")
#   "infer" = guess based on context, "NaT" = return NaT, or pass a boolean array

# - TZ_NONEXISTENT: How to handle times that don't exist (e.g., DST "spring forward")
#   "shift_forward" = shift to next valid time, "shift_backward" = shift to previous time
#   "NaT" = return NaT, or pass a timedelta
TZ_AMBIGUOUS = "infer"
TZ_NONEXISTENT = "shift_forward"

_TZ_PAT = re.compile(r'(Z$|[+-]\d{2}:\d{2}$|[+-]\d{4}$)', re.I)


def now_utc() -> pd.Timestamp:
    """
    Get current timestamp in UTC (timezone-aware).
    
    Returns:
        Timezone-aware Timestamp in UTC
    
    Example:
        >>> now_utc()
        Timestamp('2025-10-09 20:30:00+0000', tz='UTC')
    """
    # Hardcoded to UTC for performance and explicitness
    # Use now_local_ts() if you need configurable timezone
    return pd.Timestamp.now(tz='UTC')


def now_utc_naive() -> pd.Timestamp:
    """
    Get current timestamp in UTC (naive/no timezone).
    
    Returns:
        Naive UTC Timestamp
    
    Example:
        >>> now_utc_naive()
        Timestamp('2025-10-09 20:30:00')
    """
    return pd.Timestamp.now(tz='UTC').tz_localize(None)


def now_utc_iso() -> str:
    """
    Get current timestamp as ISO string in UTC.
    
    Returns:
        ISO formatted timestamp string with Z suffix
    
    Example:
        >>> now_utc_iso()
        '2025-10-09T20:30:00.123456Z'
    """
    return now_utc().isoformat().replace('+00:00', 'Z')


def now_local_ts(tz: str = LOCAL_TZ) -> pd.Timestamp:
    """
    Get current timestamp in configured timezone.
    
    Args:
        tz: Timezone (defaults to LOCAL_TZ from constants)
    
    Returns:
        Timezone-aware Timestamp in specified timezone
    
    Example:
        >>> now_local_ts()  # Uses LOCAL_TZ="UTC"
        Timestamp('2025-10-09 20:30:00+0000', tz='UTC')
        
        >>> now_local_ts("America/Toronto")
        Timestamp('2025-10-09 16:30:00-0400', tz='America/Toronto')
    """
    return pd.Timestamp.now(tz=tz)


def now_local_iso(tz: str = LOCAL_TZ) -> str:
    """
    Get current timestamp as ISO string in configured timezone.
    
    Args:
        tz: Timezone (defaults to LOCAL_TZ from constants)
    
    Returns:
        ISO formatted timestamp string
    
    Example:
        >>> now_local_iso()  # Uses LOCAL_TZ="UTC"
        '2025-10-09T20:30:00.123456Z'
    """
    ts = now_local_ts(tz)
    iso = ts.isoformat()
    # Replace +00:00 with Z for UTC
    if tz == 'UTC':
        iso = iso.replace('+00:00', 'Z')
    return iso


def _localize_naive_scalar(
    ts: pd.Timestamp,
    tz: str = 'UTC',
    ambiguous: str = TZ_AMBIGUOUS,
    nonexistent: str = TZ_NONEXISTENT
) -> pd.Timestamp:
    """
    Localize a single naive Timestamp using a one-element DatetimeIndex.
    
    This is needed because scalar .tz_localize doesn't support ambiguous='infer'.
    
    Args:
        ts: Naive Timestamp to localize
        tz: Target timezone (default: UTC)
        ambiguous: How to handle ambiguous times during DST
        nonexistent: How to handle nonexistent times during DST
    
    Returns:
        Timezone-aware Timestamp
    """
    idx = pd.DatetimeIndex([ts])
    idx = idx.tz_localize(tz, ambiguous=ambiguous, nonexistent=nonexistent)
    return idx[0]


def _coerce_one_to_utc(
    x: Union[str, pd.Timestamp, datetime, None],
    tz: str = 'UTC',
    ambiguous: str = TZ_AMBIGUOUS,
    nonexistent: str = TZ_NONEXISTENT
) -> pd.Timestamp:
    """
    Coerce a single value to tz-aware Timestamp in UTC.
    
    Handles:
    - pandas Timestamp (naive or aware)
    - Python datetime (naive or aware)
    - String representations (ISO, common formats)
    - None/NaN/empty strings
    
    Args:
        x: Value to coerce
        tz: Target timezone (default: UTC)
        ambiguous: How to handle ambiguous times
        nonexistent: How to handle nonexistent times
    
    Returns:
        Timezone-aware Timestamp or pd.NaT if invalid
    """
    # Handle None/NaN/empty
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return pd.NaT
    if isinstance(x, str) and x.strip() == "":
        return pd.NaT
    
    # pandas Timestamp
    if isinstance(x, pd.Timestamp):
        if x.tz is None:
            return _localize_naive_scalar(x, tz, ambiguous, nonexistent)
        return x.tz_convert(tz)
    
    # Python datetime
    if isinstance(x, datetime):
        t = pd.Timestamp(x)
        if t.tz is None:
            return _localize_naive_scalar(t, tz, ambiguous, nonexistent)
        return t.tz_convert(tz)
    
    # String or other
    s = str(x).strip()
    if not s:
        return pd.NaT
    
    # Check if string has timezone info
    has_tz = bool(_TZ_PAT.search(s))
    
    try:
        if has_tz:
            # Parse as aware (UTC/offset) then convert
            return pd.to_datetime(s, errors="coerce", utc=True).tz_convert(tz)
        else:
            # Parse as naive UTC time
            ts = pd.to_datetime(s, errors="coerce")
            if pd.isna(ts):
                return pd.NaT
            return _localize_naive_scalar(ts, tz, ambiguous, nonexistent)
    except Exception:
        # Last chance fallback
        ts = pd.to_datetime(s, errors="coerce")
        if pd.isna(ts):
            return pd.NaT
        if getattr(ts, "tz", None) is None:
            return _localize_naive_scalar(ts, tz, ambiguous, nonexistent)
        return ts.tz_convert(tz)


def to_utc_series(
    series: pd.Series,
    tz: str = 'UTC',
    ambiguous: str = TZ_AMBIGUOUS,
    nonexistent: str = TZ_NONEXISTENT
) -> pd.Series:
    """
    Convert Series to tz-aware Series in UTC.
    
    Safe with mixed inputs (strings, naive timestamps, aware timestamps, NaT).
    
    Args:
        series: Input Series
        tz: Target timezone (default: UTC)
        ambiguous: How to handle ambiguous times
        nonexistent: How to handle nonexistent times
    
    Returns:
        Timezone-aware Series in UTC
    """
    return series.apply(
        lambda v: _coerce_one_to_utc(v, tz, ambiguous, nonexistent)
    )


def coerce_time_cols(
    df: pd.DataFrame,
    cols: list,
    tz: str = 'UTC',
    ambiguous: str = TZ_AMBIGUOUS,
    nonexistent: str = TZ_NONEXISTENT
) -> pd.DataFrame:
    """
    Coerce specified datetime columns to UTC.
    
    Args:
        df: DataFrame to modify
        cols: List of column names to coerce
        tz: Target timezone (default: UTC)
        ambiguous: How to handle ambiguous times
        nonexistent: How to handle nonexistent times
    
    Returns:
        DataFrame with coerced columns (modifies in place)
    """
    for c in cols:
        if c in df.columns:
            df[c] = to_utc_series(
                df[c], 
                tz=tz, 
                ambiguous=ambiguous, 
                nonexistent=nonexistent
            )
    return df


def format_timestamp(ts: pd.Timestamp, format: str = "iso") -> str:
    """
    Format timestamp as string.
    
    Args:
        ts: Timestamp to format
        format: Output format ('iso', 'date', 'datetime', 'human')
    
    Returns:
        Formatted string
    """
    if pd.isna(ts):
        return ""
    
    if format == "iso":
        return ts.isoformat().replace('+00:00', 'Z')
    elif format == "date":
        return ts.strftime("%Y-%m-%d")
    elif format == "datetime":
        return ts.strftime("%Y-%m-%d %H:%M:%S")
    elif format == "human":
        return ts.strftime("%B %d, %Y at %I:%M %p UTC")
    else:
        return str(ts)


def parse_timestamp(
    value: Union[str, datetime, pd.Timestamp],
    tz: str = 'UTC'
) -> pd.Timestamp:
    """
    Parse any timestamp-like value to timezone-aware Timestamp in UTC.
    
    Args:
        value: Value to parse
        tz: Target timezone (default: UTC)
    
    Returns:
        Timezone-aware Timestamp or pd.NaT
    """
    return _coerce_one_to_utc(value, tz=tz)


# Backwards compatibility aliases
now_local_ts = now_utc
now_local_iso = now_utc_iso