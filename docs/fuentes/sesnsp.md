# SESNSP — Incidencia delictiva municipal (nueva metodología)

- **Publica**: Secretariado Ejecutivo del Sistema Nacional de Seguridad Pública.
- **Cadencia**: mensual (el día ~20 se publica el corte del mes anterior).
- **Geografía**: municipal (2,486 claves de municipio observadas al corte dic-2025).
- **Cobertura temporal**: 2015 a la fecha ("nueva metodología").
- **Naturaleza**: carpetas de investigación abiertas — delito *denunciado y
  registrado*, no delito ocurrido.

## Vías de acceso (inspeccionadas 2026-07-09)

| Vía | URL | Estado |
| --- | --- | --- |
| Página oficial | `https://www.gob.mx/sesnsp/acciones-y-programas/datos-abiertos-de-incidencia-delictiva` | Corte más reciente, pero **detrás de un challenge anti-bot de JavaScript** — no accesible con HTTP simple. |
| Catálogo datos.gob.mx (CKAN 2.11) | `https://www.datos.gob.mx/api/3/action/package_show?id=incidencia_delictiva` | **403 Forbidden desde 2026-08-13** (todo el API, incluido `site_read`). Funcionaba el 2026-07-09. |
| Archivo directo | `https://repodatos.atdt.gob.mx/api_update/sesnsp/incidencia_delictiva/IDM_NM_<mmmYY>.csv` | Descarga directa sin challenge; **sigue respondiendo 200** (verificado 2026-08-13). El nombre incorpora el corte (p. ej. `IDM_NM_dic25.csv`). Es el fallback vigente. |

### La página oficial migró a SharePoint (verificado 2026-08-13)

`gob.mx` ya no sirve los archivos: enlaza a **OneDrive personal**
(`sspcgob-my.sharepoint.com/.../personal/cni_sspc_gob_mx/...`). No pide
cuenta, pero los enlaces llevan un token `?e=` y **no son URLs durables**: un
manifiesto no puede citarlas como origen estable. Refuerza §8.1.

La descarga municipal vigente es `Municipal-Delitos-2015-2025_jun2026.zip`
(126 MB comprimido, ~575 MB de contenido, 13 archivos):

- un `.xlsx` por año (`2015.xlsx` … `2025_jun26.xlsx`, 14–19 MB cada uno);
- el CSV consolidado de siempre,
  `Municipal-Delitos - (2015-2025) dic25_corte_jun26.csv` (361 MB) — **este
  es el que consume el pipeline**;
- `1. PARA_EVITAR_ERRORES_ANTES_DE_SU_USO.pdf`.

**Dos fechas en un nombre, y una trampa de vocabulario.** Este proyecto usa
"corte" para *hasta dónde llegan los datos*; el SESNSP lo usa en sus nombres
de archivo para *qué edición los publica*. En
`... dic25_corte_jun26.csv` los datos llegan a dic-2025 y la edición es
jun-2026. Leer la segunda como `data_cut` afirma seis meses inexistentes. El
parser descarta el sufijo `_corte_<mmmYY>` antes de buscar el corte y guarda
la edición aparte (`parse_edition`); el manifiesto lleva `data_cut` y
`edition`. **Dos vintages con igual `data_cut` y distinta `edition` son el par
que delata una reexpresión.**

Nota: la edición jun-2026 del CSV consolidado **sigue llegando solo hasta
dic-2025**. Los meses ene–jun 2026 viven en un archivo aparte, con otro
formato. La advertencia de rezago de la ingesta es correcta, no un falso
positivo.

Origen del vintage `2026-08-13` (no está en su manifiesto porque una ingesta
manual no verifica URLs; ver `--url`): el ZIP anterior, enlazado desde la
página oficial el 2026-08-13.

### Fallback por sondeo (vigente desde 2026-08-13)

Con el CKAN bloqueado no hay listado que consultar, así que la ingesta
construye nombres candidatos según el patrón de arriba y sondea hacia atrás
desde el mes actual (máx. 18) hasta el primer acierto. Semántica verificada de
repodatos:

- archivo existente → **200**;
- archivo inexistente → **503** (no 404);
- a un `HEAD`, el servidor devuelve un `content-length` de relleno (20) que no
  corresponde al tamaño real — **el código de estado es la única señal fiable**.

Lo que el sondeo entrega es *el corte más nuevo hallado*, no *el vigente según
el catálogo*. El manifiesto marca esa diferencia (`method`,
`resolution_caveat`, `probed_cuts`). Ver `docs/metodologia.md` §8.2.

