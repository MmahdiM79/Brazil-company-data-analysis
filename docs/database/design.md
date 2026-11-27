# SQLite warehouse design

SQLite gives the project a single portable database that can be built and queried locally without running a database server. The loader uses Python's standard library. The warehouse uses a set of stars with shared dimensions so orders, line items, payments, reviews, and seller acquisition can be analyzed at their own grains. The SQL definitions are in [the core schema](../../database/schema.sql) and [the enrichment schema](../../database/enrichment_schema.sql).

## Order-item star at a glance

![Six dimensions radiate from fact_order_item. Geography links through buyer and seller keys. Date links through purchase and shipping-limit keys.](order_item_star.svg)

Each spoke connects `fact_order_item` to one of its six dimensions. The labels show the foreign keys on the item fact. Other facts have their own grains and reuse dimensions such as order, customer, and date. The detailed diagrams below show those relationships.

## Grain and relationships

| Fact | Row grain and primary key | Dimension links |
| --- | --- | --- |
| `fact_order` | One order, `order_id` | Order, customer, customer geography, and dates for purchase, approval, carrier handoff, actual delivery, and estimated delivery |
| `fact_order_item` | One numbered item within an order, `(order_id, item_number)` | Order, customer, product, seller, buyer and seller geography, purchase date, and shipping limit date |
| `fact_payment` | One payment sequence within an order, `(order_id, payment_number)` | Order, customer, and purchase date. The source supplies no separate payment timestamp |
| `fact_review` | One review within an order, `(order_id, review_id)` | Order, customer, purchase date, review creation date, and answer date |
| `fact_seller_lead` | One qualified lead, `lead_id` | First contact date and, when a deal was won, seller and win date |
| `fact_geolocation_observation` | One accepted coordinate and city combination, `(geography_id, latitude, longitude, city)` | Geography |
| `fact_municipality_year` | One municipality in one reference year, `(municipality_code, reference_year)` | Municipality and January 1 of the reference year as a calendar key |

`dim_order` uses `order_id` and holds the supplied order status. `dim_customer`, `dim_product`, and `dim_seller` use their Olist IDs. Use `customer_unique_id` to group purchases by returning customer. `customer_id` identifies the source customer record linked to an order. `dim_geography` uses an integer key with a unique ZIP prefix and state pair. The customer and seller dimensions link to geography and optionally to `dim_municipality` by official IBGE code. `dim_date` is shared across date roles and keyed by the calendar date.

The product dimension holds both the Portuguese category and its English translation when available. The full lookup is retained in `product_category_translation`. Won deals can reference sellers absent from the marketplace CSV. These sellers remain in `dim_seller` with `is_marketplace_seller = 0` and unknown geography and municipality.

### Orders and line items

```mermaid
erDiagram
    direction LR

    dim_order ||--o| fact_order : order_id
    dim_order ||--o{ fact_order_item : order_id

    dim_customer ||..o{ fact_order : customer_id
    dim_customer ||..o{ fact_order_item : customer_id

    dim_product ||..o{ fact_order_item : product_id
    dim_seller ||..o{ fact_order_item : seller_id
    dim_geography ||..o{ fact_order : geography_id
    dim_geography ||..o{ fact_order_item : "buyer and seller geography"
    dim_date ||..o{ fact_order : "order dates"
    dim_date ||..o{ fact_order_item : "purchase and shipping dates"
```

The crow's-foot markers show the cardinality for each foreign key. Solid lines show keys that also form part or all of the child primary key. Grouped edges stand for separate roles in the same dimension.

- Both `customer_geography_id` and `seller_geography_id` are required on an item.
- `purchase_date` is required on all four facts. `shipping_limit_date` on items and `creation_date` on reviews are also required. These date keys come from required source values.
- The grouped date edges also cover the optional `approval_date`, `carrier_date`, `delivery_date`, and `estimated_delivery_date` on orders and `answer_date` on reviews. When present, each points to one calendar row.

### Payments and reviews

```mermaid
erDiagram
    direction LR

    dim_order ||--o{ fact_payment : order_id
    dim_order ||--o{ fact_review : order_id
    dim_customer ||..o{ fact_payment : customer_id
    dim_customer ||..o{ fact_review : customer_id
    dim_date ||..o{ fact_payment : purchase_date
    dim_date ||..o{ fact_review : "purchase and review dates"
```

