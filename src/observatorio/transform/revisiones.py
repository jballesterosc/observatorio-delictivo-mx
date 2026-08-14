"""Revisiones: qué cambió el SESNSP entre dos vintages de la misma serie.

El SESNSP reexpresa su histórico completo en cada corte (ver
``docs/metodologia.md`` §7). Los tableros muestran la cifra vigente y pisan la
de ayer, así que la reexpresión es invisible. Este módulo la hace visible:
compara dos tablas de hechos ya procesadas y reporta celda por celda qué
cambió.

Decisiones de corrección:

- **Comparar, nunca corregir.** Una revisión es un hecho nuevo, no un arreglo
  de la tabla anterior. Ninguna tabla de hechos se toca.
- **Solo lee tablas procesadas**; no descarga nada ni consulta la red.
- **Tres clases separadas**: una celda que la fuente borra es un evento
  distinto de una celda que la fuente cambia, y de una que agrega. Sumarlas
  esconde justo lo que interesa.
- La llave de celda es ``municipio_clave × fecha × subtipo × modalidad``: el
  grano de la tabla de hechos, no una agregación.
"""

from dataclasses import dataclass
from pathlib import Path

import polars as pl

SOURCE = "sesnsp/incidencia_municipal"
PROCESSED_ROOT = Path("data/processed")
REVISIONS_SOURCE = "sesnsp/revisiones"
CELL_KEY = ["municipio_clave", "fecha", "subtipo", "modalidad"]
# Cuántas filas mostrar en los cortes del resumen impreso.
TOP_N = 5


@dataclass
class RevisionResult:
    desde: str
    hasta: str
    celdas_desde: int
    celdas_hasta: int
    sin_cambio: int
    cambiadas: int
    nuevas: int
    desaparecidas: int
    delta_total: int
    por_anio: pl.DataFrame
    por_entidad: pl.DataFrame
    revisions_path: Path
    revisions_rows: int


def locate_facts(
    vintage: str, processed_root: Path = PROCESSED_ROOT
) -> Path:
    """Ubica la tabla de hechos de un vintage ya transformado."""
    path = (
        processed_root / SOURCE / f"vintage={vintage}" / "incidencia_municipal.parquet"
    )
    if not path.exists():
        raise FileNotFoundError(
            f"No hay tabla de hechos para el vintage {vintage} en {path}. "
            f"Corre `observatorio transform sesnsp --vintage {vintage}` primero."
        )
    return path


def available_vintages(processed_root: Path = PROCESSED_ROOT) -> list[str]:
    """Vintages con tabla de hechos, en orden ascendente."""
    source_dir = processed_root / SOURCE
    if not source_dir.exists():
        return []
    found = []
    for directory in sorted(source_dir.glob("vintage=*")):
        if (directory / "incidencia_municipal.parquet").exists():
            found.append(directory.name.split("=", 1)[1])
    return found


def compare_lazy(desde: pl.LazyFrame, hasta: pl.LazyFrame) -> pl.LazyFrame:
    """Compara dos tablas de hechos y regresa una fila por celda revisada.

    Trabaja en modo lazy a propósito, y **no arrastra ``entidad`` por el join**.

    Medido sobre las tablas reales (30.7 M filas): incluir ``entidad`` en el
    join agota los 16 GB de RAM y tira la máquina a swap. El join externo tiene
    que materializar ~30 M filas antes de que el filtro pueda descartar el 99%
    que no cambió, y ``entidad`` es una cadena larga repetida en cada fila, dos
    veces (antes y después). El nombre de la entidad es función de
    ``municipio_clave``, así que sale del join y se vuelve a pegar al final,
    desde una tabla de ~2,500 filas.

    Regresa solo las celdas que cambiaron: las iguales se cuentan en el
    resumen pero no se materializan, porque son el 99% y no aportan nada al
    archivo de salida.

    ``clase`` distingue los tres eventos:

    - ``cambiada``   — la celda existe en ambos vintages con conteo distinto.
    - ``nueva``      — la celda solo existe en el vintage nuevo.
    - ``desaparecida`` — la celda solo existe en el vintage viejo.
    """
    izq = desde.select([*CELL_KEY, "conteo"]).rename({"conteo": "conteo_antes"})
    der = hasta.select([*CELL_KEY, "conteo"]).rename({"conteo": "conteo_despues"})
    # Diccionario municipio → entidad, construido de ambos vintages: un
    # municipio que desaparece en el nuevo conserva su nombre de entidad.
    entidades = (
        pl.concat(
            [
                hasta.select(["municipio_clave", "entidad"]),
                desde.select(["municipio_clave", "entidad"]),
            ]
        )
        .unique(subset=["municipio_clave"], keep="first")
    )
    unido = izq.join(der, on=CELL_KEY, how="full", coalesce=True)

    clase = (
        pl.when(pl.col("conteo_antes").is_null())
        .then(pl.lit("nueva"))
        .when(pl.col("conteo_despues").is_null())
        .then(pl.lit("desaparecida"))
        .otherwise(pl.lit("cambiada"))
        .alias("clase")
    )
    # Una celda ausente cuenta como 0 solo para medir la magnitud del cambio.
    # El conteo original se conserva nulo: "no existía" y "existía en cero" son
    # afirmaciones distintas y la tabla no debe confundirlas.
    delta = (
        pl.col("conteo_despues").fill_null(0) - pl.col("conteo_antes").fill_null(0)
    ).alias("delta")

    return (
        unido.with_columns([clase, delta])
        .filter(
            pl.col("conteo_antes").is_null()
            | pl.col("conteo_despues").is_null()
            | (pl.col("conteo_antes") != pl.col("conteo_despues"))
        )
        # El nombre de entidad se pega hasta aquí, cuando quedan solo las
        # celdas revisadas: unos miles de filas en vez de 30 millones.
        .join(entidades, on="municipio_clave", how="left")
        .select(
            [
                *CELL_KEY,
                "entidad",
                "clase",
                "conteo_antes",
                "conteo_despues",
                "delta",
            ]
        )
        .sort(CELL_KEY)
    )


