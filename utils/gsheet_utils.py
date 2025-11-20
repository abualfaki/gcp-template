"""Google Sheets utilities for reading and writing data."""
import json
import math
import os
import pandas as pd
import numpy as np
import gspread
from google.oauth2 import service_account
from gspread.exceptions import WorksheetNotFound
from typing import Optional, List, Union
import logging

logger = logging.getLogger(__name__)

class GSheetClient:
    """Google Sheets client wrapper."""
    
    def __init__(self, credentials_path: Optional[str] = None):
        """Initialize Google Sheets client."""
        # If no path provided, try to get from environment
        if credentials_path is None:
            credentials_path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
        
        if credentials_path and os.path.exists(credentials_path):
            # Use provided credentials file (local development)
            credentials = service_account.Credentials.from_service_account_file(
                credentials_path,
                scopes=['https://www.googleapis.com/auth/spreadsheets',
                       'https://www.googleapis.com/auth/drive']
            )
            self.gc = gspread.authorize(credentials)
            logger.info(f"Initialized GSheetClient with credentials from: {credentials_path}")
        else:
            # For Cloud Run/Functions: Use Application Default Credentials
            try:
                import google.auth
                from google.auth.transport.requests import AuthorizedSession
                
                credentials, project = google.auth.default(
                    scopes=['https://www.googleapis.com/auth/spreadsheets',
                           'https://www.googleapis.com/auth/drive']
                )
                self.gc = gspread.authorize(credentials)
                logger.info(f"Initialized GSheetClient with Application Default Credentials (project: {project})")
            except Exception as e:
                logger.error(f"Failed to initialize GSheetClient with ADC: {e}")
                # Last resort: try gspread's built-in service account method
                try:
                    self.gc = gspread.service_account()
                    logger.info("Initialized GSheetClient with gspread default service account")
                except Exception as e2:
                    logger.error(f"Failed to initialize GSheetClient: {e2}")
                    raise ValueError(
                        f"Could not initialize Google Sheets client. "
                        f"Ensure the service account has 'Sheets API' and 'Drive API' enabled, "
                        f"or set GOOGLE_APPLICATION_CREDENTIALS environment variable."
                    ) from e2
    
    def _normalize_headers(self, cols):
        """Normalize column headers to lowercase with single spaces."""
        return (
            pd.Index(cols)
              .str.strip()
              .str.lower()
              .str.replace(r"\s+", " ", regex=True)
        )
    
    def _get_worksheet(self, sheet_id: str, tab: Union[str, int]):
        """
        Get worksheet by name or GID.
        
        Args:
            sheet_id: Google Sheet ID
            tab: Tab name (string) or GID (integer or string of digits)
        
        Returns:
            Worksheet object
        
        Raises:
            WorksheetNotFound: If worksheet doesn't exist
        """
        sh = self.gc.open_by_key(sheet_id)
        
        # Check if tab is a GID (numeric)
        if isinstance(tab, int) or (isinstance(tab, str) and tab.isdigit()):
            gid = int(tab)
            # Get worksheet by GID
            for ws in sh.worksheets():
                if ws.id == gid:
                    logger.debug(f"Found worksheet by GID {gid}: '{ws.title}'")
                    return ws
            raise WorksheetNotFound(f"Worksheet with GID {gid} not found")
        else:
            # Get worksheet by name
            return sh.worksheet(tab)
    
    def open_df(self, 
                sheet_id: str,
                tab: Union[str, int],
                create_if_missing: bool = False,
                columns: Optional[List[str]] = None,
                rows: int = 1000,
                extra_cols: int = 5) -> pd.DataFrame:
        """
        Open a worksheet as a DataFrame.
        
        Args:
            sheet_id: Google Sheet ID
            tab: Tab name (string) or GID (integer or string of digits)
            create_if_missing: Create tab if it doesn't exist (only works with tab names)
            columns: Column headers for new sheets
            rows: Initial rows for new sheets
            extra_cols: Extra columns to add
        
        Returns:
            DataFrame with normalized headers
        """
        try:
            sh = self.gc.open_by_key(sheet_id)
        except Exception as e:
            logger.error(f"Failed to open sheet {sheet_id}: {e}")
            return pd.DataFrame()
        
        # Try to open worksheet
        try:
            ws = self._get_worksheet(sheet_id, tab)
        except WorksheetNotFound:
            if not create_if_missing:
                logger.warning(f"Worksheet '{tab}' not found in sheet {sheet_id}")
                return pd.DataFrame()
            
            # Can only create by name, not GID
            if isinstance(tab, int) or (isinstance(tab, str) and tab.isdigit()):
                logger.error(f"Cannot create worksheet by GID {tab}. Use tab name instead.")
                return pd.DataFrame()
            
            # Create the worksheet
            ncols = max(1, (len(columns) if columns else 1))
            ws = sh.add_worksheet(title=tab, rows=rows, cols=max(30, ncols + extra_cols))
            if columns:
                ws.update([list(columns)])
                return pd.DataFrame(columns=self._normalize_headers(columns))
            return pd.DataFrame()
        
        # Worksheet exists: pull records
        try:
            records = ws.get_all_records()
            logger.info(f"Retrieved {len(records)} records from worksheet '{ws.title}' (GID: {ws.id})")
        except Exception as e:
            logger.error(f"Failed to get records from worksheet '{ws.title}': {e}")
            return pd.DataFrame()
        
        if not records:
            # Try to preserve/normalize existing header row
            header = ws.row_values(1)
            logger.warning(f"No data records found in worksheet '{ws.title}' (GID: {ws.id}). Header row: {header}")
            if header:
                return pd.DataFrame(columns=self._normalize_headers(header))
            # If no header but caller passed expected columns, set them now
            if columns:
                ws.update([list(columns)])
                return pd.DataFrame(columns=self._normalize_headers(columns))
            return pd.DataFrame()
        
        # Normal path: build DF and normalize headers
        df = pd.DataFrame(records)
        df.columns = self._normalize_headers(df.columns)
        return df
    
    def write_df(self, sheet_id: str, tab: Union[str, int], df: pd.DataFrame, preserve_gid: bool = True):
        """
        Overwrite (or create) a worksheet with DataFrame content.
        
        Args:
            sheet_id: Google Sheet ID
            tab: Tab name (string) or GID (integer or string of digits)
            df: DataFrame to write
            preserve_gid: If True, update existing worksheet instead of recreating (preserves GID)
        """
        sh = self.gc.open_by_key(sheet_id)
        
        # Prepare data first
        df_out = self._to_gsheet_df(df if df is not None else pd.DataFrame())
        header = list(df_out.columns)
        rows = df_out.values.tolist() if not df_out.empty else []
        rows = self._sanitize_rows(rows)
        
        # Try to get existing worksheet
        ws = None
        tab_name = None
        
        try:
            ws = self._get_worksheet(sheet_id, tab)
            tab_name = ws.title
            logger.debug(f"Found existing worksheet: '{tab_name}' (GID: {ws.id})")
            
            if preserve_gid:
                # Update existing worksheet (preserves GID)
                # Clear existing content
                ws.clear()
                
                # Resize if needed
                required_rows = max(1000, len(df_out) + 10)
                required_cols = max(30, len(df_out.columns) + 5)
                if ws.row_count < required_rows or ws.col_count < required_cols:
                    ws.resize(rows=required_rows, cols=required_cols)
                
                # Write data
                ws.update([header] + rows)
                logger.info(f"Updated {len(df_out)} rows in existing worksheet '{tab_name}' (preserved GID)")
                return
            else:
                # Delete and recreate (changes GID)
                sh.del_worksheet(ws)
                logger.debug(f"Deleted worksheet '{tab_name}' for recreation")
                
        except WorksheetNotFound:
            # Worksheet doesn't exist - need to create it
            if isinstance(tab, int) or (isinstance(tab, str) and tab.isdigit()):
                # Can't create by GID - need a name
                logger.error(f"Cannot create worksheet by GID {tab}. Use tab name instead.")
                raise ValueError(f"Cannot create new worksheet with GID {tab}. Provide tab name.")
            tab_name = tab
            logger.debug(f"Worksheet '{tab}' not found, will create new")
        
        # Create new worksheet (only if preserve_gid=False or worksheet didn't exist)
        ws = sh.add_worksheet(
            title=tab_name,
            rows=max(1000, len(df_out) + 10),
            cols=max(30, len(df_out.columns) + 5)
        )
        
        ws.update([header] + rows)
        logger.info(f"Wrote {len(df_out)} rows to new worksheet '{tab_name}'")
    
    def _to_gsheet_df(self, df: pd.DataFrame) -> pd.DataFrame:
        """Convert DataFrame to Sheet-safe values."""
        if df is None:
            return pd.DataFrame()
        
        out = df.copy()
        
        # Replace infinities early
        out = out.replace([np.inf, -np.inf], np.nan)
        
        # Datetime dtypes -> ISO strings
        for c in out.columns:
            if pd.api.types.is_datetime64_any_dtype(out[c]):
                out[c] = pd.to_datetime(out[c], errors="coerce").apply(
                    lambda x: x.isoformat() if pd.notna(x) else ""
                )
        
        # Extension dtypes -> object
        for c in out.columns:
            if str(out[c].dtype) in ("Int64", "boolean", "Float64", "string"):
                out[c] = out[c].astype(object)
        
        # Replace pandas NA/NaT with None
        out = out.astype(object).where(pd.notna(out), None)
        
        # Per-cell sanitizer
        def _cell(v):
            if v is None:
                return None
            
            # Datetime objects
            if isinstance(v, (pd.Timestamp, np.datetime64)):
                ts = pd.to_datetime(v, errors="coerce")
                return ts.isoformat() if pd.notna(ts) else ""
            
            # Numbers
            if isinstance(v, (int, float, np.number)):
                try:
                    vv = float(v)
                    if not math.isfinite(vv):
                        return None
                    return vv if isinstance(v, (float, np.floating)) else int(v)
                except Exception:
                    return None
            
            # Collections -> JSON text
            if isinstance(v, (list, tuple, set, dict)):
                try:
                    return json.dumps(v, default=str)
                except Exception:
                    return str(v)
            
            # Any lingering pandas NA
            try:
                if pd.isna(v):
                    return None
            except Exception:
                pass
            
            return v
        
        for c in out.columns:
            out[c] = out[c].map(_cell)
        
        return out
    
    def _sanitize_rows(self, rows):
        """Final guard: ensure no NaN/±Inf/pandas-NA leaked into payload."""
        for i, row in enumerate(rows):
            for j, v in enumerate(row):
                if v is None:
                    continue
                if isinstance(v, (int, float, np.number)):
                    try:
                        vv = float(v)
                        if not math.isfinite(vv):
                            rows[i][j] = None
                    except Exception:
                        rows[i][j] = None
                else:
                    try:
                        if pd.isna(v):
                            rows[i][j] = None
                    except Exception:
                        pass
        return rows
    
    def ensure_sheet_with_headers(self, sheet_id: str, tab: Union[str, int], columns: List[str]):
        """
        Create worksheet with header row if missing.
        
        Args:
            sheet_id: Google Sheet ID
            tab: Tab name (string) or GID (integer or string of digits)
            columns: Column headers
        """
        sh = self.gc.open_by_key(sheet_id)
        
        try:
            ws = self._get_worksheet(sheet_id, tab)
        except WorksheetNotFound:
            # Can only create by name
            if isinstance(tab, int) or (isinstance(tab, str) and tab.isdigit()):
                logger.error(f"Cannot create worksheet by GID {tab}. Use tab name instead.")
                raise ValueError(f"Cannot create new worksheet with GID {tab}. Provide tab name.")
            
            ws = sh.add_worksheet(title=tab, rows=1000, cols=max(30, len(columns)+5))
            ws.update([columns])
            return
        
        # Sheet exists – if it has no headers/data, write headers
        vals = ws.get_all_values()
        if not vals:
            ws.update([columns])