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
USER_AGENT = base.USER_AGENT
# Fallback documentado: el CSV directo en repodatos, cuyo nombre incorpora el
# corte (`IDM_NM_<mmmYY>.csv`). Es el mismo archivo al que apunta el recurso
# CKAN — no es una vía distinta ni un rodeo a ningún control de acceso: es la
# URL que el propio catálogo publica, servida abiertamente.
REPODATOS_TEMPLATE = (
    "https://repodatos.atdt.gob.mx/api_update/sesnsp/incidencia_delictiva/"
    "IDM_NM_{mmm}{yy}.csv"
)
# Cuántos meses hacia atrás sondear al construir nombres a ciegas. Acotado a
# propósito: sin CKAN no hay listado, así que el sondeo *adivina* nombres y
# debe terminar aunque no exista ninguno.
PROBE_MAX_MONTHS = 18
# El corte esperable es el mes anterior (se publica ~día 20); más de este
# rezago en meses amerita advertir que hay un corte más fresco en la página
# oficial.
STALE_AFTER_MONTHS = 2

_MONTHS = {
    "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
    "jul": 7, "ago": 8, "sep": 9, "oct": 10, "nov": 11, "dic": 12,
}
_MONTH_ABBR = {number: abbr for abbr, number in _MONTHS.items()}
_CUT_RE = re.compile(
    r"(ene|feb|mar|abr|may|jun|jul|ago|sep|oct|nov|dic)[-_ ]?(\d{2})\.(csv|zip)$",
    re.IGNORECASE,
)
# Choque de terminología, y es una trampa real. Este proyecto usa "corte" para
# *hasta qué mes llegan los datos*. El SESNSP usa "corte" en sus nombres de
# archivo para *qué edición los publica*. Así, en
# ``... dic25_corte_jun26.csv`` conviven dos fechas: los datos llegan a
# dic-2025 y la edición que los publica es jun-2026. Leer la segunda como
# ``data_cut`` afirma seis meses de datos que no existen, y esa afirmación
# quedaría congelada en un manifiesto inmutable.
_EDITION_RE = re.compile(
    r"[-_ ]corte[-_ ](ene|feb|mar|abr|may|jun|jul|ago|sep|oct|nov|dic)[-_ ]?(\d{2})"
    r"\.(csv|zip)$",
    re.IGNORECASE,
)


def parse_edition(filename: str) -> str | None:
    """Extrae la **edición de publicación** (``YYYY-MM``) del nombre, si la trae.

    Es el sufijo ``_corte_<mmmYY>`` que usa la página oficial. Regresa ``None``
    cuando el nombre no lo lleva (p. ej. los del espejo CKAN).
    """
    match = _EDITION_RE.search(filename)
    if match is None:
        return None
    return f"20{match.group(2)}-{_MONTHS[match.group(1).lower()]:02d}"


def parse_cut(filename: str) -> str | None:
    """Extrae el corte de datos (``YYYY-MM``): hasta qué mes llegan los datos.

    Tanto el espejo CKAN (``IDM_NM_dic25.csv``) como la página oficial
    (``Municipal-Delitos-...-may26.zip``) terminan en mes abreviado + año de
    dos dígitos.

    Si el nombre trae el sufijo de edición ``_corte_<mmmYY>``, se descarta
    **antes** de buscar el corte: en ``... dic25_corte_jun26.csv`` el corte de
    datos es dic-2025, no jun-2026. Ver ``_EDITION_RE``.

    Regresa ``None`` si el patrón no aparece.
    """
    edition = _EDITION_RE.search(filename)
    if edition is not None:
        filename = filename[: edition.start()] + f".{edition.group(3)}"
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


def repodatos_url(cut: str) -> str:
    """Construye la URL directa del CSV para un corte ``YYYY-MM``."""
    year, month = (int(part) for part in cut.split("-"))
    return REPODATOS_TEMPLATE.format(mmm=_MONTH_ABBR[month], yy=f"{year % 100:02d}")


def _months_back(today: date, count: int):
    """Itera cortes ``YYYY-MM`` desde el mes de ``today`` hacia atrás."""
    year, month = today.year, today.month
    for _ in range(count):
        yield f"{year:04d}-{month:02d}"
        month -= 1
        if month == 0:
            year, month = year - 1, 12


