"""Armonización de categorías vía crosswalk, unida al nivel declarado.

Regla central: **agregar antes de unir**. Un mapeo declarado a nivel ``tipo``
agrega primero la tabla de hechos sobre subtipo/modalidad y une después, de
modo que un mapeo grueso jamás se multiplica ni duplica contra filas de grano
fino. La armonización es una tabla derivada aparte; nunca muta la tabla de
hechos, y ``confianza`` viaja como columna hasta la capa de servicio.
"""

from dataclasses import dataclass
from pathlib import Path

import polars as pl

NIVELES = ["bien_juridico", "tipo", "subtipo", "modalidad"]
GROUP_COLS = [
    "entidad_clave", "entidad", "municipio_clave", "municipio",
    "fecha", "data_cut", "vintage",
]
HARMONIZED_COLUMNS = [
    "entidad_clave", "entidad", "municipio_clave", "municipio", "fecha",
    "categoria_armonizada", "conteo", "confianza", "nivel_union",
    "crosswalk_version", "data_cut", "vintage",
]


class CrosswalkError(RuntimeError):
    """El crosswalk tiene entradas inválidas; corregir el CSV antes de transformar."""


@dataclass
class HarmonizeResult:
    table: pl.DataFrame
    advertencias: list[str]


def load_crosswalk(path: Path) -> pl.DataFrame | None:
    if not path.is_file():
        return None
    return pl.read_csv(path, schema_overrides={"version": pl.String})


def harmonize(facts: pl.DataFrame, crosswalk: pl.DataFrame) -> HarmonizeResult | None:
    """Deriva la tabla armonizada; ``None`` si el crosswalk no tiene filas SESNSP."""
    cw = crosswalk.filter(pl.col("fuente") == "sesnsp")
    if cw.is_empty():
        return None

    invalidos = cw.filter(~pl.col("nivel_union").is_in(NIVELES))
    if not invalidos.is_empty():
        raise CrosswalkError(
            f"nivel_union inválido en el crosswalk: {invalidos['nivel_union'].to_list()!r}; "
            f"los válidos son {NIVELES}."
        )
    duplicados = (
        cw.group_by(["nivel_union", "categoria_fuente"]).len().filter(pl.col("len") > 1)
    )
    if not duplicados.is_empty():
        raise CrosswalkError(
            "Mapeos duplicados (mismo nivel_union y categoria_fuente): "
            f"{duplicados.select('nivel_union', 'categoria_fuente').to_dicts()!r}"
        )

    piezas: list[pl.DataFrame] = []
    advertencias: list[str] = []
    for nivel in NIVELES:
        mapeos = cw.filter(pl.col("nivel_union") == nivel)
        if mapeos.is_empty():
            continue
        agregado = facts.group_by(GROUP_COLS + [nivel]).agg(pl.col("conteo").sum())
        unido = agregado.join(
            mapeos.select("categoria_fuente", "categoria_armonizada", "confianza", "version"),
            left_on=nivel,
            right_on="categoria_fuente",
            how="inner",
        )
        sin_datos = (
            mapeos.join(
                facts.select(pl.col(nivel).alias("categoria_fuente")).unique(),
                on="categoria_fuente",
                how="anti",
            )["categoria_fuente"].to_list()
        )
        for categoria in sin_datos:
            advertencias.append(
                f"El mapeo a nivel {nivel} de '{categoria}' no encontró filas en este vintage."
            )
        piezas.append(
            unido.select(
                *GROUP_COLS,
                pl.col("categoria_armonizada"),
                pl.col("conteo"),
                pl.col("confianza"),
                pl.lit(nivel).alias("nivel_union"),
                pl.col("version").alias("crosswalk_version"),
            )
        )

    table = (
        pl.concat(piezas)
        .select(HARMONIZED_COLUMNS)
        .sort(["entidad_clave", "municipio_clave", "categoria_armonizada", "fecha"])
    )
    return HarmonizeResult(table=table, advertencias=advertencias)
