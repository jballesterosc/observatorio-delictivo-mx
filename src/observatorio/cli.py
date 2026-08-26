"""CLI del Observatorio Delictivo MX."""

from pathlib import Path
from typing import Optional

import typer

from observatorio.ingestion import base as ingestion_base
from observatorio.ingestion import conapo, inegi_edr, sesnsp
from observatorio.transform import revisiones as revisiones_mod
from observatorio.transform import sesnsp as sesnsp_transform
from observatorio.transform import tasas as tasas_transform
from observatorio.validate import tasas as tasas_validate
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
    url: Optional[str] = typer.Option(
        None,
        "--url",
        help=(
            "Con --file: de dónde salió el archivo. Queda en el manifiesto "
            "marcado como declarado por el operador, no como descarga "
            "verificada. Sin esto, un vintage manual pierde su origen."
        ),
    ),
    raw_root: Path = typer.Option(
        ingestion_base.RAW_ROOT,
        "--raw-root",
        help="Raíz de los snapshots crudos.",
    ),
) -> None:
    """Incidencia delictiva municipal (nueva metodología)."""
    if url is not None and file is None:
        typer.secho(
            "--url solo aplica junto con --file: describe el origen de un "
            "archivo tomado a mano. Las descargas automáticas registran su "
            "URL solas.",
            fg=typer.colors.RED,
        )
        raise typer.Exit(1)
    sesnsp.ingest(manual_file=file, raw_root=raw_root, source_url=url)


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


@ingest.command("conapo")
def ingest_conapo(
    file: Path = typer.Option(
        ...,
        "--file",
        exists=True,
        dir_okay=False,
        readable=True,
        help=(
            "Archivo descargado a mano desde el catálogo CONAPO en "
            "datos.gob.mx. Sin vía automática: el sitio corre un WAF de "
            "Akamai que bloquea a cualquier cliente sin User-Agent de "
            "navegador (verificado 2026-08-25), y este proyecto no "
            "automatiza rodeos de controles anti-bot — ver el docstring de "
            "observatorio.ingestion.conapo."
        ),
    ),
    resource: Optional[str] = typer.Option(
        None,
        "--resource",
        help=(
            "A qué recurso corresponde el archivo "
            f"({sorted(conapo.RESOURCES)}). Si el nombre lo delata "
            "(p. ej. contiene 'pobproy_quinq1') se infiere solo."
        ),
    ),
    url: Optional[str] = typer.Option(
        None,
        "--url",
        help=(
            "De dónde salió el archivo. Queda en el manifiesto marcado "
            "como declarado por el operador, no como descarga verificada."
        ),
    ),
    raw_root: Path = typer.Option(
        ingestion_base.RAW_ROOT,
        "--raw-root",
        help="Raíz de los snapshots crudos.",
    ),
) -> None:
    """Proyecciones de población CONAPO: denominadores municipales y estatales."""
    conapo.ingest(manual_file=file, resource=resource, raw_root=raw_root, source_url=url)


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


@transform.command("tasas")
def transform_tasas_cmd(
    vintage: Optional[str] = typer.Option(
        None,
        "--vintage",
        help="Vintage de SESNSP ya transformado a usar (YYYY-MM-DD); por defecto el más reciente.",
    ),
    conapo_vintage: Optional[str] = typer.Option(
        None,
        "--conapo-vintage",
        help=(
            "Vintage de CONAPO a usar como denominador (YYYY-MM-DD); por defecto "
            "el más reciente snapshoteado. Ver ADR-002: cambiarlo es una decisión "
            "deliberada, no algo que deba pasar solo."
        ),
    ),
    raw_root: Path = typer.Option(
        ingestion_base.RAW_ROOT, "--raw-root", help="Raíz de los snapshots crudos."
    ),
    processed_root: Path = typer.Option(
        tasas_transform.PROCESSED_ROOT,
        "--processed-root",
        help="Raíz de las tablas procesadas.",
    ),
) -> None:
    """Tasas por 100,000 habitantes: incidencia SESNSP ÷ denominadores CONAPO."""
    try:
        result = tasas_transform.transform_tasas(
            vintage_sesnsp=vintage,
            vintage_conapo=conapo_vintage,
            raw_root=raw_root,
            processed_root=processed_root,
        )
    except tasas_validate.ValidationError as error:
        for check in error.checks:
            color = typer.colors.GREEN if check.ok else typer.colors.RED
            marca = "✓" if check.ok else "✗"
            typer.secho(f"{marca} {check.nombre}: {check.detalle}", fg=color)
        typer.secho("Validación fallida: no se escribió ninguna salida.", fg=typer.colors.RED)
        raise typer.Exit(1)

    for check in result.checks:
        typer.secho(f"✓ {check.nombre}: {check.detalle}", fg=typer.colors.GREEN)
    typer.echo(
        f"SESNSP vintage={result.vintage_sesnsp} ÷ CONAPO vintage={result.vintage_conapo}"
    )
    typer.echo(f"Tasas municipales: {result.municipal_path} ({result.municipal_rows:,} filas)")
    typer.echo(f"Tasas estatales:   {result.estatal_path} ({result.estatal_rows:,} filas)")
    for advertencia in result.advertencias:
        typer.secho(f"Advertencia: {advertencia}", fg=typer.colors.YELLOW)


