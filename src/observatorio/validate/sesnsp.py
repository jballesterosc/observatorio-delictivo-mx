"""Suite de validación de la transformación SESNSP.

Cada invariante ataca un bug distinto. En particular, conservación de totales
y conservación de filas se complementan y no son redundantes: un 0 legítimo no
aporta nada a la suma pero SÍ debe producir una fila de hechos, y un null
descartado tampoco aporta a la suma — así que el check de totales pasa tanto
si se conservaron las filas correctas como si no. El conteo de filas contra
las celdas no nulas del archivo ancho es lo que verifica el manejo 0-vs-null;
el de totales es lo que detecta corrupción de valores.
"""

from dataclasses import dataclass
from pathlib import Path

import polars as pl


@dataclass
class Check:
    nombre: str
    ok: bool
    detalle: str


_ANOMALY_MATCH_COLS = [
    "anio", "mes", "municipio_clave",
    "bien_juridico", "tipo", "subtipo", "modalidad",
]


def load_known_anomalies(path: Path) -> pl.DataFrame | None:
    if not path.is_file():
        return None
    return pl.read_csv(path, schema_overrides={"version": pl.String})


def match_known_negatives(
    facts: pl.DataFrame, known_anomalies: pl.DataFrame | None
) -> tuple[pl.DataFrame, pl.DataFrame]:
    """Separa los conteos negativos en (conocidos, nuevos).

    Un negativo es *conocido* solo si la lista de anomalías registra esa celda
    exacta con ese mismo ``valor_observado``: si la celda cambió (p. ej. de -1
    a -2), vuelve a contar como anomalía nueva.
    """
    negativos = facts.filter(pl.col("conteo") < 0).with_columns(
        anio=pl.col("fecha").dt.year().cast(pl.Int64),
        mes=pl.col("fecha").dt.month().cast(pl.Int64),
        municipio_clave=pl.col("municipio_clave").cast(pl.Int64),
    )
    if negativos.is_empty() or known_anomalies is None:
        return negativos.clear(), negativos

    permitidos = known_anomalies.filter(pl.col("fuente") == "sesnsp").select(
        _ANOMALY_MATCH_COLS + ["valor_observado", "data_cut_observado"]
    )
    con_permiso = negativos.join(permitidos, on=_ANOMALY_MATCH_COLS, how="left")
    conocidos = con_permiso.filter(pl.col("conteo") == pl.col("valor_observado"))
    nuevos = con_permiso.filter(
        pl.col("valor_observado").is_null() | (pl.col("conteo") != pl.col("valor_observado"))
    ).drop("valor_observado", "data_cut_observado")
    return conocidos, nuevos


class ValidationError(RuntimeError):
    def __init__(self, checks: list[Check]):
        self.checks = checks
        fallas = [c for c in checks if not c.ok]
        super().__init__(
            "Validación fallida — la transformación se detuvo sin escribir salida: "
            + "; ".join(f"{c.nombre} ({c.detalle})" for c in fallas)
        )


