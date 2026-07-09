"""Ingesta SESNSP — incidencia delictiva municipal, nueva metodología.

Vía automatizable: el dataset ``incidencia_delictiva`` del CKAN de
datos.gob.mx, que apunta a CSVs directos en ``repodatos.atdt.gob.mx``. Ese
espejo rezaga meses respecto a la página oficial del SESNSP, que está detrás
de un challenge anti-bot que este proyecto no automatiza. Los cortes frescos
entran con ``--file`` (descarga manual en navegador) por el mismo flujo de
hash/manifiesto. Ver ``docs/fuentes/sesnsp.md`` y ``docs/metodologia.md`` §8.2.
"""

import re
import tempfile
from datetime import date
from pathlib import Path

import httpx
import typer

from observatorio.ingestion import base

SOURCE = "sesnsp/incidencia_municipal"
CKAN_PACKAGE_SHOW = "https://www.datos.gob.mx/api/3/action/package_show"
CKAN_DATASET_ID = "incidencia_delictiva"
USER_AGENT = (
    "observatorio-delictivo-mx/0.1 "
    "(+https://github.com/jballesterosc/observatorio-delictivo-mx)"
)
# El corte esperable es el mes anterior (se publica ~día 20); más de este
# rezago en meses amerita advertir que hay un corte más fresco en la página
# oficial.
STALE_AFTER_MONTHS = 2

_MONTHS = {
    "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
    "jul": 7, "ago": 8, "sep": 9, "oct": 10, "nov": 11, "dic": 12,
}
_CUT_RE = re.compile(
    r"(ene|feb|mar|abr|may|jun|jul|ago|sep|oct|nov|dic)[-_ ]?(\d{2})\.(csv|zip)$",
    re.IGNORECASE,
)


def parse_cut(filename: str) -> str | None:
    """Extrae el corte de datos (``YYYY-MM``) del nombre de archivo del SESNSP.

    Tanto el espejo CKAN (``IDM_NM_dic25.csv``) como la página oficial
    (``Municipal-Delitos-...-may26.zip``) terminan en mes abreviado + año de
    dos dígitos. Regresa ``None`` si el patrón no aparece.
    """
    match = _CUT_RE.search(filename)
    if match is None:
        return None
    return f"20{match.group(2)}-{_MONTHS[match.group(1).lower()]:02d}"


def cut_lag_months(cut: str, today: date) -> int:
    year, month = (int(part) for part in cut.split("-"))
    return (today.year - year) * 12 + (today.month - month)


def resolve_municipal_resource(client: httpx.Client) -> dict:
    """Resuelve el recurso municipal vigente vía CKAN ``package_show``.

    El nombre del archivo cambia cada corte (``IDM_NM_<mmmYY>.csv``); la URL
    estable es la del dataset, no la del archivo.
    """
    response = client.get(CKAN_PACKAGE_SHOW, params={"id": CKAN_DATASET_ID})
    response.raise_for_status()
    payload = response.json()
    if not payload.get("success"):
        raise RuntimeError("CKAN package_show respondió success=false")
    result = payload["result"]
    for resource in result.get("resources", []):
        if "municipal" in resource.get("name", "").lower():
            return {
                "url": resource["url"],
                "resource_id": resource.get("id"),
                "resource_name": resource.get("name"),
                "metadata_modified": result.get("metadata_modified"),
            }
    raise RuntimeError(
        f"El dataset CKAN '{CKAN_DATASET_ID}' no tiene un recurso 'municipal'; "
        "revisa si cambió el catálogo."
    )


def _download(client: httpx.Client, url: str, dest: Path) -> None:
    with client.stream("GET", url) as response:
        response.raise_for_status()
        with dest.open("wb") as f:
            for chunk in response.iter_bytes(1 << 20):
                f.write(chunk)


def ingest(
    manual_file: Path | None = None,
    raw_root: Path = base.RAW_ROOT,
    today: date | None = None,
) -> base.Snapshot:
    """Descarga (o toma de ``manual_file``) y fija un snapshot inmutable."""
    today = today or date.today()
    raw_root.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(dir=raw_root, prefix=".staging-") as staging:
        if manual_file is not None:
            staged = manual_file
            filename = manual_file.name
            move = False
            manifest_fields: dict = {
                "method": "manual",
                "url": None,
                "original_path": str(manual_file.resolve()),
            }
            typer.echo(f"Snapshoteando archivo manual: {filename}")
        else:
            headers = {"User-Agent": USER_AGENT}
            timeout = httpx.Timeout(60, read=600)
            with httpx.Client(
                headers=headers,
                timeout=timeout,
                follow_redirects=True,
                verify=base.ssl_context(),
            ) as client:
                resolved = resolve_municipal_resource(client)
                filename = resolved["url"].rsplit("/", 1)[-1]
                typer.echo(f"Recurso CKAN vigente: {filename}")
                typer.echo("Descargando (≈360 MB, puede tardar varios minutos)…")
                staged = Path(staging) / filename
                _download(client, resolved["url"], staged)
            move = True
            manifest_fields = {
                "method": "ckan",
                "url": resolved["url"],
                "ckan": {
                    "dataset_id": CKAN_DATASET_ID,
                    "resource_id": resolved["resource_id"],
                    "metadata_modified": resolved["metadata_modified"],
                },
            }

        cut = parse_cut(filename)
        encoding = base.detect_text_encoding(staged)
        manifest_fields.update({"data_cut": cut, "encoding_detected": encoding})

        snapshot = base.write_snapshot(
            SOURCE,
            staged,
            filename,
            manifest_fields,
            raw_root=raw_root,
            move=move,
        )

    if snapshot.already_existed:
        typer.echo(f"Snapshot ya existía con bytes idénticos: {snapshot.directory} (sin cambios)")
    else:
        typer.echo(f"Snapshot creado: {snapshot.payload}")
        typer.echo(f"  sha256: {snapshot.sha256}")
        typer.echo(f"  corte de datos: {cut or 'no inferible'} | encoding: {encoding}")

    if cut is None:
        typer.secho(
            f"Advertencia: no pude inferir el corte de datos de '{filename}'; "
            "verifica el archivo y registra el corte a mano si hace falta.",
            fg=typer.colors.YELLOW,
        )
    elif cut_lag_months(cut, today) > STALE_AFTER_MONTHS:
        typer.secho(
            f"Advertencia: el corte {cut} está rezagado {cut_lag_months(cut, today)} meses. "
            "La página oficial del SESNSP probablemente tiene un corte más fresco; "
            "descárgalo en un navegador y snapshotealo con "
            "`observatorio ingest sesnsp --file <archivo>`.",
            fg=typer.colors.YELLOW,
        )

    return snapshot