diff = typer.Typer(help="Compara vintages: qué reexpresó la fuente entre cortes.")
app.add_typer(diff, name="diff")


def _pct(parte: int, total: int) -> str:
    """Porcentaje que no redondea a 100% cuando sí hubo cambios.

    Las reexpresiones son una fracción diminuta del total (109 celdas en 30.7 M
    = 0.0004%). Con un decimal, "sin cambio" imprime 100.0% y el lector
    concluye lo contrario de lo que pasó.
    """
    if not total:
        return "n/a"
    pct = 100.0 * parte / total
    if parte != total and pct >= 99.95:
        return f"{pct:.4f}%"
    return f"{pct:.1f}%"


@diff.command("sesnsp")
def diff_sesnsp(
    desde: Optional[str] = typer.Option(
        None, "--desde", help="Vintage base (YYYY-MM-DD); por defecto el penúltimo."
    ),
    hasta: Optional[str] = typer.Option(
        None, "--hasta", help="Vintage nuevo (YYYY-MM-DD); por defecto el más reciente."
    ),
    processed_root: Path = typer.Option(
        revisiones_mod.PROCESSED_ROOT,
        "--processed-root",
        help="Raíz de las tablas procesadas.",
    ),
) -> None:
    """Incidencia municipal: qué cambió entre dos vintages ya transformados."""
    disponibles = revisiones_mod.available_vintages(processed_root)
    if desde is None or hasta is None:
        if len(disponibles) < 2:
            typer.secho(
                f"Se necesitan dos vintages transformados y hay {len(disponibles)}"
                f"{' (' + ', '.join(disponibles) + ')' if disponibles else ''}.\n"
                "Captura un corte fresco con `observatorio ingest sesnsp --file "
                "<archivo>` y transfórmalo. Un vintage no capturado no se puede "
                "reconstruir después.",
                fg=typer.colors.YELLOW,
            )
            raise typer.Exit(1)
        hasta = hasta or disponibles[-1]
        desde = desde or disponibles[-2]

    try:
        r = revisiones_mod.diff_vintages(desde, hasta, processed_root=processed_root)
    except (FileNotFoundError, ValueError) as error:
        typer.secho(str(error), fg=typer.colors.RED)
        raise typer.Exit(1)

    typer.echo(f"Revisiones del SESNSP: {r.desde} → {r.hasta}\n")
    typer.echo(f"Celdas en el vintage base:  {r.celdas_desde:>12,}")
    typer.echo(f"Celdas en el vintage nuevo: {r.celdas_hasta:>12,}")
    typer.echo(
        f"Sin cambio:                 {r.sin_cambio:>12,}  "
        f"({_pct(r.sin_cambio, r.celdas_desde)})"
    )
    typer.secho(f"Cambiadas:                  {r.cambiadas:>12,}", fg=typer.colors.YELLOW)
    typer.secho(f"Nuevas:                     {r.nuevas:>12,}", fg=typer.colors.YELLOW)
    typer.secho(
        f"Desaparecidas:              {r.desaparecidas:>12,}", fg=typer.colors.YELLOW
    )
    typer.echo(f"\nCambio neto en el total:    {r.delta_total:>+12,} hechos")

    if r.por_anio.height:
        typer.echo("\nAños más reexpresados:")
        for fila in r.por_anio.head(revisiones_mod.TOP_N).to_dicts():
            typer.echo(
                f"  {fila['anio']}  {fila['delta']:>+8,}  ({fila['celdas']:,} celdas)"
            )
    if r.por_entidad.height:
        typer.echo("\nEntidades más reexpresadas:")
        for fila in r.por_entidad.head(revisiones_mod.TOP_N).to_dicts():
            typer.echo(
                f"  {fila['entidad']:<24} {fila['delta']:>+8,}  "
                f"({fila['celdas']:,} celdas)"
            )

    typer.echo(f"\nTabla de revisiones: {r.revisions_path} ({r.revisions_rows:,} filas)")
    if r.revisions_rows == 0:
        typer.echo("La fuente no reexpresó nada entre estos dos vintages.")


if __name__ == "__main__":
    app()
