# Brazil Company Data Analysis

The final project for the Quera Data Analytics Bootcamp uses Olist's Brazilian e-commerce orders and seller acquisition data. The assignment covers data preparation, exploratory analysis, statistical testing, machine learning, and a management dashboard.

## Setup

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and GNU Make 3.81 or later. The project uses Python 3.14.

From the repository root, run:

```bash
make setup
```

Run `make help` to list the available commands.

## Project materials

- [Project brief](project_description/project-brief.html) — the original assignment in Persian. Open the file in a browser to read it.
- [Raw data](project_description/data/) — eleven CSV files covering orders and the seller acquisition funnel.

## SQLite warehouse

Run these commands from the repository root to build and verify `database/olist.sqlite`. The build uses the checked-in source files and works offline after setup. It replaces the previous database after validation succeeds.

```bash
make build-db
make check-db
```

Use `make fetch-enrichment` to refresh the IBGE snapshot from its official API. This command requires internet access and `curl`. [Municipal GDP, SIDRA table 5938, variable 37](https://sidra.ibge.gov.br/tabela/5938) · [Estimated population, SIDRA table 6579, variable 9324](https://sidra.ibge.gov.br/tabela/6579)

The national holiday calendar covers 2016–2018. Its scope is the days marked as national holidays in the federal calendars. Dates outside that coverage have a NULL holiday flag. [2016 federal calendar](https://legis.sigepe.gov.br/sigepe-bgp-ws-legis/legis-service/download/?id=0000359629-ALPDF%2F2018) · [2017 federal calendar](https://www.gov.br/servidor/pt-br/arquivos/161129_port_369_feriados_2017.pdf) · [2018 federal calendar](https://legis.sigepe.gov.br/sigepe-bgp-ws-legis/legis-service/download/?id=0000359052-ALPDF%2F2018)

### Querying the warehouse

- Use `order_summary` for one row per order and totals that avoid multiplication across items, payments, and reviews. `is_late_delivery` is defined for orders marked delivered with an estimate and a valid purchase-to-delivery timeline. A recorded carrier handoff must fall between purchase and delivery. Delivery on the estimated local calendar date is on time. Orders outside this population have a NULL flag. Payment totals reflect observed payments. A voucher is a payment type in Olist. The source has no separate promotion code field.
- Use `fact_order_item` for item prices, freight, and approximate straight-line distances between ZIP-prefix coordinates. The calculation uses the median latitude and longitude of distinct points strictly inside their declared state, using the offline maximum-detail IBGE state mesh in `database/enrichment/ibge_state_boundaries.geojson`. Points on a mesh boundary or outside their declared state are recorded as exclusions, including uncertain near-border or coastal points outside the simplified mesh. If the median falls outside the state or on its boundary, the nearest accepted observation is used. A ZIP prefix with no accepted point keeps NULL coordinates and yields NULL distances. [IBGE boundary API](https://servicodados.ibge.gov.br/api/v3/malhas/paises/BR?formato=application%2Fvnd.geo%2Bjson&qualidade=maxima&intrarregiao=UF)
- Use `dim_customer.customer_unique_id` to group purchases by customer, and `fact_review` for the original Portuguese review text, score, and timestamps. Select only fields available at the intended prediction time when constructing ML features.
- Use `fact_seller_lead` for one row per qualified lead. `won_at` records observed conversions. Sellers absent from the marketplace file are retained with `dim_seller.is_marketplace_seller = 0`.
- Use `fact_municipality_year` for nominal GDP in thousands of BRL and estimated population. Join using the official municipality code and the intended reference year. Municipality links use a unique normalized city name and state. For historical predictions, check the publication date before using annual values as features.
- Use `load_audit` for source counts, excluded coordinates, duplicate observations, and missing matches, and `load_issue` for excluded coordinate rows and chronology flags. Source record numbers are one-based CSV data records. Order, item, review, and deal timestamps preserve the timezone-free local values supplied in the CSVs. The source files in `project_description/data/` are retained as downloaded.
