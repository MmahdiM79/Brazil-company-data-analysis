UV ?= uv

.PHONY: help setup fetch-enrichment build-db check-db

help:
	@printf '%s\n' \
		'  make help              Show available commands (default)' \
		'  make setup             Create the environment and install locked dependencies' \
		'  make fetch-enrichment  Refresh the IBGE municipality snapshot' \
		'  make build-db          Clean and load the data into database/olist.sqlite' \
		'  make check-db          Validate the database against the source files'

setup:
	"$(UV)" sync --locked

fetch-enrichment:
	"$(UV)" run --locked python database/fetch_enrichment.py

build-db:
	"$(UV)" run --locked python database/build_database.py build

check-db:
	"$(UV)" run --locked python database/build_database.py check
