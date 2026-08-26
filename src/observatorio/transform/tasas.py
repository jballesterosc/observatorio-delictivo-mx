"""Transformación de tasas: incidencia SESNSP ÷ denominadores CONAPO.

Metodología decidida en [ADR-002](../../../docs/decisiones/002-vintage-conapo.md):
un solo vintage de CONAPO para todo el histórico, tasas por 100,000
habitantes, grano **anual** por ahora (mensual queda pendiente: requeriría
elegir un método de interpolación mensual de la población, que ninguna de las
fuentes de referencia consultadas —elcri.men, ONC— documenta de forma
comparable; ver la ficha de esa investigación).

Una sola fuente de CONAPO basta para ambos niveles. ``municipal_indicadores``
trae ``POB_MIT_MUN`` (población municipal a mitad de año) *y* ``POB_MIT_ENT``
(población estatal a mitad de año, repetida por cada fila municipal de esa
entidad) — verificado que ``POB_MIT_ENT`` coincide, cifra exacta, con sumar
``estatal_poblacion_mitad_ano`` por entidad×año, así que no hace falta cargar
ese segundo archivo, mucho más grande, solo para el denominador estatal.

**Huecos de denominador reales, no fabricados.** SESNSP incluye códigos de
municipio que CONAPO no puede tener poblados: cubetas administrativas propias
de SESNSP sin geografía real ("No Especificado", "Otros Municipios") y
municipios de creación reciente que la proyección vigente de CONAPO aún no
incorpora (p. ej. Villa de Pozos, San Luis Potosí). Ninguno de los dos casos
recibe una tasa: se conserva el conteo crudo y se marca
``sin_denominador_motivo`` con la razón, nunca se inventa ni se hereda la
población de otro municipio.
"""

import json
from dataclasses import dataclass
from pathlib import Path

import polars as pl

from observatorio.ingestion import base as ingestion_base
from observatorio.transform import sesnsp as sesnsp_transform
from observatorio.validate import tasas as validacion

PROCESSED_ROOT = Path("data/processed")
TASAS_SOURCE = "tasas"
CONAPO_RESOURCE_DIR = "conapo/proyecciones_poblacion/municipal_indicadores"
POR_100_MIL = 100_000

# Cubetas administrativas de SESNSP sin geografía real: nunca tendrán
# denominador, sea cual sea el vintage de CONAPO.
SIN_GEOGRAFIA_REAL = {"No Especificado", "Otros Municipios"}

CONAPO_COLUMNS = ["CLAVE", "CLAVE_ENT", "ANO", "POB_MIT_MUN", "POB_MIT_ENT"]
CONAPO_SCHEMA: dict[str, pl.DataType] = {
    "CLAVE": pl.Int32,
    "CLAVE_ENT": pl.Int32,
    "ANO": pl.Int32,
    "POB_MIT_MUN": pl.Int64,
    "POB_MIT_ENT": pl.Int64,
}

CATEGORIA_COLS = ["bien_juridico", "tipo", "subtipo", "modalidad"]
MUNICIPAL_GROUP = [
    "entidad_clave", "entidad", "municipio_clave", "municipio", *CATEGORIA_COLS, "año",
]
ESTATAL_GROUP = ["entidad_clave", "entidad", *CATEGORIA_COLS, "año"]

MUNICIPAL_COLUMNS = [
    *MUNICIPAL_GROUP, "conteo", "poblacion", "tasa", "sin_denominador_motivo",
    "vintage_sesnsp", "vintage_conapo",
]
ESTATAL_COLUMNS = [*ESTATAL_GROUP, "conteo", "poblacion", "tasa", "vintage_sesnsp", "vintage_conapo"]


@dataclass
class TasasResult:
    vintage_sesnsp: str
    vintage_conapo: str
    municipal_path: Path
    municipal_rows: int
    estatal_path: Path
    estatal_rows: int
    checks: list[validacion.Check]
    advertencias: list[str]


def locate_conapo_vintage(raw_root: Path, vintage: str | None = None) -> tuple[Path, str]:
    """Ruta al CSV de ``municipal_indicadores`` y el vintage resuelto.

    Sin ``--conapo-vintage`` explícito, toma el más reciente snapshoteado —
    hoy es el único (2026-08-25, ver ADR-002): una revisión futura de CONAPO
    no lo reemplaza sola, alguien tiene que decidir ingerirla.
    """
    source_dir = raw_root / CONAPO_RESOURCE_DIR
    if vintage is not None:
        directory = source_dir / f"vintage={vintage}"
        if not directory.is_dir():
            raise FileNotFoundError(f"No existe {directory}")
    else:
        candidates = sorted(source_dir.glob("vintage=*"))
        if not candidates:
            raise FileNotFoundError(
                f"No hay vintages de CONAPO en {source_dir}; corre "
                "`observatorio ingest conapo --file <archivo>` primero (ver ADR-002)."
            )
        directory = candidates[-1]
    manifest = json.loads((directory / ingestion_base.MANIFEST_NAME).read_text(encoding="utf-8"))
    return directory / manifest["filename"], manifest["vintage"]


def read_poblacion(path: Path) -> pl.DataFrame:
    return pl.read_csv(path, columns=CONAPO_COLUMNS, schema_overrides=CONAPO_SCHEMA)


def poblacion_estatal(poblacion: pl.DataFrame) -> pl.DataFrame:
    """Un valor de ``POB_MIT_ENT`` por entidad×año (constancia verificada aparte)."""
    return poblacion.group_by(["CLAVE_ENT", "ANO"]).agg(pl.col("POB_MIT_ENT").first().alias("poblacion"))


