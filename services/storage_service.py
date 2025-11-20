# File: storage_service.py
from google.cloud import storage

import io
import logging
import openpyxl
import pandas as pd

logger = logging.getLogger("storage_service")
_storage_client = None


# ========================================
# GCS CLIENT
# ========================================


def get_storage_client():
    """Get or create singleton GCS client."""
    global _storage_client
    if _storage_client is None:
        _storage_client = storage.Client()
    return _storage_client


# ========================================
# BASIC GCS OPERATIONS
# ========================================


def upload_bytes(bucket_name: str, object_name: str, data: bytes, content_type: str):
    """
    Upload bytes to GCS.
    
    Args:
        bucket_name: GCS bucket name
        object_name: Object path in bucket
        data: Bytes to upload
        content_type: Content type (e.g., 'application/octet-stream')
    """
    client = get_storage_client()
    bucket = client.bucket(bucket_name)
    blob = bucket.blob(object_name)
    blob.upload_from_string(data, content_type=content_type)
    logger.info(f"Uploaded to gs://{bucket_name}/{object_name}")

# Add after the upload_bytes function
def write_to_gcs(bucket_name: str, object_name: str, data: str, content_type: str = 'text/csv') -> str:
    """
    Write string data to GCS.
    
    Args:
        bucket_name: GCS bucket name
        object_name: Object path in bucket
        data: String data to write
        content_type: Content type (defaults to 'text/csv')
        
    Returns:
        str: Full GCS path (gs://bucket/object)
    """
    try:
        # Upload string data
        upload_bytes(
            bucket_name=bucket_name,
            object_name=object_name,
            data=data.encode('utf-8'),
            content_type=content_type
        )
        
        output_path = f"gs://{bucket_name}/{object_name}"
        logger.info(f"Wrote {len(data):,} bytes to {output_path}")
        return output_path
        
    except Exception as e:
        logger.error(f"Failed to write to GCS: {e}")
        raise

def download_gcs_bytes(bucket_name: str, object_name: str) -> bytes:
    """
    Download a GCS object as raw bytes.
    
    Args:
        bucket_name: GCS bucket name
        object_name: Object path in bucket
        
    Returns:
        bytes: Object content
        
    Raises:
        FileNotFoundError: If object not found
    """
    client = storage.Client()
    bucket = client.bucket(bucket_name)
    blob = bucket.blob(object_name)
    if not blob.exists():
        raise FileNotFoundError(f"GCS object not found: gs://{bucket_name}/{object_name}")
    return blob.download_as_bytes()

def write_df_to_gcs(
    df: pd.DataFrame,
    bucket_name: str,
    object_name: str,
    format: str = 'parquet',
    engine: str = 'pyarrow',
    index: bool = False
) -> str:
    """
    Write DataFrame to GCS in specified format.
    
    Flexible function that supports multiple output formats.
    Currently supports parquet, with CSV coming soon.
    
    Args:
        df: DataFrame to write
        bucket_name: GCS bucket name
        object_name: Object path in bucket (e.g., 'transformed/data.parquet')
        format: Output format ('parquet', 'csv' - future)
        engine: Parquet engine ('pyarrow' or 'fastparquet')
        index: Whether to include DataFrame index
        
    Returns:
        str: Full GCS path (gs://bucket/object)
        
    Example:
        >>> write_df_to_gcs(
        ...     df=enriched_df,
        ...     bucket_name=config.BUCKET,
        ...     object_name="transformed/t1_output.parquet"
        ... )
        'gs://dev-12-dataship-csr/transformed/t1_output.parquet'
    """
    if format.lower() == 'parquet':
        return write_parquet_to_gcs(
            df=df,
            bucket_name=bucket_name,
            object_name=object_name,
            engine=engine,
            index=index
        )
    else:
        raise ValueError(f"Unsupported format: {format}. Use 'parquet'")


