"""Data manipulation utilities."""
import re
import json
import math
import pandas as pd
import numpy as np
from typing import Any, Union, List, Set, Dict, Optional


# ==================== Constants ====================
NA_VALS = {"", "na", "n/a", "none", "nan", None}


# ==================== Normalization ====================
def normalize_headers(cols: pd.Index) -> pd.Index:
    """
    Normalize column headers to lowercase with single spaces.
    
    Args:
        cols: Column index
    
    Returns:
        Normalized column index
    
    Examples:
        >>> normalize_headers(pd.Index(["Name  ", "EMAIL", "Phone Number"]))
        Index(['name', 'email', 'phone number'], dtype='object')
    """
    return (
        pd.Index(cols)
        .str.strip()
        .str.lower()
        .str.replace(r"\s+", " ", regex=True)
    )


def normalize_module_cols(df: pd.DataFrame, module_cols: List[str]) -> pd.DataFrame:
    """
    Normalize module mentor columns.
    
    Ensures all module columns exist and are cleaned:
    - Fills missing with empty string
    - Strips whitespace
    - Converts to lowercase
    - Replaces NA values with empty string
    
    Args:
        df: DataFrame to normalize
        module_cols: List of module column names (e.g., ["module 0 mentor", ...])
    
    Returns:
        DataFrame with normalized module columns
    """
    df = df.copy()
    
    for c in module_cols:
        if c not in df.columns:
            df[c] = ""
        df[c] = (
            df[c]
            .fillna("")
            .astype(str)
            .str.strip()
            .str.lower()
            .apply(lambda x: "" if x in NA_VALS else x)
        )
    
    return df


# ==================== Type Conversions ====================
def to_int_or_zero(x: Any, fill_na: bool = False) -> Union[int, None]:
    """
    Convert value to int, preserving missing values as None by default.
    
    Handles:
    - Numbers: "123", 45.67 → 123, 45
    - Strings: "2.0" → 2
    - Empty/NA: "", "N/A", None → None (if fill_na=False) or 0 (if fill_na=True)
    - Invalid: "abc" → None (if fill_na=False) or 0 (if fill_na=True)
    
    Args:
        x: Value to convert
        fill_na: If True, return 0 for missing/invalid values. 
                 If False, return None for missing/invalid values.
    
    Returns:
        Integer value, None, or 0 depending on fill_na setting
    
    Examples:
        >>> to_int_or_zero("123")
        123
        >>> to_int_or_zero("45.67")
        45
        >>> to_int_or_zero("N/A")
        None
        >>> to_int_or_zero("N/A", fill_na=True)
        0
        >>> to_int_or_zero("abc")
        None
    """
    if pd.isna(x):
        return 0 if fill_na else None
    
    try:
        v = str(x).strip()
        if v == "" or v.lower() in {"na", "n/a", "none"}:
            return 0 if fill_na else None
        return int(float(v))
    except Exception:
        return 0 if fill_na else None



def to_float_or_zero(x: Any, fill_na: bool = True) -> Union[float, None]:
    """
    Convert value to float, returning 0.0 or None for invalid values.
    
    Args:
        x: Value to convert
        fill_na: If True, return 0.0 for missing/invalid values.
                 If False, return None for missing/invalid values.
    
    Returns:
        Float value, 0.0, or None depending on fill_na setting
    
    Examples:
        >>> to_float_or_zero("123.45")
        123.45
        >>> to_float_or_zero("invalid")
        0.0
        >>> to_float_or_zero("invalid", fill_na=False)
        None
    """
    if pd.isna(x):
        return 0.0 if fill_na else None
    
    try:
        v = str(x).strip()
        if v == "" or v.lower() in {"na", "n/a", "none"}:
            return 0.0 if fill_na else None
        return float(v)
    except Exception:
        return 0.0 if fill_na else None



def to_bool_gsheet(x: Any) -> bool:
    """
    Convert Google Sheets boolean-like value to bool.
    
    Recognizes common Google Sheets boolean representations:
    - TRUE, true, True
    - YES, yes, Yes
    - 1, "1"
    - Y, y
    - active, Active
    
    Args:
        x: Value to convert
    
    Returns:
        Boolean value
    
    Examples:
        >>> to_bool_gsheet("TRUE")
        True
        >>> to_bool_gsheet("yes")
        True
        >>> to_bool_gsheet("FALSE")
        False
    """
    s = str(x).strip().lower()
    return s in ("true", "1", "yes", "y", "active")


