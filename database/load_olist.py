import csv
from collections import Counter
from datetime import date, datetime, timedelta
from decimal import Decimal
from functools import lru_cache
from itertools import groupby
from math import asin, cos, radians, sin, sqrt
from statistics import median

from state_boundaries import StateBoundaries

SOURCES = {
    name: f"olist_{name}_dataset.csv"
    for name in (
        "customers",
        "sellers",
        "geolocation",
        "products",
        "orders",
        "order_items",
        "order_payments",
        "order_reviews",
        "marketing_qualified_leads",
        "closed_deals",
    )
}
SOURCES["category_translation"] = "product_category_name_translation.csv"

ORDER_TIMESTAMPS = (
    "order_purchase_timestamp",
    "order_approved_at",
    "order_delivered_carrier_date",
    "order_delivered_customer_date",
    "order_estimated_delivery_date",
)
DATE_COLUMNS = {
    "orders": ORDER_TIMESTAMPS,
    "order_items": ("shipping_limit_date",),
    "order_reviews": ("review_creation_date", "review_answer_timestamp"),
    "marketing_qualified_leads": ("first_contact_date",),
    "closed_deals": ("won_date",),
}


def csv_rows(source_dir, source):
    with (source_dir / SOURCES[source]).open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, strict=True)
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(
                    f"{SOURCES[source]}:{reader.line_num}: unexpected column count"
                )
            yield {key: value if value.strip() else None for key, value in row.items()}


def integer(value):
    if value is None:
        return None
    number = Decimal(value)
    if not number.is_finite() or number != number.to_integral_value():
        raise ValueError(f"Expected an integer, received {value!r}")
    return int(number)


def cents(value):
    if value is None:
        return None
    number = Decimal(value) * 100
    if not number.is_finite() or number != number.to_integral_value():
        raise ValueError(f"Expected an amount in whole cents, received {value!r}")
    return int(number)


def boolean(value):
    return None if value is None else {"true": 1, "false": 0}[value.strip().lower()]


def geography_key(zip_code, state):
    if (
        zip_code is None
        or not zip_code.isascii()
        or not zip_code.isdecimal()
        or len(zip_code) > 5
    ):
        raise ValueError(f"Invalid ZIP code prefix: {zip_code!r}")
    return zip_code.zfill(5), state.strip().upper()


def distance_km(start, end):
    if start is None or end is None:
        return None
    lat_a, lon_a = map(radians, start)
    lat_b, lon_b = map(radians, end)
    half_chord = sin((lat_b - lat_a) / 2) ** 2
    half_chord += cos(lat_a) * cos(lat_b) * sin((lon_b - lon_a) / 2) ** 2
    return 2 * 6371.0088 * asin(sqrt(min(1, half_chord)))


