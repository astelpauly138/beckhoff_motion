"""
parse.py — BeautifulSoup parsing for product pages and tabular overview.

Key fix vs motion_scraper.py:
- extract_product_code uses filename FIRST (preserves -WBYZ, -0000 suffixes)
- Spec deduplication within a page via seen_keys set
"""

import re
import os
from urllib.parse import urlparse, unquote
from bs4 import BeautifulSoup

# Unicode/encoding normalization pairs
_UNICODE_FIXES = [
    ("\xa0", " "), ("\u00a0", " "), ("\u2026", "..."), ("\u2013", "-"),
    ("\u2014", "--"), ("\u2019", "'"), ("\u00b0", " deg"), ("\u00b5", "u"),
    ("\u03a9", "Ohm"), ("\u00c2", ""), ("â¦", "..."), ("Â ", " "),
    ("Â°", " deg"), ("â", "-"),
]


def clean(text: str) -> str:
    if not text:
        return ""
    for old, new in _UNICODE_FIXES:
        text = text.replace(old, new)
    return " ".join(text.split()).strip()


def trunc(text: str, n: int) -> str:
    return text[:n] if text else ""


def extract_product_code(url: str, name: str) -> str:
    """
    Extract product code, preserving full variant suffixes like -WBYZ, -0000-ABCC.

    Strategy: use URL filename first (most accurate), fall back to name regex.
    This is the OPPOSITE of the old scraper which tried name first and stripped suffixes.
    """
    path = urlparse(unquote(url)).path
    filename = os.path.basename(path)
    if filename.endswith(".html") and filename not in ("index.html", ""):
        code = filename[:-5].upper()
        if re.match(r"^[A-Z]{2,5}[0-9]", code):
            return trunc(code, 100)

    # Fallback: extract from name — but only the leading code portion
    m = re.match(r"^([A-Z]{2,5}[0-9][0-9A-Z\-\.]{1,30})(?:\s|$)", name.upper())
    if m:
        return trunc(m.group(1).rstrip("-."), 100)

    return ""


def parse_product_page(url: str, soup: BeautifulSoup) -> dict | None:
    """
    Parse a Beckhoff product page.
    Returns structured dict or None if no usable product data found.
    """
    if soup is None:
        return None

    # --- Name (prefer H1, fall back to <title>) ---
    h1 = soup.find("h1")
    name = clean(h1.get_text()) if h1 else ""
    if not name:
        title_tag = soup.title
        if title_tag:
            name = clean(title_tag.string or "")
            name = re.sub(r"\s*\|\s*Beckhoff.*$", "", name, flags=re.IGNORECASE)
    if not name or len(name) < 3:
        return None

    # --- Product code ---
    product_code = extract_product_code(url, name)

    # --- Description and features ---
    desc_div = soup.find("div", class_="product-description")
    description = ""
    features = []
    if desc_div:
        for li in desc_div.find_all("li"):
            t = clean(li.get_text())
            if t and len(t) > 5:
                features.append(t)
        paras = [clean(p.get_text()) for p in desc_div.find_all("p") if len(clean(p.get_text())) > 10]
        description = trunc(" ".join(paras) or clean(desc_div.get_text()), 5000)

    # --- Product status (New product, Available, etc.) ---
    status_box = soup.find("div", class_="product-info-box")
    product_status = trunc(clean(status_box.get_text()), 200) if status_box else ""
    if product_status and description:
        description = f"[{product_status}] {description}"
    elif product_status:
        description = f"[{product_status}]"

    # --- Technical specs ---
    specs = _parse_tech_specs(soup)

    # --- Ordering info ---
    order_tab = soup.find("div", id="tab_productdetails_1")
    ordering_info = trunc(clean(order_tab.get_text()), 2000) if order_tab else ""

    return {
        "product_code": product_code,
        "name": trunc(name, 500),
        "description": trunc(description, 5000),
        "features": features,
        "specs": specs,
        "ordering_info": ordering_info,
        "source_url": url,
    }


def _parse_tech_specs(soup: BeautifulSoup) -> list[dict]:
    """
    Parse technical spec tables.
    Returns list of {spec_key, spec_value, spec_unit}.

    Prefers the dedicated tech data tab (div#tab_productdetails_0),
    falls back to any table on the page.
    Deduplicates by spec_key within a page.
    """
    specs = []
    seen_keys = set()

    container = soup.find("div", id="tab_productdetails_0") or soup
    tables = container.find_all("table")

    for table in tables:
        for row in table.find_all("tr"):
            cells = row.find_all(["th", "td"])
            if len(cells) < 2:
                continue
            key = trunc(clean(cells[0].get_text()), 200)
            value = trunc(clean(cells[1].get_text()), 500)
            unit = trunc(clean(cells[2].get_text()), 50) if len(cells) > 2 else ""

            if not key or not value or key == value:
                continue
            if key in seen_keys:
                continue
            seen_keys.add(key)

            specs.append({"spec_key": key, "spec_value": value, "spec_unit": unit})

    return specs


def parse_tabular_overview(soup: BeautifulSoup) -> list[dict]:
    """
    Parse the Beckhoff motion tabular product overview page.

    Finds the largest table, treats the first row as headers,
    and builds one dict per subsequent row. All columns beyond
    the first two are stored in a 'specs' JSONB field.

    Returns list of dicts with keys: product_code, product_name, specs.
    """
    if soup is None:
        return []

    tables = soup.find_all("table")
    if not tables:
        return []

    # Use the largest table (most rows)
    main_table = max(tables, key=lambda t: len(t.find_all("tr")))
    rows = main_table.find_all("tr")
    if len(rows) < 2:
        return []

    # Extract column headers from first row
    header_row = rows[0]
    headers = [trunc(clean(th.get_text()), 100) for th in header_row.find_all(["th", "td"])]
    if not headers:
        return []

    products = []
    for row in rows[1:]:
        cells = row.find_all(["th", "td"])
        if not cells:
            continue

        values = [trunc(clean(c.get_text()), 500) for c in cells]
        # Pad to match header count
        while len(values) < len(headers):
            values.append("")

        product_code = values[0] if values else ""
        product_name = values[1] if len(values) > 1 else product_code

        if not product_code or len(product_code) < 2:
            continue

        # All remaining columns go into specs JSONB
        row_dict = dict(zip(headers, values))
        specs = {k: v for k, v in row_dict.items() if k and v and k not in headers[:2]}

        products.append({
            "product_code": product_code,
            "product_name": product_name,
            "specs": specs,
        })

    return products
