"""
scrape_motion.py — Main entry point.

Fixes vs prior scrapers:
  1. Session never destroyed in retry loops (db.py)
  2. Product codes preserve full variant suffix (parse.py)
  3. Wayback stub pages detected and skipped (fetch.py)
  4. Merges all 3 prior progress files on first run
  5. Skip-by-DB: queries Supabase for existing codes (not stale local file)
  6. Tabular overview scraped into motion_tabular_overview table

Run:
    python scrape_motion.py 2>&1 | tee scrape_log_v3.txt

Fully resumable — rerun same command after any crash.
"""

import sys
import io
import os
import json

# Force UTF-8 output on Windows
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

from urllib.parse import urlparse, unquote

from config import WORKDIR, SKIP_SLUGS, SPEC_BATCH_SIZE, BATCH_SIZE, TABULAR_OVERVIEW_URL
from db import sb_get, sb_upsert, sb_insert_returning_id, sb_count
from fetch import fetch_wayback
from parse import parse_product_page, parse_tabular_overview
from categories import setup_all_categories

PROGRESS_FILE = os.path.join(WORKDIR, "motion_progress_v3.json")


# ─── Helpers ─────────────────────────────────────────────────────────────────

def path_parts(url: str) -> list[str]:
    return [p for p in urlparse(unquote(url)).path.strip("/").split("/") if p]


def load_progress() -> set:
    """Load done URLs, merging all prior progress files."""
    done: set[str] = set()

    # Merge all prior progress files (so old work is not repeated)
    for fname in [
        "motion_progress_v3.json",
        "motion_progress_v2.json",
        "motion_progress.json",
        "scrape_progress.json",
    ]:
        fpath = os.path.join(WORKDIR, fname)
        if os.path.exists(fpath) and os.path.getsize(fpath) > 5:
            try:
                with open(fpath) as f:
                    data = json.load(f)
                    if isinstance(data, list):
                        done.update(data)
                    elif isinstance(data, dict):
                        # scrape_progress.json is {url: status}
                        done.update(data.keys())
            except (json.JSONDecodeError, Exception):
                pass

    return done


def save_progress(done: set):
    with open(PROGRESS_FILE, "w") as f:
        json.dump(list(done), f)


def load_existing_codes_from_db() -> set:
    """Query Supabase for all existing product codes. Authoritative — ignores local cache."""
    codes: set[str] = set()
    offset = 0
    while True:
        rows = sb_get("variants_io", {
            "select": "product_code",
            "limit": 1000,
            "offset": offset,
        })
        if not rows:
            break
        for r in rows:
            pc = r.get("product_code")
            if pc:
                codes.add(pc)
        if len(rows) < 1000:
            break
        offset += 1000
    return codes


def classify_url(url: str, subcat_ids: dict, subsec_ids: dict) -> tuple[str | None, str | None]:
    """
    Return (subcat_id, subsec_id) for a product URL.

    Handles both URL depths:
      6-deep:  /en-en/products/motion/cat/product.html
      7-deep:  /en-en/products/motion/cat/sub/product.html
    """
    parts = path_parts(url)
    # parts: [en-en, products, motion, cat_slug, maybe_sub_slug, maybe_subsub, product.html]
    cat_slug = parts[3] if len(parts) > 3 else ""
    sub_slug = parts[4] if len(parts) > 4 and not parts[4].endswith(".html") else ""
    subsub_slug = parts[5] if len(parts) > 5 and not parts[5].endswith(".html") else ""

    subcat_id = subcat_ids.get(sub_slug) or subcat_ids.get(cat_slug)
    subsec_id = subsec_ids.get(subsub_slug) or subsec_ids.get(sub_slug)
    return subcat_id, subsec_id


# ─── Main ─────────────────────────────────────────────────────────────────────