class OlistLoader:
    def __init__(self, connection, source_dir):
        self.db = connection
        self.source_dir = source_dir
        self.counts = Counter()
        self.issues = []

    def rows(self, source):
        self.counts[source, "source_rows"] = 0
        for row in csv_rows(self.source_dir, source):
            self.counts[source, "source_rows"] += 1
            yield row

    def issue(self, source, field, original_value, issue_type, source_record=None):
        if source_record is None:
            source_record = self.counts[source, "source_rows"]
        self.issues.append((source, source_record, field, original_value, issue_type))
        self.counts[source, issue_type] += 1

    @staticmethod
    def timestamp(value):
        if value is None:
            return None
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is not None:
            raise ValueError(f"Expected a local timestamp without an offset: {value!r}")
        return parsed.isoformat(sep=" ", timespec="seconds")

    def load_geography(self, customers, sellers):
        geography_ids = {}
        is_in_state = lru_cache(maxsize=65536)(StateBoundaries().contains)

        def get_id(zip_code, state):
            key = geography_key(zip_code, state)
            if key not in geography_ids:
                geo_id = len(geography_ids) + 1
                self.db.execute(
                    "INSERT INTO dim_geography (geography_id, zip_code_prefix, state_code) "
                    "VALUES (?, ?, ?)",
                    (geo_id, *key),
                )
                geography_ids[key] = geo_id
            return geography_ids[key]

        def observations():
            for row in self.rows("geolocation"):
                raw_lat, raw_lon = row["geolocation_lat"], row["geolocation_lng"]
                state = row["geolocation_state"].strip().upper()
                geo_id = get_id(row["geolocation_zip_code_prefix"], state)
                try:
                    lat = float(raw_lat or "nan")
                    lon = float(raw_lon or "nan")
                except ValueError:
                    lat, lon = float("nan"), float("nan")
                if not is_in_state(state, lat, lon):
                    self.issue(
                        "geolocation",
                        "geolocation_coordinates",
                        f"{raw_lat or ''},{raw_lon or ''}",
                        "excluded_coordinates",
                    )
                    continue
                yield (geo_id, lat, lon, (row["geolocation_city"] or "").strip())

        inserted = self.db.executemany(
            "INSERT INTO fact_geolocation_observation VALUES (?, ?, ?, ?) "
            "ON CONFLICT DO NOTHING",
            observations(),
        ).rowcount
        self.counts["geolocation", "duplicate_observations"] = (
            self.counts["geolocation", "source_rows"]
            - self.counts["geolocation", "excluded_coordinates"]
            - inserted
        )
        self.counts["geolocation", "accepted_observations"] = inserted

        customer_geographies = {}
        for row in customers:
            geo_id = get_id(row["customer_zip_code_prefix"], row["customer_state"])
            customer_geographies[row["customer_id"]] = geo_id
            self.db.execute(
                "INSERT INTO dim_customer (customer_id, customer_unique_id, geography_id, city) VALUES (?, ?, ?, ?)",
                (
                    row["customer_id"],
                    row["customer_unique_id"],
                    geo_id,
                    row["customer_city"].strip(),
                ),
            )
        seller_geographies = {}
        for row in sellers:
            geo_id = get_id(row["seller_zip_code_prefix"], row["seller_state"])
            seller_geographies[row["seller_id"]] = geo_id
            self.db.execute(
                "INSERT INTO dim_seller (seller_id, geography_id, city, is_marketplace_seller) VALUES (?, ?, ?, 1)",
                (row["seller_id"], geo_id, row["seller_city"].strip()),
            )

        points = self.db.execute(
            "SELECT DISTINCT geography_id, latitude, longitude "
            "FROM fact_geolocation_observation ORDER BY geography_id"
        )
        centers = {}
        states = {geo_id: state for (_, state), geo_id in geography_ids.items()}
        for geo_id, points_at_zip in groupby(points, key=lambda point: point[0]):
            observations_at_zip = [(lat, lon) for _, lat, lon in points_at_zip]
            latitudes, longitudes = zip(*observations_at_zip)
            center = (median(latitudes), median(longitudes))
            if not is_in_state(states[geo_id], *center):
                self.counts["geolocation", "median_replaced_with_observation"] += 1
                center = min(
                    observations_at_zip,
                    key=lambda point: (distance_km(center, point), point),
                )
            centers[geo_id] = center
        self.db.executemany(
            "UPDATE dim_geography SET latitude = ?, longitude = ? WHERE geography_id = ?",
            ((lat, lon, geo_id) for geo_id, (lat, lon) in centers.items()),
        )
        self.counts["customers", "missing_geography_coordinates"] = sum(
            key not in centers for key in customer_geographies.values()
        )
        self.counts["sellers", "missing_geography_coordinates"] = sum(
            key not in centers for key in seller_geographies.values()
        )
        return customer_geographies, seller_geographies, centers

    def load_products(self):
        translations = {
            row["product_category_name"]: row["product_category_name_english"]
            for row in self.rows("category_translation")
        }
        self.db.executemany(
            "INSERT INTO product_category_translation VALUES (?, ?)",
            translations.items(),
        )
        sizes = (
            "product_name_lenght",
            "product_description_lenght",
            "product_photos_qty",
            "product_weight_g",
            "product_length_cm",
            "product_height_cm",
            "product_width_cm",
        )
        for row in self.rows("products"):
            category = row["product_category_name"]
            english = translations.get(category)
            if category is not None and english is None:
                self.counts["products", "missing_category_translation"] += 1
            self.db.execute(
                "INSERT INTO dim_product VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    row["product_id"],
                    category,
                    english,
                    *(integer(row[field]) for field in sizes),
                ),
            )

    def load_orders(self, customer_geographies):
        order_context = {}
        self.purchase_years = set()
        for row in self.rows("orders"):
            order_id, customer_id = row["order_id"], row["customer_id"]
            geo_id = customer_geographies[customer_id]
            timestamps = [self.timestamp(row[field]) for field in ORDER_TIMESTAMPS]
            purchased_at = timestamps[0]
            purchase_date = purchased_at[:10]
            self.purchase_years.add(int(purchase_date[:4]))
            approved_at, carrier_at, delivered_at, estimated_at = timestamps[1:]
            for field, timestamp in zip(
                ORDER_TIMESTAMPS[1:4], (approved_at, carrier_at, delivered_at)
            ):
                if timestamp is not None and timestamp < purchased_at:
                    self.issue("orders", field, row[field], "timestamp_before_purchase")
            if estimated_at is not None and estimated_at[:10] < purchase_date:
                field = "order_estimated_delivery_date"
                self.issue("orders", field, row[field], "date_before_purchase")
            if (
                delivered_at is not None
                and carrier_at is not None
                and delivered_at < carrier_at
            ):
                field = "order_delivered_customer_date"
                self.issue("orders", field, row[field], "delivery_before_carrier")

            self.db.execute(
                "INSERT INTO dim_order VALUES (?, ?)", (order_id, row["order_status"])
            )
            self.db.execute(
                "INSERT INTO fact_order (order_id, customer_id, geography_id, purchased_at, "
                "approved_at, handed_to_carrier_at, delivered_at, estimated_delivery_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (order_id, customer_id, geo_id, *timestamps),
            )
            order_context[order_id] = (customer_id, geo_id, purchase_date)
        return order_context

    def load_order_details(self, orders, sellers, centers):
        for row in self.rows("order_items"):
            order_id, seller_id = row["order_id"], row["seller_id"]
            customer_id, customer_geo, purchase_date = orders[order_id]
            seller_geo = sellers[seller_id]
            shipping_at = self.timestamp(row["shipping_limit_date"])
            if int(shipping_at[:4]) not in self.purchase_years:
                self.issue(
                    "order_items",
                    "shipping_limit_date",
                    shipping_at,
                    "outside_purchase_years",
                )
            self.db.execute(
                "INSERT INTO fact_order_item (order_id, item_number, customer_id, product_id, "
                "seller_id, customer_geography_id, seller_geography_id, purchase_date, "
                "shipping_limit_at, price_cents, freight_cents, distance_km) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    order_id,
                    integer(row["order_item_id"]),
                    customer_id,
                    row["product_id"],
                    seller_id,
                    customer_geo,
                    seller_geo,
                    purchase_date,
                    shipping_at,
                    cents(row["price"]),
                    cents(row["freight_value"]),
                    distance_km(centers.get(customer_geo), centers.get(seller_geo)),
                ),
            )

        for row in self.rows("order_payments"):
            order_id = row["order_id"]
            customer_id, _, purchase_date = orders[order_id]
            self.db.execute(
                "INSERT INTO fact_payment VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    order_id,
                    integer(row["payment_sequential"]),
                    customer_id,
                    purchase_date,
                    row["payment_type"],
                    integer(row["payment_installments"]),
                    cents(row["payment_value"]),
                ),
            )

        for row in self.rows("order_reviews"):
            order_id = row["order_id"]
            customer_id, _, purchase_date = orders[order_id]
            self.db.execute(
                "INSERT INTO fact_review (order_id, review_id, customer_id, purchase_date, "
                "review_score, comment_title, comment_message, created_at, answered_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    order_id,
                    row["review_id"],
                    customer_id,
                    purchase_date,
                    integer(row["review_score"]),
                    row["review_comment_title"],
                    row["review_comment_message"],
                    self.timestamp(row["review_creation_date"]),
                    self.timestamp(row["review_answer_timestamp"]),
                ),
            )

    def load_leads(self, marketplace_sellers):
        deals = {}
        for row in self.rows("closed_deals"):
            lead_id = row["mql_id"]
            if lead_id in deals:
                raise ValueError(f"Duplicate closed deal for lead {lead_id}")
            deals[lead_id] = (row, self.counts["closed_deals", "source_rows"])
        for lead in self.rows("marketing_qualified_leads"):
            lead_id = lead["mql_id"]
            deal, deal_record = deals.pop(lead_id, ({}, None))
            seller_id = deal.get("seller_id")
            if seller_id is not None and seller_id not in marketplace_sellers:
                self.counts["closed_deals", "seller_absent_from_marketplace"] += 1
                self.db.execute(
                    "INSERT INTO dim_seller (seller_id, is_marketplace_seller) VALUES (?, 0) "
                    "ON CONFLICT (seller_id) DO NOTHING",
                    (seller_id,),
                )
            first_contact = date.fromisoformat(lead["first_contact_date"]).isoformat()
            won_at = self.timestamp(deal.get("won_date"))
            if won_at is not None and won_at[:10] < first_contact:
                self.issue(
                    "closed_deals",
                    "won_date",
                    deal["won_date"],
                    "win_before_first_contact",
                    source_record=deal_record,
                )
            self.db.execute(
                "INSERT INTO fact_seller_lead (lead_id, first_contact_date, landing_page_id, "
                "origin, seller_id, sales_development_rep_id, sales_rep_id, won_at, "
                "business_segment, lead_type, lead_behavior_profile, has_company, has_gtin, "
                "average_stock_range, business_type, declared_catalog_size, "
                "declared_monthly_revenue_cents) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    lead_id,
                    first_contact,
                    lead["landing_page_id"],
                    lead["origin"],
                    seller_id,
                    deal.get("sdr_id"),
                    deal.get("sr_id"),
                    won_at,
                    deal.get("business_segment"),
                    deal.get("lead_type"),
                    deal.get("lead_behaviour_profile"),
                    boolean(deal.get("has_company")),
                    boolean(deal.get("has_gtin")),
                    deal.get("average_stock"),
                    deal.get("business_type"),
                    integer(deal.get("declared_product_catalog_size")),
                    cents(deal.get("declared_monthly_revenue")),
                ),
            )
        if deals:
            raise ValueError(f"{len(deals)} closed deals lack a qualified lead")

    def load_dates(self):
        years = {2016, 2018}
        for source, columns in DATE_COLUMNS.items():
            for row in csv_rows(self.source_dir, source):
                years.update(
                    date.fromisoformat(row[key][:10]).year
                    for key in columns
                    if row[key]
                )
        first_day = date(min(years), 1, 1)
        last_day = date(max(years), 12, 31)
        dates = (
            first_day + timedelta(days=offset)
            for offset in range((last_day - first_day).days + 1)
        )
        self.db.executemany(
            "INSERT INTO dim_date (calendar_date, calendar_year, calendar_quarter, "
            "calendar_month, iso_weekday, is_weekend) VALUES (?, ?, ?, ?, ?, ?)",
            (
                (
                    day.isoformat(),
                    day.year,
                    (day.month - 1) // 3 + 1,
                    day.month,
                    day.isoweekday(),
                    int(day.isoweekday() >= 6),
                )
                for day in dates
            ),
        )

    def load(self):
        self.load_dates()
        customers = list(self.rows("customers"))
        sellers = list(self.rows("sellers"))
        customer_geos, seller_geos, centers = self.load_geography(customers, sellers)
        self.load_products()
        self.load_order_details(self.load_orders(customer_geos), seller_geos, centers)
        self.load_leads(seller_geos)
        self.db.executemany(
            "INSERT INTO load_audit VALUES (?, ?, ?)",
            (
                (source, check, count)
                for (source, check), count in sorted(self.counts.items())
            ),
        )
        self.db.executemany(
            "INSERT INTO load_issue VALUES (?, ?, ?, ?, ?)", self.issues
        )
