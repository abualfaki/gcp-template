"""Manager role utilities for excluding managers from bonuses."""
import pandas as pd
import logging
from typing import Dict

logger = logging.getLogger(__name__)

def _normalize_bool_series(s: pd.Series) -> pd.Series:
    """Normalize boolean series from various string formats."""
    return s.fillna("").astype(str).str.strip().str.lower().isin(["true", "t", "yes", "y", "1"])

def get_is_manager_map(gsheet_client, config) -> Dict[str, bool]:
    """
    Read 'mentor roles' and return an alias-aware map.
    
    NEW: Can also read from the mentor SCD2 effective table for historical accuracy.
    
    Returns:
        Dictionary mapping mentor names (full, display, first) to manager status
    """
    from etl_mentor_incentives.utils.gsheet_utils import GSheetClient
    
    # Try to get from SCD2 effective table first (more accurate)
    try:
        scd2_df = gsheet_client.open_df(
            config.MENTEE_SOURCE_DATA,  # Use MENTEE_SOURCE_DATA directly
            "mentor scd2 effective"  # From our new T6 system
        )
        
        if not scd2_df.empty:
            # Get current managers from SCD2 table
            # Convert is_current to string for consistent comparison
            scd2_df['is_current'] = scd2_df['is_current'].astype(str).str.lower()
            current_managers = scd2_df[
                scd2_df['is_current'].isin(['yes', 'true', '1'])
            ]
            
            if not current_managers.empty:
                logger.info(f"Using SCD2 effective table for manager status ({len(current_managers)} mentors)")
                return _build_manager_map_from_df(current_managers, ['mentor_name', 'mentor_display'])
                
    except Exception as e:
        logger.debug(f"Could not load from SCD2 table: {e}")
    
    # Fallback to legacy mentor roles sheet
    try:
        roles = gsheet_client.open_df(config.MENTEE_SOURCE_DATA, config.MENTOR_ROLE_TAB)
    except Exception:
        roles = pd.DataFrame()
    
    if roles.empty:
        logger.warning("No manager data found in either SCD2 or mentor roles sheet")
        return {}
    
    # Find name column
    name_col = next(
        (c for c in ["mentor name", "mentor", "name", "Mentor", "Mentor Name", "Name"]
         if c in roles.columns),
        None
    )
    if not name_col:
        return {}
    
    # Find is_manager column
    if "is_manager" not in roles.columns:
        if "is manager" in roles.columns:
            roles["is_manager"] = roles["is manager"]
        elif "role" in roles.columns:
            roles["is_manager"] = roles["role"].astype(str).str.contains("manager", case=False, na=False)
        else:
            roles["is_manager"] = False
    
    return _build_manager_map_from_df(roles, [name_col])

def _build_manager_map_from_df(df: pd.DataFrame, name_columns: list) -> Dict[str, bool]:
    """
    Build manager map from DataFrame with proper alias handling.
    
    Args:
        df: DataFrame containing mentor data with is_manager column
        name_columns: List of column names to use for name mapping
        
    Returns:
        Dictionary mapping mentor names to manager status
    """
    # Optional display column
    disp_col = next(
        (c for c in ["mentor_display", "display", "Display", "Mentor Display"]
         if c in df.columns),
        None
    )
    
    # Base normalization
    df = df.copy()
    primary_name_col = name_columns[0]
    
    df["_full_lc"] = df[primary_name_col].astype(str).str.replace(r"\s+", " ", regex=True).str.strip().str.lower()
    df["_first_lc"] = df["_full_lc"].str.split().str[0]
    df["_is_mgr"] = _normalize_bool_series(df["is_manager"]).astype("boolean").fillna(False)
    
    # Build alias index with precedence: any True beats False
    idx = {}
    
    def _set_key(k: str, val: bool):
        k = (k or "").strip().lower()
        if not k:
            return
        if (k not in idx) or (val and not idx[k]):
            idx[k] = bool(val)
    
    for _, r in df.iterrows():
        _set_key(r["_full_lc"], r["_is_mgr"])
        _set_key(r["_first_lc"], r["_is_mgr"])
        if disp_col and pd.notna(df.at[_, disp_col]):
            _set_key(str(df.at[_, disp_col]).strip().lower(), r["_is_mgr"])
    
    # Warn on ambiguous first names
    amb = (df.groupby("_first_lc")["_is_mgr"].nunique() > 1)
    ambiguous = sorted(amb[amb].index.tolist())
    if ambiguous:
        logger.warning(
            f"Ambiguous first names in mentor data: {ambiguous}. "
            "Consider using full names or add specific alias column."
        )
    
    return idx

def attach_is_manager(df: pd.DataFrame, 
                     mentor_cols: list = None,
                     gsheet_client = None,
                     config = None) -> pd.DataFrame:
    """
    Add/overwrite df['is_manager'] from mentor roles.
    
    Uses multiple columns for matching:
    - Exact match on values in mentor_cols
    - First-name alias of those columns
    
    Args:
        df: DataFrame to add is_manager column to
        mentor_cols: List of columns to check for mentor names
        gsheet_client: Optional, if not provided will use cached map
        config: Optional, if not provided will use cached map
    
    Returns:
        DataFrame with is_manager boolean column
    """
    df = df.copy()
    
    # Try to get manager map
    if gsheet_client and config:
        mgr_map = get_is_manager_map(gsheet_client, config)
    else:
        # Use cached/global map if available
        mgr_map = getattr(attach_is_manager, '_cached_map', {})
    
    if not mgr_map:
        df["is_manager"] = False
        return df
    
    if mentor_cols is None:
        mentor_cols = [c for c in ["mentor name", "mentor", "mentor_display"] 
                      if c in df.columns]
    
    if not mentor_cols:
        df["is_manager"] = False
        return df
    
    # Build hits across all provided columns + their first-name aliases
    hits = pd.Series(False, index=df.index, dtype=bool)
    
    for c in mentor_cols:
        vals = df[c].astype(str).str.strip().str.lower()
        # Full value
        hits = hits | vals.map(mgr_map).fillna(False)
        # First-name alias
        first = vals.str.split().str[0]
        hits = hits | first.map(mgr_map).fillna(False)
    
    df["is_manager"] = pd.Series(hits).astype("boolean").fillna(False).astype(bool)
    return df

def exclude_manager_candidates(df: pd.DataFrame, 
                               mentor_col: str = "mentor name",
                               gsheet_client = None,
                               config = None) -> tuple:
    """
    Returns:
    - df_out: same as df with boolean 'is_manager'
    - df_non_mgr: managers filtered out
    """
    cols = [mentor_col]
    if "mentor_display" in df.columns:
        cols.append("mentor_display")
    
    df_out = attach_is_manager(df, mentor_cols=cols, 
                              gsheet_client=gsheet_client, 
                              config=config)
    return df_out, df_out.loc[~df_out["is_manager"]]

# Cache for the manager map (avoid repeated sheet reads)
def cache_manager_map(gsheet_client, config):
    """Cache the manager map for repeated use."""
    mgr_map = get_is_manager_map(gsheet_client, config)
    attach_is_manager._cached_map = mgr_map
    logger.info(f"Cached manager map with {len(mgr_map)} entries")
    return mgr_map
