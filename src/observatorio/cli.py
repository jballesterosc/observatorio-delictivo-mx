"""CLI del Observatorio Delictivo MX."""

from pathlib import Path
from typing import Optional

import typer

from observatorio.ingestion import base as ingestion_base
from observatorio.ingestion import sesnsp

app = typer.Typer(help="Pipeline de datos del Observatorio Delictivo MX.")

ingest = typer.Typer(help="Descarga y snapshotea fuentes crudas.")
app.add_typer(ingest, name="ingest")


@ingest.command("sesnsp")
def ingest_sesnsp(
    file: Optional[Path] = typer.Option(
        None,
        "--file",
        exists=True,
        dir_okay=False,
        readable=True,
        help=(
            "Snapshotear un archivo descargado manualmente (p. ej. un corte "
            "fresco de la página oficial) en lugar de descargar vía CKAN."
        ),
    ),
    raw_root: Path = typer.Option(
        ingestion_base.RAW_ROOT,
        "--raw-root",
        help="Raíz de los snapshots crudos.",
    ),
) -> None:
    """Incidencia delictiva municipal (nueva metodología)."""
    sesnsp.ingest(manual_file=file, raw_root=raw_root)


if __name__ == "__main__":
    app()
