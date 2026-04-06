"""
db.py — Supabase REST client.

Key fix vs motion_scraper.py: the session is NEVER closed or recreated.
On ConnectionError, only the transport adapter is remounted.
"""

import time
import requests
from config import SUPABASE_URL, SUPABASE_KEY, SUPABASE_TIMEOUT, MAX_RETRIES

_HEADERS = {
    "apikey": SUPABASE_KEY,
    "Authorization": f"Bearer {SUPABASE_KEY}",
    "Content-Type": "application/json",
}

# Module-level session — never close this
_session = requests.Session()
_session.headers.update(_HEADERS)


def _remount():
    """Remount the HTTPS adapter after a connection error (does not close the session)."""
    _session.mount("https://", requests.adapters.HTTPAdapter(max_retries=2))


def sb_get(table: str, params: dict = None) -> list:
    """GET rows from a table. Returns list (empty on failure)."""
    for attempt in range(MAX_RETRIES):
        try:
            r = _session.get(
                f"{SUPABASE_URL}/rest/v1/{table}",
                params=params or {},
                timeout=SUPABASE_TIMEOUT,
            )
            if r.status_code in (200, 206):
                return r.json()
            if r.status_code < 500:
                return []
            time.sleep(2 ** attempt)
        except requests.exceptions.ConnectionError:
            _remount()
            time.sleep(3 + attempt * 2)
        except Exception:
            time.sleep(3 + attempt * 2)
    return []


def sb_count(table: str, filter_params: dict = None) -> int:
    """Return exact row count using Prefer: count=exact header."""
    params = dict(filter_params or {})
    params["select"] = "id"
    params["limit"] = 1
    try:
        r = _session.get(
            f"{SUPABASE_URL}/rest/v1/{table}",
            headers={"Prefer": "count=exact"},
            params=params,
            timeout=SUPABASE_TIMEOUT,
        )
        cr = r.headers.get("content-range", "0/0")
        return int(cr.split("/")[-1])
    except (ValueError, IndexError, Exception):
        return -1


def sb_upsert(table: str, data, conflict_col: str = None) -> tuple[bool, str]:
    """
    UPSERT via POST with Prefer: resolution=merge-duplicates.
    data can be a dict or list of dicts.
    Returns (success, error_message).
    """
    payload = data if isinstance(data, list) else [data]
    headers = {"Prefer": "resolution=merge-duplicates,return=minimal"}

    for attempt in range(MAX_RETRIES):
        try:
            r = _session.post(
                f"{SUPABASE_URL}/rest/v1/{table}",
                headers=headers,
                json=payload,
                timeout=SUPABASE_TIMEOUT,
            )
            if r.status_code in (200, 201, 204):
                return True, ""
            if r.status_code < 500:
                return False, f"HTTP {r.status_code}: {r.text[:300]}"
            time.sleep(2 ** attempt)
        except requests.exceptions.ConnectionError:
            _remount()
            time.sleep(4 + attempt * 3)
        except Exception as e:
            time.sleep(3 + attempt * 2)
    return False, "Max retries exceeded"


def sb_insert_returning_id(table: str, data: dict, conflict_col: str) -> str | None:
    """
    Insert a single record (upsert) and return its UUID id.

    Uses return=representation to get the row back.
    If the response is HTTP 204 (no body — already existed, no change),
    falls back to a GET to retrieve the id.
    """
    headers = {"Prefer": "resolution=merge-duplicates,return=representation"}

    for attempt in range(MAX_RETRIES):
        try:
            r = _session.post(
                f"{SUPABASE_URL}/rest/v1/{table}",
                headers=headers,
                json=data,
                timeout=SUPABASE_TIMEOUT,
            )
            if r.status_code in (200, 201):
                result = r.json()
                rows = result if isinstance(result, list) else [result]
                if rows:
                    return rows[0].get("id")
            if r.status_code == 204:
                # Upsert matched existing row but returned no body — fall through to GET
                break
            if r.status_code < 500:
                print(f"  sb_insert_returning_id error on {table}: HTTP {r.status_code} {r.text[:200]}")
                break
            time.sleep(2 ** attempt)
        except requests.exceptions.ConnectionError:
            _remount()
            time.sleep(4 + attempt * 3)
        except Exception as e:
            time.sleep(3 + attempt * 2)

    # Fallback: GET by conflict column value
    col_val = data.get(conflict_col, "")
    if col_val:
        rows = sb_get(table, {conflict_col: f"eq.{col_val}", "select": "id"})
        if rows:
            return rows[0].get("id")
    return None