**Rezago conocido del espejo CKAN — limitación de proyecto, no detalle de
implementación**: al 2026-07-09, el corte servido por datos.gob.mx/repodatos
es `dic25` (metadata modificada 2026-03-03), mientras que la página oficial
debería tener el corte ~may26. Cortes más nuevos (`IDM_NM_ene26.csv`…
`IDM_NM_jun26.csv`) devuelven 503 en repodatos: no existen ahí. En
consecuencia, la **cadencia de refresco automatizable es "cuando el espejo
CKAN se actualice" — que rezaga por meses — no mensual**. Los cortes frescos
requieren descarga manual desde la página oficial (navegador) e ingesta vía
`--file`. Este proyecto no automatiza la evasión del challenge anti-bot. Ver
`docs/metodologia.md` §8.2.

El mismo dataset CKAN expone además: incidencia estatal (`INM_estatal_*.csv`)
y víctimas del fuero común (`IDVFC_NM_*.csv`).

## Estructura del archivo (corte `IDM_NM_dic25.csv`, 361 MB)

- **Formato ancho**: una fila por
  `Año × municipio × (bien jurídico, tipo, subtipo, modalidad)`, con **12
  columnas de mes** (`Enero`…`Diciembre`). 2,562,994 filas × 21 columnas.
- Columnas: `Año`, `Clave_Ent` (1–32), `Entidad`, `Cve. Municipio` (clave
  INEGI de 4–5 dígitos: entidad×1000 + municipio), `Municipio`,
  `Bien jurídico afectado` (7 valores), `Tipo de delito` (40),
  `Subtipo de delito` (55), `Modalidad` (59), y los 12 meses (enteros).
- **Encoding: ISO-8859-1 (Latin-1)**, verificado en el corte dic25. Cortes
  históricos han alternado entre Latin-1 y UTF-8 — la ingesta no debe asumir
  uno fijo; detectar por intento de decodificación.

## Rarezas conocidas

1. **La rejilla de categorías crece con el tiempo**: filas por año pasan de
   189,238 (2015–2016) a 243,628 (2024–2025). Se agregan municipios y
   categorías; no es una rejilla cartesiana constante. No asumir conteos de
   filas fijos por año.
2. **Meses futuros**: en el corte dic25 (año completo) no hay nulos en
   ninguna columna de mes. En cortes intra-anuales los meses aún no
   publicados del año en curso vienen vacíos → la transformación debe
   distinguir `0` (reportado cero) de `null` (aún sin publicar).
3. **Reexpresiones retroactivas**: cada corte mensual puede modificar cifras
   de *todo* el histórico desde 2015. Es la razón de ser de los snapshots por
   vintage.
4. **El nombre del archivo cambia cada mes** (`IDM_NM_<mmmYY>.csv`): la URL
   estable es la del dataset CKAN, no la del archivo. Resolver el nombre
   vigente vía `package_show` en cada ingesta.

## Ingesta

```bash
# Vía automatizable: resuelve el recurso vigente en CKAN, descarga, hashea
# y fija el snapshot bajo data/raw/sesnsp/incidencia_municipal/vintage=YYYY-MM-DD/
uv run observatorio ingest sesnsp

# Corte fresco descargado manualmente desde la página oficial:
uv run observatorio ingest sesnsp --file ~/Descargas/Municipal-Delitos-*.csv
```

Ambas vías pasan por el mismo flujo de hash/manifiesto; un vintage manual es
de primera clase. El manifiesto registra el **corte de datos** (`data_cut`,
parseado del nombre del archivo) como campo distinto del **vintage** (fecha
de snapshot), y la ingesta advierte cuando el corte está rezagado.

## Mantenimiento

**Certificados intermedios incluidos (workaround interino, expira
2027-03-12).** `www.datos.gob.mx` sirve una cadena TLS incompleta (solo el
certificado hoja, sin el intermedio de Let's Encrypt). Los navegadores la
reparan vía AIA; el `ssl` de Python no, así que la descarga automática
fallaría con `CERTIFICATE_VERIFY_FAILED`. Como workaround, el paquete incluye
los intermedios públicos de Let's Encrypt (jerarquía 2024) en
`src/observatorio/ingestion/letsencrypt_intermediates.pem` y los carga sobre
certifi en `base.ssl_context()`.

- **Los 10 certificados incluidos expiran el 2027-03-12.** Un clon fresco
  fallará la verificación TLS si el bundle no se refresca antes de esa fecha
  (con la jerarquía vigente de <https://letsencrypt.org/certificates/>).
- **La resolución real es upstream**: reportar la cadena incompleta a
  datos.gob.mx para que se corrija en el origen. El bundle es un parche
  interino, no la solución.

## Diccionario de datos

`[PENDIENTE]` — se completará con el crosswalk (Fase 2). La taxonomía
oficial de 4 niveles (bien jurídico → tipo → subtipo → modalidad) es la base
del lado SESNSP de `crosswalks/delitos.csv`.
