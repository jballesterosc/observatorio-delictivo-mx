"""CLI del Observatorio Delictivo MX."""

from pathlib import Path
from typing import Optional

import typer

from observatorio.ingestion import base as ingestion_base
from observatorio.ingestion import inegi_edr, sesnsp
from observatorio.transform import sesnsp as sesnsp_transform
from observatorio.validate.sesnsp import ValidationError

app = typer.Typer(help="Pipeline de datos del Observatorio Delictivo MX.")

ingest = typer.Typer(help="Descarga y snapshotea fuentes crudas.")
app.add_typer(ingest, name="ingest")

transform = typer.Typer(help="Transforma snapshots crudos a tablas procesadas.")
app.add_typer(transform, name="transform")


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
            "fresco de la página oficial) en lugar de descargar en automático. "
            "Es la única vía a cortes más nuevos que el espejo automatizable."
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


@ingest.command("inegi-edr")
def ingest_inegi_edr(
    desde: int = typer.Option(
        inegi_edr.DESDE_DEFAULT,
        "--desde",
        help="Primera edición (año estadístico) a ingerir en modo rango.",
    ),
    edicion: Optional[int] = typer.Option(
        None, "--edicion", help="Ingerir solo esta edición."
    ),
    file: Optional[Path] = typer.Option(
        None,
        "--file",
        exists=True,
        dir_okay=False,
        readable=True,
        help=(
            "Snapshotear un ZIP descargado manualmente (fallback documentado "
            "cuando el API interno de INEGI cambie)."
        ),
    ),
    raw_root: Path = typer.Option(
        ingestion_base.RAW_ROOT, "--raw-root", help="Raíz de los snapshots crudos."
    ),
) -> None:
    """Defunciones registradas INEGI (EDR), datos abiertos CSV por edición."""
    inegi_edr.ingest(desde=desde, edicion=edicion, manual_file=file, raw_root=raw_root)


@transform.command("sesnsp")
def transform_sesnsp(
    vintage: Optional[str] = typer.Option(
        None,
        "--vintage",
        help="Vintage a transformar (YYYY-MM-DD); por defecto el más reciente.",
    ),
    raw_root: Path = typer.Option(
        ingestion_base.RAW_ROOT, "--raw-root", help="Raíz de los snapshots crudos."
    ),
    processed_root: Path = typer.Option(
        sesnsp_transform.PROCESSED_ROOT,
        "--processed-root",
        help="Raíz de las tablas procesadas.",
    ),
) -> None:
    """Incidencia municipal: ancho → tabla de hechos larga, validada."""
    try:
        result = sesnsp_transform.transform_vintage(
            vintage=vintage, raw_root=raw_root, processed_root=processed_root
        )
    except ValidationError as error:
        for check in error.checks:
            color = typer.colors.GREEN if check.ok else typer.colors.RED
            marca = "✓" if check.ok else "✗"
            typer.secho(f"{marca} {check.nombre}: {check.detalle}", fg=color)
        typer.secho("Validación fallida: no se escribió ninguna salida.", fg=typer.colors.RED)
        raise typer.Exit(1)

    for check in result.checks:
        typer.secho(f"✓ {check.nombre}: {check.detalle}", fg=typer.colors.GREEN)
    typer.echo(f"Tabla de hechos: {result.facts_path} ({result.facts_rows:,} filas)")
    if result.harmonized_path is not None:
        typer.echo(f"Tabla armonizada: {result.harmonized_path}")
    else:
        typer.echo("Tabla armonizada: omitida (el crosswalk aún no tiene filas para sesnsp).")
    for advertencia in result.advertencias:
        typer.secho(f"Advertencia: {advertencia}", fg=typer.colors.YELLOW)


if __name__ == "__main__":
    app()
