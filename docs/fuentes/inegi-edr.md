# INEGI — Estadísticas de Defunciones Registradas (EDR)

- **Publica**: INEGI (programa 3358, antes "Estadísticas de mortalidad").
- **Cadencia**: anual — cifras preliminares a mitad de año, definitivas hacia
  octubre–noviembre (la edición 2024 se publicó el 2025-11-10).
- **Geografía**: municipal (con localidad), en tres variantes: registro
  (`_regis`), residencia (`_resid`) y **ocurrencia** (`_ocurr`).
- **Cobertura temporal**: datos abiertos CSV 2012–2024; microdatos DBF desde 1990.
- **Naturaleza**: una fila por defunción registrada (registros
  vitales/forenses). Rol en el pipeline: la mitad INEGI de la conciliación de
  homicidios SESNSP↔INEGI (rasgo distintivo del proyecto).

## Identificación de homicidios

`causa_def` (CIE-10 a 4 caracteres) en el rango **X850–Y099** = presunto
homicidio (confirmado contra la nota oficial de INEGI en la página del
programa; en la edición 2023: 32,252 registros, todos con `tipo_defun=2`).
`par_agre` y `vio_fami` permiten desagregar violencia familiar.

## Vías de acceso (inspeccionadas 2026-07-09)

**Advertencia primero — soft-404s**: INEGI responde HTTP **200 con una página
HTML** ("Esta liga ya no existe") para URLs inexistentes. Los códigos de
estatus no significan nada; toda verificación debe ser sobre el contenido
(magic bytes `PK\x03\x04` del ZIP). La ingesta lo hace obligatoriamente y un
payload no-ZIP falla fuerte sin snapshotearse.

### Resolutor: API interno de descargaMasiva (reverse-engineered)

La EDR **no** está en el CKAN de datos.gob.mx. Los nombres de archivo cambian
entre ediciones (`defunciones_base_datos_2015`,
`conjunto_de_datos_defunciones_generales_2017`,
`conjunto_de_datos_defunciones_registradas_2018`…`2023`,
`conjunto_de_datos_edr2024`), así que construir URLs por patrón no es
confiable. La vía automatizable es el API JSON que usa el propio sitio de
INEGI (componente `descargaMasiva`):

```
GET https://www.inegi.org.mx/app/api/descarga/componente/descargamasiva/lista/archivoscompaginacion
    ?tema=0&subtema=0&areaGeografica=0&proyecto=0&anio=0
    &tipodocto=12            # 12 = "Datos abiertos"; 4 = "Microdatos" (DBF)
    &agrupacion=VG9kYXM%3D   # base64("Todas")
    &idBiinegi=3358          # id del programa EDR
    &desde=1&hasta=500&textoBuscar=&ordenar=orden&ingles=0&datosAbiertos=1&orden=
```

Cada elemento trae `pathLogico` y `anioInformacion`; la URL de descarga se
construye como `https://www.inegi.org.mx/contenidos` + `pathLogico` +
`_csv.zip`.

**Nota honesta**: este es un API interno de front-end, obtenido leyendo el
JavaScript del sitio — no un catálogo público con contrato de estabilidad. Es
más propenso a cambiar que el CKAN que usa el SESNSP. Cuando se rompa, el
fallback documentado es descargar el ZIP en un navegador desde
<https://www.inegi.org.mx/programas/edr/> (pestaña "Datos abiertos") e
ingerirlo con `--file`.

## Estructura del archivo (edición 2023 inspeccionada)

ZIP de ~33 MB con: `conjunto_de_datos/` (un CSV de ~221 MB, una fila por
defunción — 799,869 en 2023 — 74 columnas, minúsculas, ASCII),
`catalogos/` (33 tablas de consulta, incl. CIE y entidad/municipio/localidad),
`diccionario_de_datos/`, `metadatos/` y modelo entidad-relación. El snapshot
conserva el ZIP **verbatim**: catálogos y diccionario son provenance.

Columnas clave para la conciliación: `ent_ocurr`/`mun_ocurr` (y variantes
`_regis`/`_resid`), `mes_ocurr`, `anio_ocur`, `anio_regis`, `causa_def`.
La clave de municipio es de dos partes (`ent` 1–32 + `mun` de 3 dígitos), que
combinadas equivalen a la clave INEGI usada por el SESNSP.

## Ingesta

```bash
# Rango por defecto (ediciones 2015+, alineado con la serie SESNSP):
uv run observatorio ingest inegi-edr

# Una edición específica:
uv run observatorio ingest inegi-edr --edicion 2023

# Fallback manual cuando el API interno cambie:
uv run observatorio ingest inegi-edr --file ~/Descargas/conjunto_de_datos_edr2024_csv.zip
```

Snapshots bajo `data/raw/inegi_edr/defunciones/edicion=<año>/vintage=YYYY-MM-DD/`.
El manifiesto registra la **edición** (año estadístico) como el análogo de
`data_cut` del SESNSP, distinta del vintage (fecha de descarga) — misma
disciplina corte-vs-vintage. Las ediciones cuyos bytes ya existen en un
vintage previo se omiten (no se duplican snapshots idénticos); INEGI **sí
reexpresa ediciones pasadas** (publica un registro de actualizaciones
2002–2020), y cuando eso pase el hash cambia y se crea un vintage nuevo.

## Rarezas conocidas — decisiones diferidas a la transformación

Nada de esto se resuelve en la ingesta (que snapshotea bytes fielmente);
son decisiones metodológicas para cuando se construya la conciliación:

1. **Rezago de registro — requiere su propio ADR al iniciar la conciliación.**
   De los 32,252 homicidios *registrados* en 2023, solo 30,905 *ocurrieron*
   en 2023; 757 ocurrieron en 2022, 182 en 2021, con cola hasta décadas atrás
   y 156 con año de ocurrencia desconocido (9999). Los conteos por año de
   ocurrencia siguen creciendo en ediciones posteriores. Elegir año de
   ocurrencia vs. año de registro (y cómo tratar la cola) es LA decisión
   central de la conciliación SESNSP↔INEGI.
2. **Códigos centinela, no nulos**: 99 (entidad), 999 (municipio), 9999 (año),
   99 (mes) significan "no especificado" — p. ej. 897 homicidios de 2023 sin
   entidad de ocurrencia. Tratarlos explícitamente en la transformación.
3. **Deriva de esquema**: desde la edición 2024 (publicada 2025-11-10) se
   agregó la columna `CVEGEO`. La transformación necesitará verificación de
   header por edición, como la del SESNSP.
4. **Elección de variante geográfica** (`_ocurr` vs `_regis` vs `_resid`)
   para comparar contra SESNSP: decisión metodológica de la conciliación.