def compare(desde: pl.DataFrame, hasta: pl.DataFrame) -> pl.DataFrame:
    """Envoltura eager de :func:`compare_lazy`, para tablas ya en memoria."""
    return compare_lazy(desde.lazy(), hasta.lazy()).collect()


def _resumen_por(revisiones: pl.DataFrame, columna: pl.Expr, nombre: str) -> pl.DataFrame:
    if revisiones.height == 0:
        return pl.DataFrame(schema={nombre: pl.Int32, "celdas": pl.UInt32, "delta": pl.Int64})
    return (
        revisiones.with_columns(columna.alias(nombre))
        .group_by(nombre)
        .agg([pl.len().alias("celdas"), pl.col("delta").sum().alias("delta")])
        .sort("delta", descending=True)
    )


def diff_vintages(
    desde: str,
    hasta: str,
    processed_root: Path = PROCESSED_ROOT,
) -> RevisionResult:
    """Compara dos vintages y escribe la tabla de revisiones."""
    if desde == hasta:
        raise ValueError(
            f"Los dos vintages son el mismo ({desde}); no hay nada que comparar."
        )

    path_desde = locate_facts(desde, processed_root)
    path_hasta = locate_facts(hasta, processed_root)
    # `pl.len()` sobre un scan lee los metadatos del parquet, no las filas.
    filas_desde = pl.scan_parquet(path_desde).select(pl.len()).collect().item()
    filas_hasta = pl.scan_parquet(path_hasta).select(pl.len()).collect().item()
    # Motor streaming: el join externo no cabe en memoria a escala real.
    revisiones = compare_lazy(
        pl.scan_parquet(path_desde), pl.scan_parquet(path_hasta)
    ).collect(engine="streaming")

    conteos = dict(
        revisiones.group_by("clase").agg(pl.len().alias("n")).iter_rows()
    )
    cambiadas = conteos.get("cambiada", 0)
    nuevas = conteos.get("nueva", 0)
    desaparecidas = conteos.get("desaparecida", 0)

    out_dir = processed_root / REVISIONS_SOURCE / f"de={desde}_a={hasta}"
    out_dir.mkdir(parents=True, exist_ok=True)
    revisions_path = out_dir / "revisiones.parquet"
    revisiones.write_parquet(revisions_path)

    return RevisionResult(
        desde=desde,
        hasta=hasta,
        celdas_desde=filas_desde,
        celdas_hasta=filas_hasta,
        sin_cambio=filas_desde - cambiadas - desaparecidas,
        cambiadas=cambiadas,
        nuevas=nuevas,
        desaparecidas=desaparecidas,
        delta_total=int(revisiones["delta"].sum() or 0),
        por_anio=_resumen_por(revisiones, pl.col("fecha").dt.year(), "anio"),
        por_entidad=_resumen_por(revisiones, pl.col("entidad"), "entidad"),
        revisions_path=revisions_path,
        revisions_rows=revisiones.height,
    )