def _annual_facts(facts: pl.DataFrame, group_cols: list[str]) -> pl.DataFrame:
    return (
        facts.with_columns(pl.col("fecha").dt.year().alias("año"))
        .group_by(group_cols)
        .agg(pl.col("conteo").sum())
    )


def compute_municipal(
    facts: pl.DataFrame, poblacion: pl.DataFrame, vintage_sesnsp: str, vintage_conapo: str
) -> pl.DataFrame:
    anual = _annual_facts(facts, MUNICIPAL_GROUP)
    unido = anual.join(
        poblacion.select(
            pl.col("CLAVE").alias("municipio_clave"),
            pl.col("ANO").alias("año"),
            pl.col("POB_MIT_MUN").alias("poblacion"),
        ),
        on=["municipio_clave", "año"],
        how="left",
    )
    return (
        unido.with_columns(
            tasa=pl.when(pl.col("poblacion").is_not_null())
            .then(pl.col("conteo") / pl.col("poblacion") * POR_100_MIL)
            .otherwise(None),
            sin_denominador_motivo=pl.when(pl.col("poblacion").is_not_null())
            .then(None)
            .when(pl.col("municipio").is_in(list(SIN_GEOGRAFIA_REAL)))
            .then(pl.lit("codigo_no_geografico"))
            .otherwise(pl.lit("municipio_sin_proyeccion_conapo")),
            vintage_sesnsp=pl.lit(vintage_sesnsp),
            vintage_conapo=pl.lit(vintage_conapo),
        )
        .select(MUNICIPAL_COLUMNS)
        .sort(["entidad_clave", "municipio_clave", *CATEGORIA_COLS, "año"])
    )


def compute_estatal(
    facts: pl.DataFrame, poblacion_ent: pl.DataFrame, vintage_sesnsp: str, vintage_conapo: str
) -> pl.DataFrame:
    anual = _annual_facts(facts, ESTATAL_GROUP)
    unido = anual.join(
        poblacion_ent.select(
            pl.col("CLAVE_ENT").alias("entidad_clave"), pl.col("ANO").alias("año"), "poblacion"
        ),
        on=["entidad_clave", "año"],
        how="left",
    )
    return (
        unido.with_columns(
            tasa=pl.when(pl.col("poblacion").is_not_null())
            .then(pl.col("conteo") / pl.col("poblacion") * POR_100_MIL)
            .otherwise(None),
            vintage_sesnsp=pl.lit(vintage_sesnsp),
            vintage_conapo=pl.lit(vintage_conapo),
        )
        .select(ESTATAL_COLUMNS)
        .sort(["entidad_clave", *CATEGORIA_COLS, "año"])
    )


def transform_tasas(
    vintage_sesnsp: str | None = None,
    vintage_conapo: str | None = None,
    raw_root: Path = ingestion_base.RAW_ROOT,
    processed_root: Path = PROCESSED_ROOT,
) -> TasasResult:
    sesnsp_dir = (
        processed_root / sesnsp_transform.SOURCE / f"vintage={vintage_sesnsp}"
        if vintage_sesnsp
        else None
    )
    if sesnsp_dir is None:
        candidatos = sorted((processed_root / sesnsp_transform.SOURCE).glob("vintage=*"))
        if not candidatos:
            raise FileNotFoundError(
                f"No hay vintages de SESNSP transformados en {processed_root / sesnsp_transform.SOURCE}; "
                "corre `observatorio transform sesnsp` primero."
            )
        sesnsp_dir = candidatos[-1]
    facts_path = sesnsp_dir / "incidencia_municipal.parquet"
    if not facts_path.is_file():
        raise FileNotFoundError(f"No existe {facts_path}")
    vintage_sesnsp = sesnsp_dir.name.split("=", 1)[1]
    facts = pl.read_parquet(facts_path)

    conapo_path, vintage_conapo = locate_conapo_vintage(raw_root, vintage_conapo)
    poblacion = read_poblacion(conapo_path)

    sesnsp_anios = set(facts["fecha"].dt.year().unique().to_list())
    conapo_anios = set(poblacion["ANO"].unique().to_list())
    checks = [
        validacion.check_cobertura_anios(sesnsp_anios, conapo_anios),
        validacion.check_poblacion_estatal_constante(poblacion),
    ]
    validacion.ensure_all_ok(checks)

    municipal = compute_municipal(facts, poblacion, vintage_sesnsp, vintage_conapo)
    estatal = compute_estatal(facts, poblacion_estatal(poblacion), vintage_sesnsp, vintage_conapo)

    advertencias: list[str] = []
    huecos = (
        municipal.filter(pl.col("sin_denominador_motivo").is_not_null())
        .select("municipio_clave", "municipio", "sin_denominador_motivo")
        .unique()
        .sort("municipio_clave")
    )
    for fila in huecos.to_dicts():
        advertencias.append(
            f"Sin denominador CONAPO ({fila['sin_denominador_motivo']}): "
            f"{fila['municipio']} ({fila['municipio_clave']}) — se conserva el "
            "conteo crudo, tasa=null."
        )

    out_dir = processed_root / TASAS_SOURCE / f"vintage={vintage_sesnsp}"
    out_dir.mkdir(parents=True, exist_ok=True)
    municipal_path = out_dir / "tasas_municipal.parquet"
    estatal_path = out_dir / "tasas_estatal.parquet"
    municipal.write_parquet(municipal_path)
    estatal.write_parquet(estatal_path)

    return TasasResult(
        vintage_sesnsp=vintage_sesnsp,
        vintage_conapo=vintage_conapo,
        municipal_path=municipal_path,
        municipal_rows=municipal.height,
        estatal_path=estatal_path,
        estatal_rows=estatal.height,
        checks=checks,
        advertencias=advertencias,
    )