def resolve_via_repodatos(
    client: httpx.Client, today: date, max_back: int = PROBE_MAX_MONTHS
) -> dict:
    """Fallback sin catálogo: sondea nombres de archivo hacia atrás en el tiempo.

    Se usa **solo** cuando el CKAN no responde. A diferencia de
    ``resolve_municipal_resource``, esto no consulta ningún listado: construye
    nombres candidatos según el patrón documentado y se queda con el primero
    que exista. Por eso el resultado es *el corte más nuevo que encontré*, no
    *el corte vigente según el catálogo* — una afirmación estrictamente más
    débil, que el manifiesto registra como tal.

    repodatos responde 200 a un archivo existente y 503 a uno inexistente (no
    404). El estado es la única señal fiable: a un ``HEAD`` responde con un
    ``content-length`` de relleno que no corresponde al tamaño real.
    """
    probed: list[str] = []
    for cut in _months_back(today, max_back):
        url = repodatos_url(cut)
        probed.append(cut)
        try:
            response = client.head(url)
        except httpx.HTTPError:
            continue
        if response.status_code == 200:
            return {
                "url": url,
                "resource_id": None,
                "resource_name": url.rsplit("/", 1)[-1],
                "metadata_modified": None,
                "probed_cuts": probed,
            }
    raise RuntimeError(
        "Ni el CKAN ni el sondeo directo a repodatos encontraron un archivo: "
        f"probé {len(probed)} cortes ({probed[0]} … {probed[-1]}). "
        "Descarga el corte a mano desde la página oficial del SESNSP y "
        "snapshotealo con `observatorio ingest sesnsp --file <archivo>`."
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
    source_url: str | None = None,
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
                "url": source_url,
                # Una URL tecleada por una persona es una *declaración*, no una
                # descarga verificada: nadie comprobó que esos bytes vinieran
                # de ahí. Marcarla distingue "de aquí lo bajamos" de "esto es
                # lo que el operador dice". Sin la marca, un manifiesto manual
                # se leería después con la misma fuerza que uno resuelto.
                "url_declared_by": "operador" if source_url else None,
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
                try:
                    resolved = resolve_municipal_resource(client)
                    method = "ckan"
                except (httpx.HTTPError, RuntimeError) as error:
                    typer.secho(
                        f"CKAN no resolvió ({error.__class__.__name__}: "
                        f"{str(error).splitlines()[0][:120]}).\n"
                        "Recurriendo al sondeo directo de repodatos: el archivo será "
                        "el corte más nuevo que encuentre, no el que el catálogo "
                        "declare vigente.",
                        fg=typer.colors.YELLOW,
                    )
                    resolved = resolve_via_repodatos(client, today)
                    method = "repodatos_sondeo"
                filename = resolved["url"].rsplit("/", 1)[-1]
                typer.echo(f"Recurso resuelto ({method}): {filename}")
                typer.echo("Descargando (≈360 MB, puede tardar varios minutos)…")
                staged = Path(staging) / filename
                _download(client, resolved["url"], staged)
            move = True
            manifest_fields = {
                "method": method,
                "url": resolved["url"],
                "ckan": {
                    "dataset_id": CKAN_DATASET_ID,
                    "resource_id": resolved["resource_id"],
                    "metadata_modified": resolved["metadata_modified"],
                },
            }
            if method == "repodatos_sondeo":
                # El sondeo no prueba que este sea el corte vigente, solo que es
                # el más nuevo que existe bajo el patrón conocido. Registrarlo
                # evita que un análisis posterior lo lea como si el catálogo lo
                # hubiera confirmado.
                manifest_fields["resolution_caveat"] = (
                    "Resuelto por sondeo de nombres (CKAN inaccesible): es el corte "
                    "más nuevo hallado, no una vigencia confirmada por el catálogo."
                )
                manifest_fields["probed_cuts"] = resolved["probed_cuts"]

        cut = parse_cut(filename)
        edition = parse_edition(filename)
        encoding = base.detect_text_encoding(staged)
        manifest_fields.update(
            {
                "data_cut": cut,
                # Dos vintages con el mismo `data_cut` y distinta `edition` son
                # justamente el par que revela una reexpresión.
                "edition": edition,
                "encoding_detected": encoding,
            }
        )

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
