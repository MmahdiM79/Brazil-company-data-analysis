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

## Project presentation

Open [the HTML presentation](presentation/index.html) in a browser. Use the on-screen arrows, arrow keys, Page Up, or Page Down to change slides. The dashboard slide introduces the live Power BI demo.

The Pages workflow publishes only the presentation from `master`. It runs when the repository becomes public and on later presentation updates. Before changing visibility, merge the workflow into `master` and configure **Settings → Pages → Source → GitHub Actions** if the repository plan allows it. If the private repository cannot enable Pages, set the repository Actions secret `PAGES_SETUP_TOKEN` before making it public. Use a fine-grained token restricted to this repository with **Pages: write** and **Administration: write** that is valid at publication time. Once Pages is configured, later deployments use the workflow token.

[Presentation on GitHub Pages](https://mmahdiM79.github.io/Brazil-company-data-analysis/)