def run_checks(
    wide: pl.DataFrame,
    long_nulls: pl.DataFrame,
    facts: pl.DataFrame,
    data_cut: str,
    month_cols: list[str],
    known_anomalies: pl.DataFrame | None = None,
) -> list[Check]:
    cut_year, cut_month = (int(p) for p in data_cut.split("-"))
    checks: list[Check] = []

    # Años dentro del rango de la nueva metodología y nunca después del corte
    y_min, y_max = wide["Año"].min(), wide["Año"].max()
    checks.append(
        Check(
            "años vs corte",
            y_min >= 2015 and y_max <= cut_year,
            f"años {y_min}–{y_max}, corte {data_cut}",
        )
    )

    # Política 0-vs-null: pobladas hasta el corte, vacías después — en ambas
    # direcciones, porque cada violación significa que SESNSP cambió la
    # semántica del archivo.
    despues_del_corte = (pl.col("Año") == cut_year) & (pl.col("mes") > cut_month)
    nulas_requeridas = long_nulls.filter(pl.col("conteo").is_null() & ~despues_del_corte).height
    pobladas_prohibidas = long_nulls.filter(
        pl.col("conteo").is_not_null() & despues_del_corte
    ).height
    checks.append(
        Check(
            "política 0-vs-null",
            nulas_requeridas == 0 and pobladas_prohibidas == 0,
            f"{nulas_requeridas} celdas nulas antes del corte, "
            f"{pobladas_prohibidas} pobladas después del corte",
        )
    )

    # Conservación de totales por año (detecta corrupción de valores)
    totales_ancho = wide.group_by("Año").agg(
        total_ancho=pl.sum_horizontal([pl.col(m).sum() for m in month_cols])
    )
    totales_largo = facts.group_by(pl.col("fecha").dt.year().alias("Año")).agg(
        total_largo=pl.col("conteo").sum()
    )
    totales = (
        totales_ancho.join(totales_largo, on="Año", how="full", coalesce=True)
        .fill_null(0)
        .sort("Año")
    )
    anios_total_mal = totales.filter(pl.col("total_ancho") != pl.col("total_largo"))
    checks.append(
        Check(
            "conservación de totales",
            anios_total_mal.is_empty(),
            (
                f"{totales.height} años, total ancho {int(totales['total_ancho'].sum()):,} "
                f"== largo {int(totales['total_largo'].sum()):,}"
                if anios_total_mal.is_empty()
                else f"años con discrepancia: {anios_total_mal['Año'].to_list()}"
            ),
        )
    )

    # Conservación de filas por año: filas de hechos == celdas no nulas del
    # ancho (detecta bugs en el descarte de null / conservación de ceros)
    celdas_ancho = wide.group_by("Año").agg(
        celdas=pl.sum_horizontal([pl.col(m).is_not_null().sum() for m in month_cols])
    )
    filas_largo = facts.group_by(pl.col("fecha").dt.year().alias("Año")).agg(
        filas=pl.len()
    )
    filas = (
        celdas_ancho.join(filas_largo, on="Año", how="full", coalesce=True)
        .fill_null(0)
        .sort("Año")
    )
    anios_filas_mal = filas.filter(pl.col("celdas") != pl.col("filas"))
    checks.append(
        Check(
            "conservación de filas",
            anios_filas_mal.is_empty(),
            (
                f"{filas.height} años, {int(filas['celdas'].sum()):,} celdas no nulas "
                f"== {int(filas['filas'].sum()):,} filas de hechos"
                if anios_filas_mal.is_empty()
                else f"años con discrepancia: {anios_filas_mal['Año'].to_list()}"
            ),
        )
    )

    # Claves geográficas coherentes (clave INEGI: entidad*1000 + municipio)
    ent_mal = wide.filter(~pl.col("Clave_Ent").is_between(1, 32)).height
    mun_mal = wide.filter(pl.col("Cve. Municipio") // 1000 != pl.col("Clave_Ent")).height
    checks.append(
        Check(
            "claves geográficas",
            ent_mal == 0 and mun_mal == 0,
            f"{ent_mal} entidades fuera de 1–32, {mun_mal} municipios incoherentes",
        )
    )

    # Conteos no negativos, salvo anomalías registradas en la lista curada.
    # Los negativos conocidos pasan (con advertencia visible aguas arriba);
    # cualquier negativo nuevo detiene la transformación: esa alarma se queda.
    conocidos, nuevos = match_known_negatives(facts, known_anomalies)
    checks.append(
        Check(
            "conteos no negativos",
            nuevos.is_empty(),
            f"{conocidos.height} negativos conocidos permitidos "
            f"(crosswalks/anomalias_conocidas.csv), {nuevos.height} nuevos",
        )
    )

    return checks


def ensure_all_ok(checks: list[Check]) -> None:
    if any(not c.ok for c in checks):
        raise ValidationError(checks)
