.PHONY: setup ingest-sesnsp transform reproduce test

setup:
	uv sync

ingest-sesnsp:
	uv run observatorio ingest sesnsp

transform:
	uv run observatorio transform sesnsp

reproduce:
	@echo "Pendiente: se habilita con el primer reporte publicado (Fase 4)." && exit 1

test:
	uv run pytest