def coerce_price(val: Any) -> float:
    """
    Coerce price value to float (handles currency symbols).
    
    Args:
        val: Price value (can include $, commas, etc.)
    
    Returns:
        Float price value
    
    Examples:
        >>> coerce_price("$1,234.56")
        1234.56
        >>> coerce_price("500")
        500.0
    """
    if pd.isna(val):
        return 0.0
    
    s = str(val)
    # Remove all non-numeric except decimal point and minus
    s = re.sub(r"[^\d.\-]", "", s)
    
    try:
        return float(s) if s else 0.0
    except Exception:
        return 0.0


# ==================== Identity & Keys ====================
def uid_of(row: pd.Series) -> str:
    """
    Generate a unique identifier for a mentee using email or name.
    
    Args:
        row: DataFrame row with 'email' and 'mentee' columns
        
    Returns:
        str: Unique identifier
    """
    # Try email first
    if pd.notna(row.get('email')):
        clean = clean_email(row['email'])
        if clean:  # If email cleaned successfully
            return clean
    
    # Fallback to mentee name if no valid email
    if pd.notna(row.get('mentee')):
        clean_mentee = clean_name(row['mentee'])
        if clean_mentee:
            return f"name_{clean_mentee.lower().replace(' ', '_')}"
    
    # Last resort
    return 'unknown'


def fingerprint(row: pd.Series, fields: List[str]) -> str:
    """
    Create a stable fingerprint from specified fields.
    
    Used for change detection in SCD (Slowly Changing Dimensions).
    
    Args:
        row: DataFrame row
        fields: List of field names to include in fingerprint
    
    Returns:
        Pipe-delimited fingerprint string
    
    Examples:
        >>> row = pd.Series({"name": "John", "status": "active", "level": "2"})
        >>> fingerprint(row, ["name", "status", "level"])
        'john|active|2'
    """
    values = []
    for field in fields:
        val = row.get(field, "")
        values.append(str(val).strip())
    return "|".join(values)


# ==================== Module Helpers ====================
def row_unique_mentors(row: pd.Series, module_cols: List[str]) -> pd.Series:
    """
    Extract unique mentors from module columns in a row.
    
    Args:
        row: DataFrame row
        module_cols: List of module column names
    
    Returns:
        Series with:
        - mentor list combined: Display string (e.g., "Jaret, Dan")
        - _mentor_list_raw: List for exploding (e.g., ["dan", "jaret"])
    
    Examples:
        >>> row = pd.Series({"module 0 mentor": "dan", "module 1 mentor": "jaret", "module 2 mentor": "dan"})
        >>> result = row_unique_mentors(row, ["module 0 mentor", "module 1 mentor", "module 2 mentor"])
        >>> result["mentor list combined"]
        'Dan, Jaret'
    """
    vals = []
    
    for c in module_cols:
        v = str(row.get(c, "")).strip().lower()
        if v and v not in NA_VALS:
            vals.append(v)
    
    # Get unique mentors, sorted alphabetically
    uniq = sorted(set(vals))
    
    # Display string with title case
    combined = ", ".join([v.title() for v in uniq])
    
    return pd.Series({
        "mentor list combined": combined,
        "_mentor_list_raw": uniq
    })


def modules_for_mentor_in_row(
    row: pd.Series,
    mentor: str,
    module_cols: Optional[List[str]] = None,
    na_vals: Optional[Set[str]] = None
) -> List[int]:
    """
    Return a sorted list of module numbers where mentor appears in row.
    
    Args:
        row: DataFrame row
        mentor: Mentor name to match (case-insensitive)
        module_cols: List of module column names (auto-detects if None)
        na_vals: Set of values to treat as empty
    
    Returns:
        Sorted list of module numbers (e.g., [0, 2, 5])
    
    Examples:
        >>> row = pd.Series({"module 0 mentor": "dan", "module 2 mentor": "dan", "module 5 mentor": "jaret"})
        >>> modules_for_mentor_in_row(row, "dan", ["module 0 mentor", "module 2 mentor", "module 5 mentor"])
        [0, 2]
    """
    na_vals = na_vals or NA_VALS
    mentor_lc = str(mentor).strip().lower()
    
    if not mentor_lc:
        return []
    
    # Auto-detect module columns if not provided
    if module_cols is None:
        module_cols = [
            c for c in row.index
            if re.search(r"\bmodule\s*\d+\s+mentor\b", str(c).lower())
        ]
    
    # Build column → module number map
    mod_map = _get_module_num_map(tuple(module_cols))
    
    # Find matches
    mods = []
    for c in module_cols:
        val = str(row.get(c, "")).strip().lower()
        if val and val not in na_vals and val == mentor_lc:
            n = mod_map.get(c)
            if n is not None:
                mods.append(n)
    
    return sorted(set(mods))


