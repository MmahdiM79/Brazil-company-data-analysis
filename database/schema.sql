CREATE TABLE dim_date (
    calendar_date TEXT PRIMARY KEY NOT NULL,
    calendar_year INTEGER NOT NULL,
    calendar_quarter INTEGER NOT NULL CHECK (calendar_quarter BETWEEN 1 AND 4),
    calendar_month INTEGER NOT NULL CHECK (calendar_month BETWEEN 1 AND 12),
    iso_weekday INTEGER NOT NULL CHECK (iso_weekday BETWEEN 1 AND 7),
    is_weekend INTEGER NOT NULL CHECK (is_weekend IN (0, 1))
) STRICT;

CREATE TABLE dim_geography (
    geography_id INTEGER PRIMARY KEY,
    zip_code_prefix TEXT NOT NULL CHECK (zip_code_prefix GLOB '[0-9][0-9][0-9][0-9][0-9]'),
    state_code TEXT NOT NULL CHECK (state_code GLOB '[A-Z][A-Z]'),
    latitude REAL,
    longitude REAL,
    UNIQUE (zip_code_prefix, state_code),
    CHECK ((latitude IS NULL) = (longitude IS NULL))
) STRICT;

CREATE TABLE dim_customer (
    customer_id TEXT PRIMARY KEY NOT NULL,
    customer_unique_id TEXT NOT NULL,
    geography_id INTEGER NOT NULL REFERENCES dim_geography,
    city TEXT NOT NULL
) STRICT;

CREATE TABLE dim_seller (
    seller_id TEXT PRIMARY KEY NOT NULL,
    geography_id INTEGER REFERENCES dim_geography,
    city TEXT,
    is_marketplace_seller INTEGER NOT NULL CHECK (is_marketplace_seller IN (0, 1))
) STRICT;

CREATE TABLE dim_product (
    product_id TEXT PRIMARY KEY NOT NULL,
    category_name_portuguese TEXT,
    category_name_english TEXT,
    name_length INTEGER,
    description_length INTEGER,
    photo_count INTEGER,
    weight_g INTEGER,
    length_cm INTEGER,
    height_cm INTEGER,
    width_cm INTEGER
) STRICT;

CREATE TABLE product_category_translation (
    category_name_portuguese TEXT PRIMARY KEY NOT NULL,
    category_name_english TEXT NOT NULL
) STRICT;

CREATE TABLE dim_order (
    order_id TEXT PRIMARY KEY NOT NULL,
    order_status TEXT NOT NULL
) STRICT;

CREATE TABLE fact_order (
    order_id TEXT PRIMARY KEY NOT NULL REFERENCES dim_order,
    customer_id TEXT NOT NULL REFERENCES dim_customer,
    geography_id INTEGER NOT NULL REFERENCES dim_geography,
    purchased_at TEXT NOT NULL,
    approved_at TEXT,
    handed_to_carrier_at TEXT,
    delivered_at TEXT,
    estimated_delivery_at TEXT,
    purchase_date TEXT GENERATED ALWAYS AS (substr(purchased_at, 1, 10)) STORED REFERENCES dim_date,
    approval_date TEXT GENERATED ALWAYS AS (substr(approved_at, 1, 10)) STORED REFERENCES dim_date,
    carrier_date TEXT GENERATED ALWAYS AS (substr(handed_to_carrier_at, 1, 10)) STORED REFERENCES dim_date,
    delivery_date TEXT GENERATED ALWAYS AS (substr(delivered_at, 1, 10)) STORED REFERENCES dim_date,
    estimated_delivery_date TEXT GENERATED ALWAYS AS (substr(estimated_delivery_at, 1, 10)) STORED REFERENCES dim_date
) STRICT;

CREATE TABLE fact_order_item (
    order_id TEXT NOT NULL REFERENCES dim_order,
    item_number INTEGER NOT NULL CHECK (item_number > 0),
    customer_id TEXT NOT NULL REFERENCES dim_customer,
    product_id TEXT NOT NULL REFERENCES dim_product,
    seller_id TEXT NOT NULL REFERENCES dim_seller,
    customer_geography_id INTEGER NOT NULL REFERENCES dim_geography,
    seller_geography_id INTEGER NOT NULL REFERENCES dim_geography,
    purchase_date TEXT NOT NULL REFERENCES dim_date,
    shipping_limit_at TEXT NOT NULL,
    shipping_limit_date TEXT GENERATED ALWAYS AS (substr(shipping_limit_at, 1, 10)) STORED REFERENCES dim_date,
    price_cents INTEGER NOT NULL CHECK (price_cents >= 0),
    freight_cents INTEGER NOT NULL CHECK (freight_cents >= 0),
    distance_km REAL CHECK (distance_km >= 0),
    PRIMARY KEY (order_id, item_number)
) STRICT;

CREATE TABLE fact_payment (
    order_id TEXT NOT NULL REFERENCES dim_order,
    payment_number INTEGER NOT NULL CHECK (payment_number > 0),
    customer_id TEXT NOT NULL REFERENCES dim_customer,
    purchase_date TEXT NOT NULL REFERENCES dim_date,
    payment_type TEXT NOT NULL,
    installment_count INTEGER NOT NULL CHECK (installment_count >= 0),
    payment_amount_cents INTEGER NOT NULL CHECK (payment_amount_cents >= 0),
    PRIMARY KEY (order_id, payment_number)
) STRICT;

