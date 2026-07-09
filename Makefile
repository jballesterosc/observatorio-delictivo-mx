.PHONY: setup ingest-sesnsp transform reproduce test

setup:
	uv sync

ingest-sesnsp:
	uv run observatorio ingest sesnsp

transform:
	@echo "Pendiente: capa de transformación (Fase 2)." && exit 1

reproduce:
	@echo "Pendiente: se habilita con el primer reporte publicado (Fase 4)." && exit 1

test:
	uv run pytest