def _get_module_num_map(module_cols_tuple: tuple) -> Dict[str, int]:
    """
    Map each 'module X mentor' column name to its integer X.
    
    Cached for performance.
    
    Args:
        module_cols_tuple: Tuple of module column names
    
    Returns:
        Dict mapping column name to module number
    """
    m = {}
    for c in module_cols_tuple:
        match = re.search(r"(\d+)", str(c))
        if match:
            m[c] = int(match.group(1))
    return m


# ==================== Safe Series Extraction ====================
def get_series(
    df: pd.DataFrame,
    name: str,
    default: Any = "",
    dtype: Optional[type] = None
) -> pd.Series:
    """
    Safely extract a series from DataFrame.
    
    Handles:
    - Missing columns → returns default series
    - Duplicate column names → takes first
    - Type conversion → applies dtype if specified
    
    Args:
        df: DataFrame
        name: Column name
        default: Default value if column missing
        dtype: Target dtype (e.g., int, float, str)
    
    Returns:
        Series (existing or default)
    
    Examples:
        >>> df = pd.DataFrame({"a": [1, 2, 3]})
        >>> get_series(df, "b", default=0, dtype=int)
        0    0
        1    0
        2    0
        dtype: int64
    """
    if name not in df.columns:
        s = pd.Series([default] * len(df), index=df.index)
        return s.astype(dtype) if dtype is not None else s
    
    obj = df[name]
    
    # Handle duplicate column names (takes first)
    if isinstance(obj, pd.DataFrame):
        obj = obj.iloc[:, 0]
    
    # Apply dtype conversion
    if dtype is not None:
        try:
            return obj.astype(dtype)
        except Exception:
            return obj
    
    return obj


def pick_one_of(
    df: pd.DataFrame,
    candidates: List[str],
    fallback: str = ""
) -> pd.Series:
    """
    Pick the first existing column from candidates.
    
    Args:
        df: DataFrame
        candidates: List of column names to try
        fallback: Fallback value if none exist
    
    Returns:
        Series from first matching column or fallback series
    
    Examples:
        >>> df = pd.DataFrame({"name": ["John"], "email": ["john@ex.com"]})
        >>> pick_one_of(df, ["display_name", "name", "email"])
        0    John
        Name: name, dtype: object
    """
    for c in candidates:
        if c in df.columns:
            return df[c].astype(str)
    
    return pd.Series([fallback] * len(df), index=df.index)


# ==================== Formatting ====================
def format_usd(x: Union[int, float]) -> str:
    """
    Format number as USD currency string.
    
    Args:
        x: Numeric value
    
    Returns:
        Formatted string (e.g., "$1,234")
    
    Examples:
        >>> format_usd(1234.56)
        '$1,235'
        >>> format_usd(0)
        '$0'
    """
    try:
        v = float(x)
    except Exception:
        v = 0.0
    
    return f"${int(round(v, 0)):,}"


def format_progress_bar(filled: int, total: int = 4, filled_char: str = "█", empty_char: str = "░") -> str:
    """
    Create a visual progress bar.
    
    Args:
        filled: Number of filled slots
        total: Total number of slots
        filled_char: Character for filled slots
        empty_char: Character for empty slots
    
    Returns:
        Progress bar string
    
    Examples:
        >>> format_progress_bar(2, 4)
        '██░░'
        >>> format_progress_bar(0, 4)
        '░░░░'
    """
    filled = max(0, min(total, int(filled)))
    empty = total - filled
    return filled_char * filled + empty_char * empty


# ==================== Data Cleaning ====================
def clean_email(email: Union[str, pd.Series]) -> Union[str, pd.Series]:
    """
    Clean email address by:
    1. Converting to lowercase
    2. Stripping whitespace
    3. Filling NA values with empty string
    
    Args:
        email: String or Series of email addresses
        
    Returns:
        Cleaned email address(es) in same type as input
        
    Examples:
        >>> clean_email("  Test@EXAMPLE.com  ")
        'test@example.com'
        >>> clean_email(pd.Series(["TEST@example.com", None]))
        0    test@example.com
        1                   
        dtype: object
    """
    if isinstance(email, pd.Series):
        def clean_single_email(x):
            if pd.isna(x) or not str(x).strip():
                return None
            return str(x).lower().strip()
        
        return email.apply(clean_single_email)
                
    # Handle single value
    if pd.isna(email) or not str(email).strip():
        return None
    return str(email).lower().strip()


def clean_name(name: Union[str, pd.Series]) -> Union[str, pd.Series]:
    """
    Clean and normalize name(s).
    
    Args:
        name: Person's name as string or Series of names
    
    Returns:
        Cleaned name (trimmed, single spaces) as string or Series
    
    Examples:
        >>> clean_name("  John   Doe  ")
        'john doe'
        
        >>> clean_name(pd.Series(["  John   Doe  ", "Jane    Smith"]))
        0    john doe
        1    jane smith
        dtype: object
    """
    if isinstance(name, pd.Series):
        return (name
                .astype(str)
                .str.strip()
                .str.lower()
                .str.replace(r"\s+", " ", regex=True))
    
    return re.sub(r"\s+", " ", str(name).strip().lower())

