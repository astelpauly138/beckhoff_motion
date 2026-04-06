"""
fetch.py — Wayback Machine fetcher with retry and backoff.

Improvements vs motion_scraper.py:
- Detects Wayback "not archived" stub pages
- Handles HTTP 429 with 60s pause
- Exponential backoff capped at 30s
"""

import time
import random
import requests
from bs4 import BeautifulSoup
from config import WAYBACK_BASE, HTTP_HEADERS, WAYBACK_DELAY_MIN, WAYBACK_DELAY_MAX, SCRAPE_TIMEOUT, MAX_RETRIES

_session = requests.Session()
_session.headers.update(HTTP_HEADERS)


def _remount():
    _session.mount("https://", requests.adapters.HTTPAdapter(max_retries=2))


def fetch_wayback(url: str, timestamp: str) -> BeautifulSoup | None:
    """
    Fetch a URL from the Wayback Machine at a given timestamp.
    Returns parsed BeautifulSoup or None on failure.
    """
    wb_url = f"{WAYBACK_BASE}/{timestamp}/{url}"

    for attempt in range(MAX_RETRIES):
        delay = WAYBACK_DELAY_MIN + random.random() * (WAYBACK_DELAY_MAX - WAYBACK_DELAY_MIN)
        if attempt > 0:
            delay = min(delay * (2 ** attempt), 30.0)
        time.sleep(delay)

        try:
            r = _session.get(wb_url, timeout=SCRAPE_TIMEOUT)

            if r.status_code == 200:
                # Detect Wayback "not archived" stub page
                snippet = r.text[:1000]
                if (
                    "The Wayback Machine has not archived that URL" in snippet
                    or "Page cannot be crawled or displayed" in snippet
                    or "Got an HTTP" in snippet and "response" in snippet
                ):
                    return None
                return BeautifulSoup(r.text, "html.parser")

            if r.status_code == 404:
                return None

            if r.status_code == 429:
                print(f"    [rate-limited] Wayback 429 — waiting 60s...")
                time.sleep(60)
                continue

            if r.status_code in (500, 502, 503):
                time.sleep(5 * (attempt + 1))
                continue

        except requests.exceptions.Timeout:
            time.sleep(5 + attempt * 5)
        except requests.exceptions.ConnectionError:
            _remount()
            time.sleep(5 + attempt * 5)
        except Exception:
            time.sleep(5)

    return None
