# 1. Project Overview

- The final Bootcamp project is based on the Olist Order and Seller Acquisition dataset, which consists of 11 raw CSV files. The project is divided into several sections: data preparation and database design, exploratory data analysis (EDA), statistical hypothesis testing, machine learning, and a managerial dashboard. This document covers **the dashboard section only**.
- The project requirements for this section include:
  - Data must be retrieved from a database.
  - Power Query must be used for dashboard data preparation.
  - The data model should follow a Star Schema structure as closely as possible.
  - The dashboard language must be English.
  - The workflow must be documented in a reproducible way so that mentors can independently reproduce the results.
  - The dashboard must tell a coherent story that supports managerial decision-making.
- **Current deliverables:** A Power BI report containing 7 role-based pages (with an additional Ad-hoc page for addressing managers' questions currently in the planning stage), 15 queries and one parameter, and a Galaxy Schema data model with 21 relationships.
- **Business Type:** The data structure indicates that the company operates as an **online marketplace**. This conclusion is supported by the presence of 3,095 distinct sellers in the order items, the `is_marketplace_seller` column in `dim_seller`, and a separate seller acquisition funnel. However, the project description does not explicitly identify the company as a marketplace.

# 2. Connecting Power BI to SQLite

Power BI does not have a built-in SQLite connector, so we use ODBC instead.

- **ODBC:** An open standard for connecting applications to databases. Power BI communicates with the ODBC driver, which then reads the SQLite database file.
- **DSN (Data Source Name):** A predefined connection name stored on a specific computer. DSNs are not suitable for a Git-based project because they rely on local configuration and absolute file paths, and they are not automatically available on other users' systems. Therefore, we did not use a DSN.
- **Our solution:** We define the connection string directly in Power Query and use a **parameter** to specify the database file path. Anyone who clones the project only needs to update this single parameter.

# 3. Queries and Data Model

There are sixteen items in the Queries pane: 15 data queries and one parameter, `DatabasePath`.

| Query | Type | What Each Row Represents | Row Count |
|---|---|---|---:|
| `fact_order` | Fact | One order | 99,441 |
| `fact_order_item` | Fact | One order item | 112,650 |
| `fact_payment` | Fact | One payment record | 103,886 |
| `fact_review` | Fact | One review | 99,224 |
| `fact_seller_lead` | Fact | One seller lead | 8,000 |
| `fact_municipality_year` | Fact (Bonus) | One municipality in one year | 16,710 |
| `dim_order` | Dimension | One order (status information) | 99,441 |
| `dim_customer` | Dimension | One customer record | 99,441 |
| `dim_product` | Dimension | One product | 32,951 |
| `dim_seller` | Dimension | One seller | 3,557 |
| `dim_geography` | Dimension | One ZIP code prefix and state combination | 19,219 |
| `dim_municipality` | Dimension (Bonus) | One municipality | 5,570 |
| `dim_date` | Dimension | One calendar day | 1,827 |
| `product_category_translation` | Helper Table | Product category name translations | - |
| `order_summary` | View | One safe, aggregated summary per order | 99,441 |

**Tables excluded from loading, and why:**

- `fact_geolocation_observation` (737,566 rows): Contains a dense collection of geographical coordinates for each ZIP code prefix. Since `dim_geography` already provides one representative point (the median coordinates) for each location, the additional level of geographical detail is unnecessary for the dashboard.
- `load_audit` and `load_issue`: Technical tables used for database loading logs and issue tracking. They are not required for dashboard analysis.
