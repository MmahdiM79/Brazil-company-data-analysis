UV ?= uv

.PHONY: help setup

help:
	@printf '%s\n' \
		'  make help   Show available commands (default)' \
		'  make setup  Create the environment and install locked dependencies'

setup:
	"$(UV)" sync --locked