### Geography, seller acquisition, and enrichment

```mermaid
erDiagram
    direction LR

    dim_geography ||..o{ dim_customer : geography_id
    dim_geography |o..o{ dim_seller : geography_id
    dim_geography ||--o{ fact_geolocation_observation : geography_id

    dim_municipality |o..o{ dim_customer : municipality_code
    dim_municipality |o..o{ dim_seller : municipality_code
    dim_municipality ||--o{ fact_municipality_year : municipality_code
    dim_date ||..o{ fact_municipality_year : reference_date

    dim_seller |o..o{ fact_seller_lead : seller_id
    dim_date ||..o{ fact_seller_lead : "contact and win dates"
```

On leads, `first_contact_date` is required. `win_date` and `seller_id` are present when a deal has a recorded win. The annual indicator's `reference_date` is generated from the required `reference_year`. The diagrams show foreign-key relationships. The category translation lookup, audit tables, and `order_summary` view are documented in the surrounding sections.

## Types and cleaning

- Times are stored as local, timezone-free ISO text with second precision. Date-only fields and date keys use `YYYY-MM-DD`. Date keys derived from a timestamp use its local calendar day. The calendar covers the full years spanned by the source events, including unusual timestamps retained for audit, and includes 2016–2018 for the enrichment.
- Item prices, freight, payment amounts, and declared monthly revenue are stored as integer cents. The loader uses decimal parsing and requires amounts expressible in whole cents. The separate GDP fact retains the source unit of thousands of Brazilian reais. ZIP prefixes remain five-character text to preserve leading zeroes.
- The CSV reader maps empty and whitespace-only fields to SQL `NULL` before loading. The geography observation key uses an empty string when the source city is absent. Missing translations, distances, municipality matches, and optional timestamps remain unknown. When an order has no related rows, `order_summary` returns zero for the related counts and `NULL` for absent sums, scores, or payment indicators.
- Coordinate exclusions and chronology anomalies are traceable in `load_issue`. Its source record number is one-based and counts CSV data records after the header. Full timestamps are compared for approval, carrier handoff, and delivery versus purchase, and for delivery versus handoff. Estimated delivery and first contact use calendar-day precision. Unusual shipping-limit years and wins earlier than first contact are recorded. The original event values remain available for inspection.
- The loader removes duplicate accepted geography observations. `load_audit` records row counts, exclusions, duplicate observations, and missing or ambiguous matches. Raw CSVs remain under `project_description/data/`.

## Safe aggregation and feature use

`order_summary` aggregates items, payments, and reviews independently by `order_id` before joining them to orders. Joining the three detail facts directly on `order_id` multiplies rows and inflates sums. Use the item fact for seller or product totals. Aggregate other facts to a shared grain before combining them.

`is_late_delivery` applies to orders marked delivered with a known estimate on or after the purchase day and a valid purchase-to-delivery timeline. A recorded carrier handoff must fall between purchase and delivery. The flag compares local calendar days, so delivery later in the day on the estimated date is on time. Orders outside this population have a `NULL` flag.

`has_voucher_payment` reflects the observed Olist payment type. The source has no separate promotion-code field. Payment, item-price, and freight totals are separate measures. `distance_km` is a straight-line distance between representative ZIP-prefix coordinates, so it does not measure the actual route or exact addresses. The [enrichment guide](enrichment.md) describes the boundary filter, representative-point fallback, and coverage.

For customer modeling, group order history by `customer_unique_id` and restrict it to what was observable at the prediction time. For review modeling, `fact_review` retains the Portuguese text, score, and timestamps at review grain. Use the score as a label when appropriate. Delivery outcomes, reviews, won-deal fields, and annual municipal indicators may become available after prediction time. Apply an explicit cutoff and use the indicator publication date or vintage before including it as a feature.

`make build-db` loads a temporary SQLite file with foreign keys enabled and replaces `database/olist.sqlite` only after validation. `make check-db` opens the result read-only and checks SQLite integrity, foreign keys, source row counts, monetary reconciliation, municipality-year records, and holidays.
