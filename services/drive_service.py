# File: drive_service.py
import io
import logging
import google.auth
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload

from google.auth import default as google_auth_default
from google.auth.transport.requests import AuthorizedSession

from config import DEFAULT_MIME

logger = logging.getLogger("drive_service")
_drive_service = None

def get_drive_service():
    global _drive_service
    if _drive_service is None:
        creds, _ = google.auth.default(scopes=[
            'https://www.googleapis.com/auth/drive.readonly'
        ])
        _drive_service = build('drive', 'v3', credentials=creds, cache_discovery=False)
    return _drive_service

def _get_creds():
    creds, _ = google_auth_default(scopes=[
        "https://www.googleapis.com/auth/drive.readonly"
    ])
    return creds

def download_file(file_id: str, mime: str, sheet_gid: int | None = None) -> bytes:
    """
    Export a Drive file. If mime is CSV and sheet_gid is provided, export that tab only.
    Otherwise fall back to Drive files.export.
    """
    mime = (mime or "").lower()
    creds = _get_creds()

    #  Case 1: CSV + gid → download that tab only
    if mime == "text/csv" and sheet_gid is not None:
        session = AuthorizedSession(creds)
        url = f"https://docs.google.com/spreadsheets/d/{file_id}/export?format=csv&gid={sheet_gid}"
        resp = session.get(url)
        resp.raise_for_status()
        return resp.content

    #  Case 2: fallback — export whole file
    service = build("drive", "v3", credentials=creds)
    data = service.files().export(fileId=file_id, mimeType=mime).execute()
    return data