def extract_name_from_email(email: str) -> str:
    """
    Extract display name from email address.
    
    Args:
        email: Email address
    
    Returns:
        Extracted name (title case)
    
    Examples:
        >>> extract_name_from_email("john.doe@example.com")
        'John Doe'
        >>> extract_name_from_email("mary_smith123@company.org")
        'Mary Smith'
    """
    email = str(email).strip().lower()
    
    # Validate email format
    if not email or "@" not in email:
        return ""
    
    # Get local part (before @)
    local_part = email.split("@")[0]
    
    # Replace common separators with spaces
    name = re.sub(r"[._\-+]+", " ", local_part)
    
    # Remove numbers
    name = re.sub(r"\d+", "", name)
    
    # Title case
    return name.strip().title()


# ==================== JSON Serialization ====================
def to_json_safe(obj: Any) -> Any:
    """
    Convert object to JSON-safe type.
    
    Handles:
    - pandas NA/NaT → None
    - datetime → ISO string
    - numpy types → native Python types
    - Infinity → None
    
    Args:
        obj: Object to convert
    
    Returns:
        JSON-safe value
    """
    # Handle pandas NA
    try:
        if pd.isna(obj):
            return None
    except Exception:
        pass
    
    # Handle datetime
    if isinstance(obj, (pd.Timestamp, np.datetime64)):
        ts = pd.to_datetime(obj, errors="coerce")
        return ts.isoformat() if pd.notna(ts) else None
    
    # Handle numpy types
    if isinstance(obj, (np.integer, np.floating)):
        try:
            val = float(obj)
            return val if math.isfinite(val) else None
        except Exception:
            return None
    
    # Handle lists/tuples/sets/dicts
    if isinstance(obj, (list, tuple, set, dict)):
        try:
            return json.dumps(obj, default=str)
        except Exception:
            return str(obj)
    
    # Handle infinity
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    
    return obj


def sanitize_for_gsheet(df: pd.DataFrame) -> pd.DataFrame:
    """
    Sanitize DataFrame for Google Sheets export.
    
    - Converts datetime to ISO strings
    - Replaces NaN/NaT/Inf with None
    - Handles pandas extension dtypes
    
    Args:
        df: DataFrame to sanitize
    
    Returns:
        Sanitized DataFrame
    """
    if df is None or df.empty:
        return pd.DataFrame()
    
    out = df.copy()
    
    # Replace infinities
    out = out.replace([np.inf, -np.inf], np.nan)
    
    # Convert datetime columns to ISO strings
    for c in out.columns:
        if pd.api.types.is_datetime64_any_dtype(out[c]):
            out[c] = pd.to_datetime(out[c], errors="coerce").apply(
                lambda x: x.isoformat() if pd.notna(x) else ""
            )
    
    # Convert extension dtypes to object
    for c in out.columns:
        if str(out[c].dtype) in ("Int64", "boolean", "Float64", "string"):
            out[c] = out[c].astype(object)
    
    # Replace pandas NA with None
    out = out.astype(object).where(pd.notna(out), None)
    
    # Apply cell-level sanitization
    for c in out.columns:
        out[c] = out[c].map(to_json_safe)
    
    return out


# ==================== Deduplication ====================
def dedupe_by_key(df: pd.DataFrame, key_cols: List[str], keep: str = "last") -> pd.DataFrame:
    """
    Deduplicate DataFrame by key columns.
    
    Args:
        df: DataFrame to deduplicate
        key_cols: List of key column names
        keep: Which duplicate to keep ('first', 'last')
    
    Returns:
        Deduplicated DataFrame
    """
    return df.drop_duplicates(subset=key_cols, keep=keep)


# ==================== Validation ====================
def validate_required_columns(df: pd.DataFrame, required_cols: List[str]) -> None:
    """
    Validate that required columns exist in DataFrame.
    
    Args:
        df: DataFrame to validate
        required_cols: List of required column names
    
    Raises:
        ValueError: If any required columns are missing
    """
    missing = [c for c in required_cols if c not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")


def validate_no_nulls(df: pd.DataFrame, cols: List[str]) -> None:
    """
    Validate that specified columns have no null values.
    
    Args:
        df: DataFrame to validate
        cols: List of column names to check
    
    Raises:
        ValueError: If any columns contain nulls
    """
    for col in cols:
        if col in df.columns:
            null_count = df[col].isna().sum()
            if null_count > 0:
                raise ValueError(f"Column '{col}' has {null_count} null values")