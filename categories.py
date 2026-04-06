"""
categories.py — Idempotent category/subcategory setup in Supabase.

Discovers all category and sub-section slugs from the URL list
and creates records as needed (get-or-insert pattern).
"""

from urllib.parse import urlparse, unquote
from db import sb_insert_returning_id
from config import CATEGORY_NAMES, SKIP_SLUGS

MOTION_CAT_URL = "https://www.beckhoff.com/en-en/products/motion/"


def slug_to_name(slug: str) -> str:
    return slug.replace("-", " ").replace("_", " ").title()


def path_parts(url: str) -> list[str]:
    return [p for p in urlparse(unquote(url)).path.strip("/").split("/") if p]


def setup_all_categories(url_timestamps: dict) -> tuple[str | None, dict, dict]:
    """
    Idempotent: creates or retrieves all category, sub-category, and sub-section records.

    Returns:
        (motion_cat_id, subcat_ids {slug: uuid}, subsec_ids {slug: uuid})
    """
    # 1. Top-level motion category
    motion_cat_id = sb_insert_returning_id(
        "categories",
        {
            "name": "Drive Technology / Motion",
            "url": MOTION_CAT_URL,
            "description": (
                "Beckhoff Drive Technology — servo drives, motors, drive systems, "
                "XTS transport systems, XPlanar, ATRO, and motion accessories."
            ),
        },
        conflict_col="url",
    )
    if not motion_cat_id:
        print("  ERROR: could not create/find motion category")
        return None, {}, {}

    print(f"  Motion category id: {motion_cat_id}")

    # 2. Collect unique subcategory slugs and sub-section slug→parent mappings
    subcat_slugs: set[str] = set()
    subsec_pairs: dict[str, str] = {}  # sub_slug -> parent_cat_slug

    for url in url_timestamps:
        parts = path_parts(url)
        # Expected: [en-en, products, motion, cat_slug, ...]
        if len(parts) < 4:
            continue
        cat_slug = parts[3]
        if cat_slug in SKIP_SLUGS:
            continue
        subcat_slugs.add(cat_slug)

        if len(parts) >= 5:
            sub = parts[4]
            if not sub.endswith(".html") and sub not in SKIP_SLUGS:
                subsec_pairs[sub] = cat_slug

    # 3. Create sub-categories
    subcat_ids: dict[str, str] = {}
    for slug in sorted(subcat_slugs):
        name = CATEGORY_NAMES.get(slug, slug_to_name(slug))
        cat_url = f"https://www.beckhoff.com/en-en/products/motion/{slug}/"
        cid = sb_insert_returning_id(
            "sub_categories_io",
            {"category_id": motion_cat_id, "name": name, "url": cat_url},
            conflict_col="url",
        )
        if cid:
            subcat_ids[slug] = cid

    print(f"  Sub-categories: {len(subcat_ids)}")

    # 4. Create sub-sections
    subsec_ids: dict[str, str] = {}
    for sub_slug, parent_slug in sorted(subsec_pairs.items()):
        parent_id = subcat_ids.get(parent_slug)
        if not parent_id:
            continue
        sub_url = f"https://www.beckhoff.com/en-en/products/motion/{parent_slug}/{sub_slug}/"
        sid = sb_insert_returning_id(
            "sub_sections_io",
            {"sub_category_id": parent_id, "name": slug_to_name(sub_slug), "url": sub_url},
            conflict_col="url",
        )
        if sid:
            subsec_ids[sub_slug] = sid

    print(f"  Sub-sections: {len(subsec_ids)}")
    return motion_cat_id, subcat_ids, subsec_ids
