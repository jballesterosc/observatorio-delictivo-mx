"""Ingesta INEGI EDR — defunciones registradas (datos abiertos, CSV anual).

Un ZIP por edición (año estadístico), snapshoteado **tal cual** (bytes
verbatim: trae el conjunto de datos, catálogos y diccionario — provenance que
queremos conservar). La extracción y toda decisión metodológica (año de
ocurrencia vs. registro, códigos centinela 99/999/9999, deriva de esquema
CVEGEO desde la edición 2024) pertenecen a la capa de transformación.

Resolución de URLs: el API interno del componente descargaMasiva del sitio de
INEGI (ver ``docs/fuentes/inegi-edr.md``). Es un API de front-end
reverse-engineered, más propenso a cambiar que un catálogo público; cuando se
rompa, el fallback documentado es ``--file``.

Cuidado central: INEGI responde **soft-404** (HTTP 200 con HTML "esta liga ya
no existe") para archivos inexistentes, así que los códigos de estatus no
significan nada — cada descarga se verifica contra los magic bytes reales de
ZIP y un payload que no sea ZIP falla fuerte, nunca se snapshotea.
"""

import json
import re
import tempfile
from pathlib import Path

import httpx
import typer

from observatorio.ingestion import base

SOURCE_BASE = "inegi_edr/defunciones"
API_URL = (
    "https://www.inegi.org.mx/app/api/descarga/componente/"
    "descargamasiva/lista/archivoscompaginacion"
)
CONTENIDOS_BASE = "https://www.inegi.org.mx/contenidos"
ID_BIINEGI = "3358"  # id del programa EDR en el sitio de INEGI
TIPODOCTO_DATOS_ABIERTOS = "12"
DESDE_DEFAULT = 2015  # alineado con la nueva metodología del SESNSP
ZIP_MAGIC = b"PK\x03\x04"

_ANIO_RE = re.compile(r"(19|20)\d{2}")


class PayloadNoEsZipError(RuntimeError):
    """La descarga no es un ZIP (probable soft-404 de INEGI); no se snapshotea."""


def _client() -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": base.USER_AGENT},
        timeout=httpx.Timeout(60, read=600),
        follow_redirects=True,
        verify=base.ssl_context(),
    )


def resolve_editions(client: httpx.Client) -> dict[int, str]:
    """Mapa edición → URL de descarga, vía el API del sitio de INEGI.

    Los nombres de archivo cambian entre ediciones (``defunciones_base_datos_2015``,
    ``conjunto_de_datos_defunciones_generales_2017``, ``conjunto_de_datos_edr2024``…),
    así que construir URLs por patrón no es confiable: el API es el resolutor.
    """
    params = {
        "tema": "0",
        "subtema": "0",
        "areaGeografica": "0",
        "proyecto": "0",
        "anio": "0",
        "tipodocto": TIPODOCTO_DATOS_ABIERTOS,
        "agrupacion": "VG9kYXM=",  # base64("Todas")
        "idBiinegi": ID_BIINEGI,
        "desde": "1",
        "hasta": "500",
        "textoBuscar": "",
        "ordenar": "orden",
        "ingles": "0",
        "datosAbiertos": "1",
        "orden": "",
    }
    response = client.get(API_URL, params=params)
    response.raise_for_status()
    items = response.json()
    if not isinstance(items, list):
        raise RuntimeError(f"El API de descargas de INEGI no regresó una lista: {items!r}")

    editions: dict[int, str] = {}
    for item in items:
        path = item.get("pathLogico") or ""
        match = _ANIO_RE.search(item.get("anioInformacion") or "") or _ANIO_RE.search(path)
        if not path or match is None:
            continue
        editions[int(match.group(0))] = f"{CONTENIDOS_BASE}{path}_csv.zip"
    if not editions:
        raise RuntimeError(
            "El API de descargas de INEGI no regresó ediciones; el API interno "
            "pudo haber cambiado (ver docs/fuentes/inegi-edr.md, sección resolutor)."
        )
    return dict(sorted(editions.items()))


def _verify_zip(path: Path) -> None:
    with path.open("rb") as f:
        magic = f.read(4)
    if magic != ZIP_MAGIC:
        raise PayloadNoEsZipError(
            f"{path.name} no es un ZIP (magic bytes {magic!r}). Con URLs de INEGI "
            "esto suele ser un soft-404 (HTTP 200 con HTML de 'liga no existe'). "
            "No se snapshotea nada."
        )


