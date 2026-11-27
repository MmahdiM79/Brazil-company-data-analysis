import argparse
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile

from fetch_enrichment import ENRICHMENT_DIR, REFERENCE_YEARS
from load_enrichment import holiday_records, indicator_records, load_enrichment
from load_olist import SOURCES, OlistLoader, cents, csv_rows

DATABASE_DIR = Path(__file__).resolve().parent
SOURCE_DIR = DATABASE_DIR.parent / "project_description" / "data"
DATABASE_PATH = DATABASE_DIR / "olist.sqlite"

SOURCE_COUNTS = {
    "customers": "SELECT count(*) FROM dim_customer",
    "sellers": "SELECT count(*) FROM dim_seller WHERE is_marketplace_seller = 1",
    "products": "SELECT count(*) FROM dim_product",
    "category_translation": "SELECT count(*) FROM product_category_translation",
    "orders": "SELECT count(*) FROM fact_order",
    "order_items": "SELECT count(*) FROM fact_order_item",
    "order_payments": "SELECT count(*) FROM fact_payment",
    "order_reviews": "SELECT count(*) FROM fact_review",
    "marketing_qualified_leads": "SELECT count(*) FROM fact_seller_lead",
    "closed_deals": "SELECT count(*) FROM fact_seller_lead WHERE won_at IS NOT NULL",
    "geolocation": (
        "SELECT (SELECT count(*) FROM fact_geolocation_observation) "
        "+ coalesce(sum(record_count), 0) FROM load_audit WHERE source_name = 'geolocation' "
        "AND check_name IN ('duplicate_observations', 'excluded_coordinates')"
    ),
}


def require(actual, expected, test):
    if actual != expected:
        raise ValueError(f"{test}: expected {expected!r}, received {actual!r}")


def verify_database(db, source_dir, enrichment_dir):
    require(
        db.execute("PRAGMA integrity_check").fetchall(), [("ok",)], "SQLite integrity"
    )
    require(db.execute("PRAGMA foreign_key_check").fetchmany(5), [], "Foreign keys")
    for source, query in SOURCE_COUNTS.items():
        count = sum(1 for _ in csv_rows(source_dir, source))
        require(
            db.execute(query).fetchone()[0], count, f"{SOURCES[source]} reconciled rows"
        )

    price, freight = 0, 0
    for row in csv_rows(source_dir, "order_items"):
        price += cents(row["price"])
        freight += cents(row["freight_value"])
    paid = sum(
        cents(row["payment_value"]) for row in csv_rows(source_dir, "order_payments")
    )
    require(
        db.execute(
            "SELECT sum(item_price_cents), sum(freight_cents), sum(payment_amount_cents) "
            "FROM order_summary"
        ).fetchone(),
        (price, freight, paid),
        "Order summary amount totals in cents",
    )
    require(
        db.execute("SELECT count(*) FROM order_summary").fetchone(),
        db.execute("SELECT count(*) FROM fact_order").fetchone(),
        "Order summary grain",
    )

    expected_indicators = sorted(
        (code, year, name, state, gdp, population)
        for code, name, state, year, gdp, population in indicator_records(
            enrichment_dir
        )
    )
    actual_indicators = db.execute(
        "SELECT municipality_code, reference_year, municipality_name, state_code, "
        "gdp_thousand_brl, population FROM fact_municipality_year JOIN dim_municipality "
        "USING (municipality_code) ORDER BY municipality_code, reference_year"
    ).fetchall()
    require(len(actual_indicators), len(expected_indicators), "IBGE source row count")
    for actual, expected in zip(actual_indicators, expected_indicators):
        require(actual, expected, "IBGE municipality-year")
    years = db.execute(
        "SELECT reference_year, count(*) FROM fact_municipality_year GROUP BY reference_year"
    ).fetchall()
    require(
        {year for year, count in years if count >= 5500},
        REFERENCE_YEARS,
        "IBGE year coverage",
    )

    holidays = db.execute(
        "SELECT calendar_date, national_holiday_name FROM dim_date "
        "WHERE is_national_holiday = 1 ORDER BY calendar_date"
    ).fetchall()
    require(
        holidays,
        sorted(holiday_records(enrichment_dir)),
        "National holiday dates and names",
    )
    require(len(holidays), 27, "National holiday coverage")
    require(
        db.execute(
            "SELECT count(*) FROM dim_date WHERE "
            "(is_national_holiday IS NOT NULL) <> (calendar_year BETWEEN 2016 AND 2018)"
        ).fetchone()[0],
        0,
        "Holiday calendar boundary",
    )


def build_database(source_dir, output_path, enrichment_dir):
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        prefix=".olist-", suffix=".sqlite", dir=output_path.parent, delete=False
    ) as temporary:
        temporary_path = Path(temporary.name)
    try:
        with closing(sqlite3.connect(temporary_path)) as db:
            db.execute("PRAGMA foreign_keys = ON")
            db.executescript((DATABASE_DIR / "schema.sql").read_text(encoding="utf-8"))
            db.executescript(
                (DATABASE_DIR / "enrichment_schema.sql").read_text(encoding="utf-8")
            )
            with db:
                db.execute("BEGIN")
                OlistLoader(db, source_dir).load()
                load_enrichment(db, enrichment_dir)
            verify_database(db, source_dir, enrichment_dir)
        os.replace(temporary_path, output_path)
    finally:
        temporary_path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(
        description="Build or validate the local Olist warehouse"
    )
    parser.add_argument("action", choices=("build", "check"))
    parser.add_argument("--source-dir", type=Path, default=SOURCE_DIR)
    parser.add_argument("--output", type=Path, default=DATABASE_PATH)
    parser.add_argument("--enrichment-dir", type=Path, default=ENRICHMENT_DIR)
    args = parser.parse_args()
    if args.action == "build":
        build_database(args.source_dir, args.output, args.enrichment_dir)
        print(f"Built and verified {args.output}")
    else:
        with closing(
            sqlite3.connect(args.output.resolve().as_uri() + "?mode=ro", uri=True)
        ) as db:
            verify_database(db, args.source_dir, args.enrichment_dir)
        print(f"Verified {args.output}")


if __name__ == "__main__":
    main()
