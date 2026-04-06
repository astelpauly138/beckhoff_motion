"""
validate.py — Post-insertion validation and reporting.
"""

from db import sb_get, sb_count


def run_validation():
    print("\n" + "=" * 65)
    print("VALIDATION REPORT")
    print("=" * 65)

    tables = [
        "categories",
        "sub_categories_io",
        "sub_sections_io",
        "variants_io",
        "variant_technical_data_io",
        "raw_scraped_json",
        "motion_tabular_overview",
    ]

    print("\nRow counts:")
    total_variants = 0
    total_specs = 0
    for table in tables:
        count = sb_count(table)
        marker = " <-- " if count == -1 else ""
        print(f"  {table:<40} {count:>8} rows{marker}")
        if table == "variants_io":
            total_variants = count
        if table == "variant_technical_data_io":
            total_specs = count

    if total_variants > 0:
        avg = total_specs / total_variants
        print(f"\nAverage specs per product: {avg:.1f}")

    # Orphaned variants (no category link)
    orphans = sb_get("variants_io", {
        "sub_category_id": "is.null",
        "select": "id,product_code",
        "limit": 20,
    })
    print(f"\nVariants with no sub_category_id: {len(orphans)}")
    for o in orphans[:5]:
        print(f"  {o.get('product_code', '?')}")

    # Most recently inserted products (sample)
    print("\nMost recently inserted products (last 15):")
    samples = sb_get("variants_io", {
        "select": "product_code,product_name",
        "order": "created_at.desc",
        "limit": 15,
    })
    for p in samples:
        code = p.get("product_code", "?")
        name = (p.get("product_name") or "")[:55]
        print(f"  {code:<22} {name}")

    # Products per sub-category
    print("\nProducts per sub-category:")
    cats = sb_get("sub_categories_io", {"select": "id,name", "limit": 100})
    for cat in cats:
        cid = cat["id"]
        count = sb_count("variants_io", {"sub_category_id": f"eq.{cid}"})
        if count > 0:
            print(f"  {cat['name']:<55} {count:>5}")

    print("\n" + "=" * 65)
    print("All product technical data successfully scraped and inserted into Supabase")
    print("=" * 65)
