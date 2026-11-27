import csv
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path

from database.state_boundaries import Ring, StateBoundaries

DATABASE_DIR = Path(__file__).resolve().parents[1]
GEOLOCATION = (
    DATABASE_DIR.parent
    / "project_description"
    / "data"
    / "olist_geolocation_dataset.csv"
)


class BoundaryTests(unittest.TestCase):
    def test_closed_ring_edges_and_vertices_are_uncertain(self):
        ring = Ring([(0, 0), (2, 0), (2, 2), (0, 2), (0, 0)])
        self.assertIs(ring.contains(1, 1), True)
        self.assertIs(ring.contains(3, 1), False)
        for point in [(0, 0), (0, 1), (1, 0), (2, 2)]:
            with self.subTest(point=point):
                self.assertIsNone(ring.contains(*point))

    def test_reviewed_zip_prefixes_use_the_declared_state(self):
        states = StateBoundaries()
        prefixes = {("RJ", "28145"): [], ("AP", "68985"): []}
        with GEOLOCATION.open(encoding="utf-8-sig", newline="") as source:
            for row in csv.DictReader(source):
                state = row["geolocation_state"]
                key = (state, row["geolocation_zip_code_prefix"])
                if key in prefixes:
                    point = (
                        float(row["geolocation_lat"]),
                        float(row["geolocation_lng"]),
                    )
                    prefixes[key].append(states.contains(state, *point))
        self.assertCountEqual(prefixes["RJ", "28145"], [True, True, False, False])
        self.assertCountEqual(prefixes["AP", "68985"], [True, False, False])


class DeliveryTests(unittest.TestCase):
    def test_late_delivery_uses_status_and_valid_local_calendar_days(self):
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript((DATABASE_DIR / "schema.sql").read_text(encoding="utf-8"))
            db.execute(
                "INSERT INTO dim_customer VALUES ('customer', 'buyer', 1, 'City')"
            )
            cases = [
                ("on_time", "delivered", None, "2018-03-03 19:00:00"),
                ("late", "delivered", None, "2018-03-04 01:00:00"),
                ("canceled", "canceled", None, "2018-03-04 01:00:00"),
                ("before_purchase", "delivered", None, "2018-03-01 08:00:00"),
                (
                    "before_carrier",
                    "delivered",
                    "2018-03-03 20:00:00",
                    "2018-03-03 19:00:00",
                ),
                (
                    "carrier_before_purchase",
                    "delivered",
                    "2018-03-01 08:00:00",
                    "2018-03-03 19:00:00",
                ),
            ]
            for order_id, status, carrier, delivery in cases:
                db.execute("INSERT INTO dim_order VALUES (?, ?)", (order_id, status))
                db.execute(
                    "INSERT INTO fact_order (order_id, customer_id, geography_id, purchased_at, "
                    "handed_to_carrier_at, delivered_at, estimated_delivery_at) "
                    "VALUES (?, 'customer', 1, '2018-03-01 10:00:00', ?, ?, '2018-03-03 00:00:00')",
                    (order_id, carrier, delivery),
                )
            actual = dict(
                db.execute("SELECT order_id, is_late_delivery FROM order_summary")
            )
        self.assertEqual(
            actual,
            {
                "on_time": 0,
                "late": 1,
                "canceled": None,
                "before_purchase": None,
                "before_carrier": None,
                "carrier_before_purchase": None,
            },
        )


if __name__ == "__main__":
    unittest.main()
