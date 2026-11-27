UV ?= uv

.PHONY: help setup fetch-enrichment build-db check-db lint format-check format test

help:
	@printf '%s\n' \
		'  make help              Show available commands (default)' \
		'  make setup             Create the environment and install locked dependencies' \
		'  make fetch-enrichment  Refresh the IBGE municipality snapshot' \
		'  make build-db          Clean and load the data into database/olist.sqlite' \
		'  make check-db          Validate the database against the source files' \
		'  make lint              Check Python code with Ruff' \
		'  make format-check      Check Python formatting with Ruff' \
		'  make format            Format Python code with Ruff' \
		'  make test              Run the warehouse unit tests'

setup:
	"$(UV)" sync --locked

fetch-enrichment:
	"$(UV)" run --locked python database/fetch_enrichment.py

build-db:
	"$(UV)" run --locked python database/build_database.py build

check-db:
	"$(UV)" run --locked python database/build_database.py check

lint:
	"$(UV)" run --locked ruff check database

format-check:
	"$(UV)" run --locked ruff format --check database

format:
	"$(UV)" run --locked ruff format database

test:
	"$(UV)" run --locked python -m unittest discover -s database/tests -v
