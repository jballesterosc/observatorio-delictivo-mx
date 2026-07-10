"""Lógica compartida de ingesta: snapshots inmutables con hash y manifiesto.

Regla de oro de la capa de ingesta: descargar → hashear → guardar inmutable
bajo ``<fuente>/vintage=YYYY-MM-DD/`` → nunca sobreescribir. El SESNSP y otras
fuentes reexpresan cifras históricas; la historia de vintages es el registro
de esas reexpresiones.
"""

import codecs
import hashlib
import json
import shutil
import ssl
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path

import certifi

RAW_ROOT = Path("data/raw")
_LE_INTERMEDIATES_PEM = Path(__file__).parent / "letsencrypt_intermediates.pem"
MANIFEST_NAME = "manifest.json"
USER_AGENT = (
    "observatorio-delictivo-mx/0.1 "
    "(+https://github.com/jballesterosc/observatorio-delictivo-mx)"
)
_CHUNK_BYTES = 1 << 20


def ssl_context() -> ssl.SSLContext:
    """Contexto TLS para descargas: certifi + intermedios Let's Encrypt.

    ``www.datos.gob.mx`` sirve una cadena incompleta (solo el certificado
    hoja); los navegadores la completan vía AIA, el ``ssl`` de Python no.
    Cargar los intermedios públicos empaquetados hace que la verificación
    funcione igual en cualquier plataforma, sin depender del almacén de
    confianza del sistema.
    """
    context = ssl.create_default_context(cafile=certifi.where())
    context.load_verify_locations(cafile=_LE_INTERMEDIATES_PEM)
    return context


class SnapshotImmutabilityError(RuntimeError):
    """El vintage ya contiene un payload con bytes distintos."""


@dataclass
class Snapshot:
    source: str
    vintage: str
    directory: Path
    payload: Path
    manifest_path: Path
    sha256: str
    already_existed: bool


def sha256_of_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(_CHUNK_BYTES):
            digest.update(chunk)
    return digest.hexdigest()


def detect_text_encoding(path: Path) -> str:
    """Detecta ``utf-8`` vs ``latin-1`` por intento de decodificación.

    Los cortes del SESNSP han alternado entre ambos encodings; nunca se asume
    uno fijo. Decodificación incremental para no cargar el archivo (cientos de
    MB) en memoria y para tolerar secuencias multibyte partidas entre chunks.
    Latin-1 acepta cualquier byte, así que es el fallback.
    """
    decoder = codecs.getincrementaldecoder("utf-8")()
    with path.open("rb") as f:
        while chunk := f.read(_CHUNK_BYTES):
            try:
                decoder.decode(chunk)
            except UnicodeDecodeError:
                return "latin-1"
    try:
        decoder.decode(b"", final=True)
    except UnicodeDecodeError:
        return "latin-1"
    return "utf-8"


def write_snapshot(
    source: str,
    staged_payload: Path,
    filename: str,
    manifest_fields: dict,
    raw_root: Path = RAW_ROOT,
    vintage: date | None = None,
    move: bool = False,
) -> Snapshot:
    """Fija un payload ya obtenido como snapshot inmutable del vintage dado.

    - ``source`` es la ruta relativa bajo ``raw_root`` (p. ej.
      ``sesnsp/incidencia_municipal``).
    - Si el vintage ya contiene un payload byte-idéntico, la llamada es
      idempotente (y repara el manifiesto si faltara por una corrida
      interrumpida). Si contiene bytes distintos, falla: los snapshots no se
      sobreescriben jamás.
    - El manifiesto se escribe al final: su presencia implica payload completo.
    """
    vintage_str = (vintage or date.today()).isoformat()
    directory = raw_root / source / f"vintage={vintage_str}"
    payload = directory / filename
    manifest_path = directory / MANIFEST_NAME
    sha256 = sha256_of_file(staged_payload)

    if payload.exists():
        if sha256_of_file(payload) != sha256:
            raise SnapshotImmutabilityError(
                f"{payload} ya existe con contenido distinto. Los snapshots son "
                "inmutables: si este vintage fue una descarga fallida aún no "
                "compartida, elimina el directorio completo del vintage y reintenta."
            )
        already_existed = manifest_path.exists()
    else:
        directory.mkdir(parents=True, exist_ok=True)
        if move:
            shutil.move(staged_payload, payload)
        else:
            shutil.copy2(staged_payload, payload)
        already_existed = False

    if not manifest_path.exists():
        manifest = {
            "source": source,
            "vintage": vintage_str,
            "filename": filename,
            "size_bytes": payload.stat().st_size,
            "sha256": sha256,
            "snapshotted_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            **manifest_fields,
        }
        manifest_path.write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

    return Snapshot(
        source=source,
        vintage=vintage_str,
        directory=directory,
        payload=payload,
        manifest_path=manifest_path,
        sha256=sha256,
        already_existed=already_existed,
    )