def write_excel_to_gcs(
    dataframes: dict,
    bucket_name: str,
    object_name: str
) -> str:
    """
    Write multiple DataFrames to GCS as Excel file with multiple sheets.
    
    Args:
        dataframes: Dict mapping sheet names to DataFrames
        bucket_name: GCS bucket name
        object_name: Object path in bucket (should end with .xlsx)
        
    Returns:
        str: Full GCS path (gs://bucket/object)
        
    Example:
        >>> write_excel_to_gcs(
        ...     dataframes={
        ...         'events': events_df,
        ...         'snapshot': snapshot_df
        ...     },
        ...     bucket_name='my-bucket',
        ...     object_name='output.xlsx'
        ... )
    """
    try:
        # Create Excel file in memory
        excel_buffer = io.BytesIO()
        
        with pd.ExcelWriter(excel_buffer, engine='openpyxl') as writer:
            for sheet_name, df in dataframes.items():
                df.to_excel(writer, sheet_name=sheet_name, index=False)
        
        excel_bytes = excel_buffer.getvalue()
        
        # Upload to GCS
        upload_bytes(
            bucket_name=bucket_name,
            object_name=object_name,
            data=excel_bytes,
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        
        output_path = f"gs://{bucket_name}/{object_name}"
        logger.info(f"Wrote Excel file with {len(dataframes)} sheets to {output_path}")
        return output_path
        
    except Exception as e:
        logger.error(f"Failed to write Excel to GCS: {e}")
        raise
# ========================================
# PARQUET OPERATIONS
# ========================================


def write_parquet_to_gcs(
    df: pd.DataFrame,
    bucket_name: str,
    object_name: str,
    engine: str = 'pyarrow',
    index: bool = False
) -> str:
    """
    Write DataFrame to GCS as parquet file.
    
    Args:
        df: DataFrame to write
        bucket_name: GCS bucket name
        object_name: Object path in bucket (e.g., 'transformed/data.parquet')
        engine: Parquet engine ('pyarrow' or 'fastparquet')
        index: Whether to include DataFrame index
        
    Returns:
        str: Full GCS path (gs://bucket/object)
    """
    try:
        # Convert to parquet bytes
        parquet_buffer = io.BytesIO()
        df.to_parquet(parquet_buffer, engine=engine, index=index)
        parquet_bytes = parquet_buffer.getvalue()
        
        # Upload to GCS
        upload_bytes(
            bucket_name=bucket_name,
            object_name=object_name,
            data=parquet_bytes,
            content_type='application/octet-stream'
        )
        
        output_path = f"gs://{bucket_name}/{object_name}"
        logger.info(f"Wrote {len(parquet_bytes):,} bytes to {output_path}")
        return output_path
        
    except Exception as e:
        logger.error(f"Failed to write parquet to GCS: {e}")
        raise


def read_parquet_from_gcs(bucket_name: str, object_name: str) -> pd.DataFrame:
    """
    Read parquet file from GCS into DataFrame.
    
    Args:
        bucket_name: GCS bucket name
        object_name: Object path in bucket
        
    Returns:
        DataFrame: Loaded data
    """
    try:
        parquet_bytes = download_gcs_bytes(bucket_name, object_name)
        df = pd.read_parquet(io.BytesIO(parquet_bytes))
        logger.info(f"Read {len(df)} rows from gs://{bucket_name}/{object_name}")
        return df
    except Exception as e:
        logger.error(f"Failed to read parquet from GCS: {e}")
        raise

# ========================================
# EXCEL OPERATIONS
# ========================================


def download_excel_from_gcs(bucket: str, object_path: str) -> bytes:
    """
    Download Excel file from GCS.
    
    Args:
        bucket: GCS bucket name
        object_path: Object path in bucket
        
    Returns:
        bytes: Excel file content
        
    Raises:
        FileNotFoundError: If file not found
    """
    try:
        excel_bytes = download_gcs_bytes(bucket, object_path)
        logger.info(f"Downloaded {len(excel_bytes):,} bytes from gs://{bucket}/{object_path}")
        return excel_bytes
    except FileNotFoundError:
        logger.error(f"Excel file not found: gs://{bucket}/{object_path}")
        raise
    except Exception as e:
        logger.error(f"Failed to download Excel file: {e}")
        raise


def read_excel_tab(
    excel_bytes: bytes, 
    tab_name: str,
    raise_if_missing: bool = True
) -> pd.DataFrame:
    """
    Read specific tab from Excel bytes using openpyxl.
    
    Args:
        excel_bytes: Excel file as bytes
        tab_name: Name of sheet to read
        raise_if_missing: Whether to raise error if tab not found
        
    Returns:
        DataFrame with data from the specified tab
        
    Raises:
        ValueError: If tab not found and raise_if_missing=True
    """
    try:
        # Load workbook (read_only for better performance)
        workbook = openpyxl.load_workbook(
            io.BytesIO(excel_bytes), 
            data_only=True,
            read_only=True
        )
        
        # Check if tab exists
        if tab_name not in workbook.sheetnames:
            available = ", ".join(workbook.sheetnames)
            error_msg = (
                f"Tab '{tab_name}' not found in workbook. "
                f"Available tabs: {available}"
            )
            if raise_if_missing:
                raise ValueError(error_msg)
            else:
                logger.warning(error_msg)
                return pd.DataFrame()
        
        # Get worksheet
        worksheet = workbook[tab_name]
        
        # Extract all data
        data = []
        for row in worksheet.iter_rows(values_only=True):
            data.append(row)
        
        if not data:
            logger.warning(f"Tab '{tab_name}' is empty")
            return pd.DataFrame()
        
        # First row is header, rest is data
        df = pd.DataFrame(data[1:], columns=data[0])
        
        logger.info(f"Read {len(df)} rows, {len(df.columns)} columns from tab '{tab_name}'")
        return df
        
    except ValueError:
        raise
    except Exception as e:
        logger.error(f"Failed to read Excel tab '{tab_name}': {e}")
        raise


def read_excel_from_gcs(
    bucket: str, 
    object_path: str, 
    tab_name: str,
    raise_if_missing: bool = True
) -> pd.DataFrame:
    """
    Download Excel from GCS and read specific tab in one call.
    
    Convenience function that combines download_excel_from_gcs and read_excel_tab.
    
    Args:
        bucket: GCS bucket name
        object_path: Object path in bucket
        tab_name: Name of sheet to read
        raise_if_missing: Whether to raise error if tab not found
        
    Returns:
        DataFrame with data from the specified tab
        
    Example:
        >>> df = read_excel_from_gcs(
        ...     bucket="dev-bucket",
        ...     object_path="raw/data.xlsx",
        ...     tab_name="Sheet1"
        ... )
    """
    excel_bytes = download_excel_from_gcs(bucket, object_path)
    return read_excel_tab(excel_bytes, tab_name, raise_if_missing)


def list_excel_tabs(excel_bytes: bytes) -> list[str]:
    """
    List all tab names in an Excel file.
    
    Args:
        excel_bytes: Excel file as bytes
        
    Returns:
        List of sheet names
    """
    try:
        workbook = openpyxl.load_workbook(
            io.BytesIO(excel_bytes),
            read_only=True
        )
        return workbook.sheetnames
    except Exception as e:
        logger.error(f"Failed to list Excel tabs: {e}")
        raise


def list_excel_tabs_from_gcs(bucket: str, object_path: str) -> list[str]:
    """
    Download Excel from GCS and list all tab names.
    
    Args:
        bucket: GCS bucket name
        object_path: Object path in bucket
        
    Returns:
        List of sheet names
        
    Example:
        >>> tabs = list_excel_tabs_from_gcs("dev-bucket", "raw/data.xlsx")
        >>> print(tabs)
        ['Sheet1', 'Sheet2', 'Data']
    """
    excel_bytes = download_excel_from_gcs(bucket, object_path)
    return list_excel_tabs(excel_bytes)