def main():
    print("=" * 70)
    print("Beckhoff Motion Products Scraper v3")
    print("=" * 70)

    # ── Load URL → timestamp map ──────────────────────────────────────────────
    ts_file = os.path.join(WORKDIR, "url_timestamps.json")
    with open(ts_file) as f:
        url_timestamps: dict[str, str] = json.load(f)
    print(f"Loaded {len(url_timestamps)} archived URLs")

    # ── Step 1: Setup categories ──────────────────────────────────────────────
    print("\n[1/5] Setting up categories...")
    motion_cat_id, subcat_ids, subsec_ids = setup_all_categories(url_timestamps)
    if not motion_cat_id:
        print("FATAL: cannot proceed without motion category id")
        return

    # ── Step 2: Filter to product HTML pages ──────────────────────────────────
    product_urls: dict[str, str] = {}
    for url, ts in url_timestamps.items():
        if not url.endswith(".html"):
            continue
        if "/en-en/products/motion/" not in url:
            continue
        if "?" in url:
            continue
        parts = path_parts(url)
        if len(parts) < 5:
            continue
        if any(s in SKIP_SLUGS for s in parts):
            continue
        product_urls[url] = ts

    print(f"[2/5] Product pages identified: {len(product_urls)}")

    # ── Step 3: Load progress ─────────────────────────────────────────────────
    done_urls = load_progress()
    existing_codes = load_existing_codes_from_db()
    print(f"[3/5] Done URLs (all prior runs): {len(done_urls)}")
    print(f"      Existing product codes in DB: {len(existing_codes)}")

    pending = [(u, t) for u, t in sorted(product_urls.items()) if u not in done_urls]
    print(f"      Pending: {len(pending)}")

    # ── Step 4: Scrape loop ───────────────────────────────────────────────────
    print("\n[4/5] Scraping product pages...")
    total_inserted = total_specs = total_raw = total_errors = total_skipped = 0
    raw_buffer: list[dict] = []

    def flush_raw():
        nonlocal total_raw
        if raw_buffer:
            ok, err = sb_upsert("raw_scraped_json", raw_buffer, conflict_col="url")
            if ok:
                total_raw += len(raw_buffer)
            raw_buffer.clear()

    for i, (url, ts) in enumerate(pending):
        if (i + 1) % 50 == 0 or i == 0:
            print(
                f"  [{i+1}/{len(pending)}] inserted={total_inserted} "
                f"specs={total_specs} skipped={total_skipped} errors={total_errors}"
            )

        # Fetch
        soup = fetch_wayback(url, ts)
        if soup is None:
            total_errors += 1
            done_urls.add(url)
            if len(done_urls) % 50 == 0:
                save_progress(done_urls)
            continue

        # Parse
        product = parse_product_page(url, soup)
        if product is None:
            done_urls.add(url)
            continue

        code = product["product_code"]

        # Skip if product code already in DB
        if code and code in existing_codes:
            total_skipped += 1
            done_urls.add(url)
            continue

        # Determine category ids
        subcat_id, subsec_id = classify_url(url, subcat_ids, subsec_ids)

        # Insert variant and get its id
        variant_id = sb_insert_returning_id(
            "variants_io",
            {
                "sub_category_id": subcat_id,
                "sub_section_id": subsec_id,
                "product_code": code or os.path.basename(url)[:-5].upper(),
                "product_name": product["name"],
                "description": product["description"],
            },
            conflict_col="product_code",
        )

        if not variant_id:
            total_errors += 1
            done_urls.add(url)
            save_progress(done_urls)
            continue

        total_inserted += 1
        if code:
            existing_codes.add(code)

        # Insert specs in batches
        specs = product["specs"]
        if specs:
            for batch_start in range(0, len(specs), SPEC_BATCH_SIZE):
                batch = specs[batch_start : batch_start + SPEC_BATCH_SIZE]
                spec_records = [
                    {
                        "variant_id": variant_id,
                        "spec_key": s["spec_key"],
                        "spec_value": s["spec_value"],
                        "spec_unit": s["spec_unit"],
                    }
                    for s in batch
                ]
                ok, err = sb_upsert("variant_technical_data_io", spec_records)
                if ok:
                    total_specs += len(batch)
                elif err:
                    print(f"    spec insert error: {err[:100]}")

        # Buffer raw record
        raw_buffer.append({
            "url": url,
            "raw_data": {
                "product_code": code,
                "product_name": product["name"],
                "features": product["features"][:10],  # cap to avoid huge payloads
                "ordering_info": (product["ordering_info"] or "")[:500],
                "spec_count": len(specs),
                "wayback_timestamp": ts,
            },
        })
        if len(raw_buffer) >= BATCH_SIZE:
            flush_raw()

        done_urls.add(url)
        if len(done_urls) % 50 == 0:
            save_progress(done_urls)

    flush_raw()
    save_progress(done_urls)

    print(
        f"\n  Loop complete: inserted={total_inserted}, specs={total_specs}, "
        f"raw={total_raw}, skipped={total_skipped}, errors={total_errors}"
    )

    # ── Step 4b: Tabular overview ─────────────────────────────────────────────
    print("\n[4b] Scraping tabular product overview...")
    tabular_ts = url_timestamps.get(TABULAR_OVERVIEW_URL)
    if tabular_ts:
        soup = fetch_wayback(TABULAR_OVERVIEW_URL, tabular_ts)
        if soup:
            tab_products = parse_tabular_overview(soup)
            print(f"  Tabular overview: {len(tab_products)} rows found")
            for batch_start in range(0, len(tab_products), BATCH_SIZE):
                batch = tab_products[batch_start : batch_start + BATCH_SIZE]
                for p in batch:
                    p["source_url"] = TABULAR_OVERVIEW_URL
                ok, err = sb_upsert("motion_tabular_overview", batch, conflict_col="product_code")
                if not ok and err:
                    print(f"  Tabular batch error: {err[:120]}")
        else:
            print("  Could not fetch tabular overview page from Wayback Machine")
    else:
        print(f"  Tabular overview URL not found in url_timestamps.json")
        print(f"  Searched for: {TABULAR_OVERVIEW_URL}")

    # ── Step 5: Validation ────────────────────────────────────────────────────
    print("\n[5/5] Validation...")
    from validate import run_validation
    run_validation()


if __name__ == "__main__":
    main()
