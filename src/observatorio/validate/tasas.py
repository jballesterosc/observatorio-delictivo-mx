"""Suite de validación de la transformación de tasas (ADR-002).

Dos invariantes, dos bugs distintos que atacan: ``cobertura_anios`` detecta un
vintage de CONAPO que ya no alcanza el rango de SESNSP (el escenario grave: le
faltaría denominador a *todos* los municipios de un año entero, no unos
pocos); ``poblacion_estatal_constante`` detecta que ``POB_MIT_ENT`` — repetido
por fila municipal en el archivo de CONAPO — de verdad sea el mismo valor
dentro de cada entidad×año antes de tomarlo como autoritativo para el
denominador estatal (ver ADR-002, punto 4).

Los huecos de denominador por municipio (código centinela de SESNSP tipo "No
Especificado", o municipio real que la proyección de CONAPO aún no incluye)
**no** son una falla de validación: son esperables, se conservan como
``sin_denominador_motivo`` fila por fila, nunca como un check que detenga la
transformación.
"""

from dataclasses import dataclass

import polars as pl


@dataclass
class Check:
    nombre: str
    ok: bool
    detalle: str


class ValidationError(RuntimeError):
    def __init__(self, checks: list[Check]):
        self.checks = checks
        fallas = [c for c in checks if not c.ok]
        super().__init__(
            "Validación fallida — la transformación se detuvo sin escribir salida: "
            + "; ".join(f"{c.nombre} ({c.detalle})" for c in fallas)
        )


def ensure_all_ok(checks: list[Check]) -> None:
    if any(not c.ok for c in checks):
        raise ValidationError(checks)


def check_cobertura_anios(sesnsp_anios: set[int], conapo_anios: set[int]) -> Check:
    faltantes = sorted(sesnsp_anios - conapo_anios)
    if faltantes:
        return Check(
            nombre="cobertura_anios",
            ok=False,
            detalle=(
                f"CONAPO no tiene proyección para el/los año(s) {faltantes}; revisa "
                "si el vintage de CONAPO cargado es el correcto (ADR-002) o si el "
                "rango de SESNSP se extendió más allá de lo que cubre la proyección."
            ),
        )
    return Check(
        nombre="cobertura_anios",
        ok=True,
        detalle=f"CONAPO cubre los {len(sesnsp_anios)} año(s) presentes en SESNSP.",
    )


def check_poblacion_estatal_constante(poblacion: pl.DataFrame) -> Check:
    inconsistentes = (
        poblacion.group_by(["CLAVE_ENT", "ANO"])
        .agg(pl.col("POB_MIT_ENT").n_unique().alias("n"))
        .filter(pl.col("n") > 1)
    )
    if not inconsistentes.is_empty():
        return Check(
            nombre="poblacion_estatal_constante",
            ok=False,
            detalle=(
                "POB_MIT_ENT no es constante dentro de entidad×año para "
                f"{inconsistentes.select('CLAVE_ENT', 'ANO').to_dicts()!r}; el "
                "archivo de CONAPO está corrupto o cambió de forma."
            ),
        )
    return Check(
        nombre="poblacion_estatal_constante",
        ok=True,
        detalle="POB_MIT_ENT es constante dentro de cada entidad×año.",
    )
