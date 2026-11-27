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

- [Warehouse schema and design](docs/database/design.md) describes table grains, joins, cleaning, and how to query the warehouse.
- [Enrichment data collection](docs/database/enrichment.md) covers the official sources, snapshot reproduction, and matching rules.