CREATE TABLE fact_review (
    order_id TEXT NOT NULL REFERENCES dim_order,
    review_id TEXT NOT NULL,
    customer_id TEXT NOT NULL REFERENCES dim_customer,
    purchase_date TEXT NOT NULL REFERENCES dim_date,
    review_score INTEGER NOT NULL CHECK (review_score BETWEEN 1 AND 5),
    comment_title TEXT,
    comment_message TEXT,
    created_at TEXT NOT NULL,
    answered_at TEXT,
    creation_date TEXT GENERATED ALWAYS AS (substr(created_at, 1, 10)) STORED REFERENCES dim_date,
    answer_date TEXT GENERATED ALWAYS AS (substr(answered_at, 1, 10)) STORED REFERENCES dim_date,
    PRIMARY KEY (order_id, review_id)
) STRICT;

CREATE TABLE fact_seller_lead (
    lead_id TEXT PRIMARY KEY NOT NULL,
    first_contact_date TEXT NOT NULL REFERENCES dim_date,
    landing_page_id TEXT,
    origin TEXT,
    seller_id TEXT REFERENCES dim_seller,
    sales_development_rep_id TEXT,
    sales_rep_id TEXT,
    won_at TEXT,
    win_date TEXT GENERATED ALWAYS AS (substr(won_at, 1, 10)) STORED REFERENCES dim_date,
    business_segment TEXT,
    lead_type TEXT,
    lead_behavior_profile TEXT,
    has_company INTEGER CHECK (has_company IN (0, 1)),
    has_gtin INTEGER CHECK (has_gtin IN (0, 1)),
    average_stock_range TEXT,
    business_type TEXT,
    declared_catalog_size INTEGER CHECK (declared_catalog_size >= 0),
    declared_monthly_revenue_cents INTEGER CHECK (declared_monthly_revenue_cents >= 0),
    CHECK ((seller_id IS NULL) = (won_at IS NULL))
) STRICT;

CREATE TABLE fact_geolocation_observation (
    geography_id INTEGER NOT NULL REFERENCES dim_geography,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    city TEXT NOT NULL,
    PRIMARY KEY (geography_id, latitude, longitude, city)
) STRICT, WITHOUT ROWID;

CREATE TABLE load_audit (
    source_name TEXT NOT NULL,
    check_name TEXT NOT NULL,
    record_count INTEGER NOT NULL CHECK (record_count >= 0),
    PRIMARY KEY (source_name, check_name)
) STRICT;

CREATE TABLE load_issue (
    source_name TEXT NOT NULL,
    source_record INTEGER NOT NULL,
    field_name TEXT NOT NULL,
    original_value TEXT NOT NULL,
    issue_type TEXT NOT NULL,
    PRIMARY KEY (source_name, source_record, field_name, issue_type)
) STRICT;

CREATE INDEX dim_customer_unique_id ON dim_customer (customer_unique_id);
CREATE INDEX fact_order_purchase_date ON fact_order (purchase_date);
CREATE INDEX fact_order_customer_id ON fact_order (customer_id);
CREATE INDEX fact_order_item_product_id ON fact_order_item (product_id);
CREATE INDEX fact_order_item_seller_id ON fact_order_item (seller_id);
CREATE INDEX fact_payment_type ON fact_payment (payment_type);
CREATE INDEX fact_review_creation_date ON fact_review (creation_date);
CREATE INDEX fact_seller_lead_contact_date ON fact_seller_lead (first_contact_date);

CREATE VIEW order_summary AS
WITH item_totals AS (
    SELECT order_id, count(*) AS item_count, sum(price_cents) AS item_price_cents,
           sum(freight_cents) AS freight_cents
    FROM fact_order_item
    GROUP BY order_id
), payment_totals AS (
    SELECT order_id, count(*) AS payment_count, sum(payment_amount_cents) AS payment_amount_cents,
           max(payment_type = 'voucher') AS has_voucher_payment
    FROM fact_payment
    GROUP BY order_id
), review_totals AS (
    SELECT order_id, count(*) AS review_count, avg(review_score) AS average_review_score
    FROM fact_review
    GROUP BY order_id
)
SELECT o.order_id, d.order_status, o.customer_id, c.customer_unique_id, o.purchase_date,
       o.purchased_at, o.estimated_delivery_at, o.delivered_at,
       CASE WHEN d.order_status = 'delivered'
                   AND o.delivered_at >= o.purchased_at
                   AND o.estimated_delivery_date >= o.purchase_date
                   AND (o.handed_to_carrier_at IS NULL
                        OR o.handed_to_carrier_at BETWEEN o.purchased_at AND o.delivered_at)
            THEN o.delivery_date > o.estimated_delivery_date
       END AS is_late_delivery,
       coalesce(i.item_count, 0) AS item_count, i.item_price_cents, i.freight_cents,
       coalesce(p.payment_count, 0) AS payment_count, p.payment_amount_cents, p.has_voucher_payment,
       coalesce(r.review_count, 0) AS review_count, r.average_review_score
FROM fact_order AS o
JOIN dim_order AS d USING (order_id)
JOIN dim_customer AS c USING (customer_id)
LEFT JOIN item_totals AS i USING (order_id)
LEFT JOIN payment_totals AS p USING (order_id)
LEFT JOIN review_totals AS r USING (order_id);
