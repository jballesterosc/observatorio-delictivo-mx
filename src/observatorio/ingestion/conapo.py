"""Ingesta CONAPO — proyecciones de población, denominadores municipales y
estatales.

**Solo ingesta manual.** El dataset ``proyecciones-de-poblacion`` del CKAN de
datos.gob.mx (mismo catálogo que resuelve al SESNSP) parecía una vía
automatizable: ``package_show`` entrega la URL directa y estable de cada
recurso, sin necesidad de sondeo de respaldo. Verificado en vivo 2026-08-25
que **no lo es**: ``www.datos.gob.mx`` corre un WAF de Akamai que responde 403
("Access Denied") a cualquier cliente que no se identifique como navegador —
un User-Agent honesto (el de este proyecto, ``curl``, ``python-requests``)
recibe 403; solo un User-Agent de navegador falsificado recibe 200. Este
proyecto no automatiza el rodeo de ningún control anti-bot (mismo principio
que la página oficial del SESNSP, ver ``docs/fuentes/sesnsp.md``), así que no
hay vía automática: cada corrida requiere ``--file``.

Alcance: solo los 4 recursos que sirven de denominador para tasas (municipal
+ estatal), no los 11 del dataset completo (migración, fecundidad, esperanza
de vida quedan fuera por ahora — ver ``docs/fuentes/conapo.md``).

Trampa real al buscar estos recursos a mano en el catálogo, verificada
2026-08-24: la etiqueta ``name`` de un recurso CKAN no es confiable. El
recurso rotulado "Indicadores demográficos para los municipios de México" en
realidad sirve ``pobproy_ggrupos.csv`` — grupos de edad amplios (0-11/12-
29/30-59/60+), no indicadores. Los indicadores de verdad (edad mediana,
índice de envejecimiento, razones de dependencia) están en el recurso
rotulado "Proyecciones de población, indicadores demográficos", que sirve
``pobproy_inddemo.csv``. Por eso ``--resource`` importa: al bajar el archivo
a mano, verifica el nombre real en la URL de descarga, no la etiqueta que
muestra la página.
"""

from datetime import date
from pathlib import Path

import typer

from observatorio.ingestion import base

SOURCE_BASE = "conapo/proyecciones_poblacion"

# clave interna -> patrón que debe aparecer en el nombre de archivo (URL),
# NO en la etiqueta `name` del recurso CKAN (ver trampa arriba).
RESOURCES: dict[str, str] = {
    "municipal_quinquenal": "pobproy_quinq1",
    "municipal_grupos_amplios": "pobproy_ggrupos",
    "municipal_indicadores": "pobproy_inddemo",
    "estatal_poblacion_mitad_ano": "00_Pob_Mitad_1950_2070",
}


def _resource_key_from_filename(filename: str) -> str | None:
    for key, pattern in RESOURCES.items():
        if pattern in filename:
            return key
    return None


def _snapshot_resource(
    key: str,
    staged: Path,
    filename: str,
    manifest_fields: dict,
    raw_root: Path,
    vintage: date,
) -> base.Snapshot:
    source = f"{SOURCE_BASE}/{key}"
    encoding = base.detect_text_encoding(staged)
    manifest_fields = {
        "resource_key": key,
        "encoding_detected": encoding,
        **manifest_fields,
    }
    snapshot = base.write_snapshot(
        source, staged, filename, manifest_fields, raw_root=raw_root, vintage=vintage, move=False
    )
    estado = "ya existía (bytes idénticos)" if snapshot.already_existed else "creado"
    typer.echo(f"{key}: snapshot {estado} en {snapshot.directory}")
    return snapshot


def ingest(
    manual_file: Path,
    resource: str | None = None,
    raw_root: Path = base.RAW_ROOT,
    source_url: str | None = None,
    today: date | None = None,
) -> list[base.Snapshot]:
    """Snapshotea un archivo de CONAPO descargado a mano.

    No hay vía automática (ver docstring del módulo). Cada corrida captura un
    recurso bajo el vintage del día; una revisión futura de CONAPO produce un
    vintage nuevo con bytes distintos, comparable igual que los vintages del
    SESNSP.
    """
    today = today or date.today()
    raw_root.mkdir(parents=True, exist_ok=True)

    key = resource or _resource_key_from_filename(manual_file.name)
    if key is None:
        raise typer.BadParameter(
            f"No pude inferir a qué recurso corresponde '{manual_file.name}'; "
            f"pásalo con --resource ({sorted(RESOURCES)})."
        )
    typer.echo(f"Snapshoteando archivo manual como '{key}': {manual_file.name}")
    snapshot = _snapshot_resource(
        key,
        manual_file,
        manual_file.name,
        {
            "method": "manual",
            "url": source_url,
            # Ver la nota equivalente en sesnsp.py: una URL tecleada por
            # una persona es una declaración, no una descarga verificada.
            "url_declared_by": "operador" if source_url else None,
            "original_path": str(manual_file.resolve()),
        },
        raw_root,
        vintage=today,
    )
    return [snapshot]
