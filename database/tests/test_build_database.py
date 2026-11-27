import sqlite3
import subprocess
import sys
import unittest
from contextlib import closing
from pathlib import Path
from shutil import copy2, copytree
from tempfile import TemporaryDirectory

from database.fetch_enrichment import ENRICHMENT_DIR

DATABASE_SCRIPT = Path(__file__).resolve().parents[1] / "build_database.py"
CATEGORY_FILE = "product_category_name_translation.csv"
SOURCE_FILES = {
    "olist_customers_dataset.csv": (
        "customer_id,customer_unique_id,customer_zip_code_prefix,customer_city,customer_state\n"
        "c1,returning,1001,sao paulo,SP\n"
        "c2,returning,1001,São Paulo,SP\n"
    ),
    "olist_sellers_dataset.csv": (
        "seller_id,seller_zip_code_prefix,seller_city,seller_state\n"
        "seller,20000,rio de janeiro,RJ\n"
    ),
    "olist_geolocation_dataset.csv": (
        "geolocation_zip_code_prefix,geolocation_lat,geolocation_lng,geolocation_city,geolocation_state\n"
        "1001,-23.5505,-46.6333,sao paulo,SP\n"
        "1001,-23.5505,-46.6333,sao paulo,SP\n"
        "1001,-22.9068,-43.1729,rio de janeiro,SP\n"
        "20000,-22.9068,-43.1729,rio de janeiro,RJ\n"
    ),
    CATEGORY_FILE: (
        "product_category_name,product_category_name_english\nlivros,books\n"
    ),
    "olist_products_dataset.csv": (
        "product_id,product_category_name,product_name_lenght,product_description_lenght,"
        "product_photos_qty,product_weight_g,product_length_cm,product_height_cm,product_width_cm\n"
        "p1,livros,10,20,1,100,20,2,10\n"
        "p2,sem_traducao,20,30,2,200,30,3,20\n"
    ),
    "olist_orders_dataset.csv": (
        "order_id,customer_id,order_status,order_purchase_timestamp,order_approved_at,"
        "order_delivered_carrier_date,order_delivered_customer_date,order_estimated_delivery_date\n"
        "o1,c1,delivered,2018-03-01 10:00:00,2018-03-01 10:10:00,"
        "2018-03-01 11:00:00,2018-03-03 14:00:00,2018-03-03 00:00:00\n"
        "o2,c2,canceled,2018-03-01 10:00:00,,"
        "2018-03-01 09:00:00,2018-03-01 08:00:00,2018-03-01 00:00:00\n"
    ),
    "olist_order_items_dataset.csv": (
        "order_id,order_item_id,product_id,seller_id,shipping_limit_date,price,freight_value\n"
        "o1,1,p1,seller,2018-03-02 12:00:00,10.10,1.05\n"
        "o1,2,p2,seller,2019-01-01 12:00:00,20.20,2.15\n"
    ),
    "olist_order_payments_dataset.csv": (
        "order_id,payment_sequential,payment_type,payment_installments,payment_value\n"
        "o1,1,credit_card,1,27.50\n"
        "o1,2,voucher,1,5.00\n"
    ),
    "olist_order_reviews_dataset.csv": (
        "review_id,order_id,review_score,review_comment_title,review_comment_message,"
        "review_creation_date,review_answer_timestamp\n"
        'r1,o1,5,,"Ótimo\nproduto",2018-03-04 00:00:00,2018-03-04 08:00:00\n'
        "r2,o1,1,Queixa,Demorou,2018-03-04 00:00:00,2018-03-04 09:00:00\n"
    ),
    "olist_marketing_qualified_leads_dataset.csv": (
        "mql_id,first_contact_date,landing_page_id,origin\n"
        "won,2018-03-08,page,organic_search\n"
        "open,2018-03-09,page,\n"
    ),
    "olist_closed_deals_dataset.csv": (
        "mql_id,seller_id,sdr_id,sr_id,won_date,business_segment,lead_type,"
        "lead_behaviour_profile,has_company,has_gtin,average_stock,business_type,"
        "declared_product_catalog_size,declared_monthly_revenue\n"
        "won,new-seller,sdr,sr,2018-03-06 11:00:00,books,online,profile,True,False,"
        "1-5,reseller,3,1000.25\n"
    ),
}


class WarehouseBuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = Path(cls.enterClassContext(TemporaryDirectory()))
        cls.source = directory / "sources"
        cls.source.mkdir()
        for name, content in SOURCE_FILES.items():
            (cls.source / name).write_text(content, encoding="utf-8")
        cls.output = directory / "olist.sqlite"
        result = cls.run_warehouse("build", cls.source, cls.output)
        if result.returncode:
            raise RuntimeError(result.stderr)

    @staticmethod
    def run_warehouse(action, source, output):
        return subprocess.run(
            [
                sys.executable,
                str(DATABASE_SCRIPT),
                action,
                "--source-dir",
                str(source),
                "--output",
                str(output),
                "--enrichment-dir",
                str(ENRICHMENT_DIR),
            ],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )

    def test_build_and_check_reconcile_detail_without_fan_out(self):
        result = self.run_warehouse("check", self.source, self.output)
        self.assertEqual(result.returncode, 0, result.stderr)
        with closing(sqlite3.connect(self.output)) as db:
            summarized = db.execute(
                "SELECT order_id, item_count, item_price_cents, freight_cents, "
                "payment_count, payment_amount_cents, has_voucher_payment, "
                "review_count, average_review_score, is_late_delivery "
                "FROM order_summary ORDER BY order_id"
            ).fetchall()
            self.assertEqual(
                summarized,
                [
                    ("o1", 2, 3030, 320, 2, 3250, 1, 2, 3.0, 0),
                    ("o2", 0, None, None, 0, None, None, 0, None, None),
                ],
            )
            self.assertEqual(
                db.execute(
                    "SELECT comment_title, comment_message FROM fact_review WHERE review_id='r1'"
                ).fetchone(),
                (None, "Ótimo\nproduto"),
            )
            self.assertEqual(
                db.execute(
                    "SELECT c.customer_unique_id, g.zip_code_prefix, m.municipality_name "
                    "FROM dim_customer AS c JOIN dim_geography AS g USING (geography_id) "
                    "JOIN dim_municipality AS m USING (municipality_code) "
                    "WHERE c.customer_id='c1'"
                ).fetchone(),
                ("returning", "01001", "São Paulo"),
            )
            self.assertEqual(
                db.execute(
                    "SELECT calendar_date, is_national_holiday FROM dim_date "
                    "WHERE calendar_date IN ('2018-01-01', '2018-01-02', '2019-01-01') "
                    "ORDER BY calendar_date"
                ).fetchall(),
                [("2018-01-01", 1), ("2018-01-02", 0), ("2019-01-01", None)],
            )

    def test_chronology_and_geography_issues_keep_source_records(self):
        with closing(sqlite3.connect(self.output)) as db:
            self.assertCountEqual(
                db.execute(
                    "SELECT source_name, source_record, field_name, issue_type FROM load_issue"
                ).fetchall(),
                [
                    (
                        "geolocation",
                        3,
                        "geolocation_coordinates",
                        "excluded_coordinates",
                    ),
                    (
                        "orders",
                        2,
                        "order_delivered_carrier_date",
                        "timestamp_before_purchase",
                    ),
                    (
                        "orders",
                        2,
                        "order_delivered_customer_date",
                        "timestamp_before_purchase",
                    ),
                    (
                        "orders",
                        2,
                        "order_delivered_customer_date",
                        "delivery_before_carrier",
                    ),
                    ("order_items", 2, "shipping_limit_date", "outside_purchase_years"),
                    ("closed_deals", 1, "won_date", "win_before_first_contact"),
                ],
            )
            self.assertEqual(
                db.execute(
                    "SELECT won_at, first_contact_date, is_marketplace_seller "
                    "FROM fact_seller_lead JOIN dim_seller USING (seller_id) "
                    "WHERE lead_id='won'"
                ).fetchone(),
                ("2018-03-06 11:00:00", "2018-03-08", 0),
            )
            self.assertEqual(
                db.execute(
                    "SELECT record_count FROM load_audit WHERE source_name='geolocation' "
                    "AND check_name='duplicate_observations'"
                ).fetchone(),
                (1,),
            )

    def test_failed_rebuild_keeps_the_previous_database(self):
        with TemporaryDirectory() as directory:
            work = Path(directory)
            source = Path(copytree(self.source, work / "sources"))
            output = Path(copy2(self.output, work / "olist.sqlite"))
            original = output.read_bytes()

            with (source / CATEGORY_FILE).open("a", encoding="utf-8") as file:
                file.write("livros,duplicate source key\n")
            mismatch = self.run_warehouse("build", source, output)
            self.assertNotEqual(mismatch.returncode, 0)
            self.assertIn(f"{CATEGORY_FILE} reconciled rows", mismatch.stderr)
            self.assertEqual(output.read_bytes(), original)

            (source / "olist_orders_dataset.csv").unlink()
            missing = self.run_warehouse("build", source, output)
            self.assertNotEqual(missing.returncode, 0)
            self.assertIn("FileNotFoundError", missing.stderr)
            self.assertEqual(output.read_bytes(), original)
            self.assertEqual(list(work.glob(".olist-*.sqlite*")), [])