def _existing_edition_hashes(source_dir: Path) -> dict[str, str]:
    """sha256 → vintage de los snapshots ya existentes de una edición."""
    hashes: dict[str, str] = {}
    for manifest_path in source_dir.glob(f"vintage=*/{base.MANIFEST_NAME}"):
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        hashes[manifest["sha256"]] = manifest["vintage"]
    return hashes


def _snapshot_edition(
    edicion: int,
    staged: Path,
    filename: str,
    manifest_fields: dict,
    raw_root: Path,
    move: bool,
) -> base.Snapshot | None:
    """Snapshotea una edición; ``None`` si un vintage previo ya tiene esos bytes."""
    _verify_zip(staged)
    source = f"{SOURCE_BASE}/edicion={edicion}"
    sha256 = base.sha256_of_file(staged)
    previos = _existing_edition_hashes(raw_root / source)
    if sha256 in previos:
        typer.echo(
            f"Edición {edicion}: bytes idénticos al vintage {previos[sha256]} — omitida."
        )
        return None
    manifest_fields = {"edicion": edicion, "zip_magic_verificado": True, **manifest_fields}
    snapshot = base.write_snapshot(
        source, staged, filename, manifest_fields, raw_root=raw_root, move=move
    )
    estado = "ya existía (idéntico)" if snapshot.already_existed else "creado"
    typer.echo(f"Edición {edicion}: snapshot {estado} en {snapshot.directory}")
    return snapshot


def _edicion_from_filename(filename: str) -> int | None:
    match = _ANIO_RE.search(filename)
    return int(match.group(0)) if match else None


def ingest(
    desde: int = DESDE_DEFAULT,
    edicion: int | None = None,
    manual_file: Path | None = None,
    raw_root: Path = base.RAW_ROOT,
) -> list[base.Snapshot]:
    """Descarga (o toma de ``manual_file``) y snapshotea ediciones de la EDR."""
    raw_root.mkdir(parents=True, exist_ok=True)
    snapshots: list[base.Snapshot] = []

    if manual_file is not None:
        edicion_manual = edicion or _edicion_from_filename(manual_file.name)
        if edicion_manual is None:
            raise typer.BadParameter(
                f"No pude inferir la edición de '{manual_file.name}'; pásala con --edicion."
            )
        typer.echo(f"Snapshoteando archivo manual como edición {edicion_manual}: {manual_file.name}")
        snapshot = _snapshot_edition(
            edicion_manual,
            manual_file,
            manual_file.name,
            {"method": "manual", "url": None, "original_path": str(manual_file.resolve())},
            raw_root,
            move=False,
        )
        return [snapshot] if snapshot else []

    with _client() as client:
        ediciones = resolve_editions(client)
        if edicion is not None:
            if edicion not in ediciones:
                raise typer.BadParameter(
                    f"La edición {edicion} no está en el API de INEGI; "
                    f"disponibles: {sorted(ediciones)}."
                )
            objetivos = {edicion: ediciones[edicion]}
        else:
            objetivos = {a: u for a, u in ediciones.items() if a >= desde}
        typer.echo(
            f"Ediciones disponibles {min(ediciones)}–{max(ediciones)}; "
            f"a ingerir: {sorted(objetivos)}"
        )
        for anio, url in objetivos.items():
            filename = url.rsplit("/", 1)[-1]
            with tempfile.TemporaryDirectory(dir=raw_root, prefix=".staging-") as staging:
                staged = Path(staging) / filename
                typer.echo(f"Edición {anio}: descargando {filename}…")
                with client.stream("GET", url) as response:
                    response.raise_for_status()
                    with staged.open("wb") as f:
                        for chunk in response.iter_bytes(1 << 20):
                            f.write(chunk)
                snapshot = _snapshot_edition(
                    anio,
                    staged,
                    filename,
                    {
                        "method": "api_inegi_descargamasiva",
                        "url": url,
                        "resolver": {
                            "api": API_URL,
                            "id_biinegi": ID_BIINEGI,
                            "tipodocto": TIPODOCTO_DATOS_ABIERTOS,
                        },
                    },
                    raw_root,
                    move=True,
                )
            if snapshot is not None:
                snapshots.append(snapshot)

    return snapshots
