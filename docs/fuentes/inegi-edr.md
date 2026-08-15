# INEGI — Estadísticas de Defunciones Registradas (EDR)

- **Publica**: INEGI (programa 3358, antes "Estadísticas de mortalidad").
- **Cadencia**: anual — cifras preliminares a mitad de año, definitivas hacia
  octubre–noviembre (la edición 2024 se publicó el 2025-11-10).
- **Geografía**: municipal (con localidad), en tres variantes: registro
  (`_regis`), residencia (`_resid`) y **ocurrencia** (`_ocurr`).
- **Cobertura temporal**: datos abiertos CSV 2012–2024; microdatos DBF desde 1990.
  **No existe edición 2025 de microdatos** (verificado 2026-08-15 contra el API
  de `descargaMasiva` **y** contra la pestaña "Datos abiertos" del sitio
  oficial — coinciden). Ver "Cifras preliminares 2025" abajo: lo que sí existe
  es un reporte agregado, no microdatos.
- **Naturaleza**: una fila por defunción registrada (registros
  vitales/forenses). Rol en el pipeline: la mitad INEGI de la conciliación de
  homicidios SESNSP↔INEGI (rasgo distintivo del proyecto).

## Identificación de homicidios

`causa_def` (CIE-10 a 4 caracteres) en el rango **X850–Y099** = presunto
homicidio (confirmado contra la nota oficial de INEGI en la página del
programa; en la edición 2023: 32,252 registros, todos con `tipo_defun=2`).
`par_agre` y `vio_fami` permiten desagregar violencia familiar.

Catálogo `tipo_defun` completo (`catalogos/presunta_defuncion_violenta.csv`,
leído de la edición 2023 el 2026-08-15):

| CVE | Descripción |
| --- | --- |
| 1 | Accidente |
| 2 | **Homicidio (Agresión)** |
| 3 | Suicidio (Lesión autoinfligida) |
| 4 | Enfermedad (Muerte natural) |
| 5 | Intervención legal *(así, con la errata de INEGI: "legale")* |
| 9 | Se ignora |

Que existan **dos** vías de identificación —`tipo_defun=2` y el rango CIE-10—
es una ventaja, no una ambigüedad: coinciden en la edición 2023 y su
divergencia en otra edición sería señal de problema de datos. La
transformación debe calcular ambas y comparar, no elegir una a ciegas.

## Cifras preliminares 2025 (publicadas 2026-08-07)

El 2026-08-07 el INEGI publicó *Estadísticas de Defunciones Registradas (EDR)
2025* — un **reporte agregado en PDF** (Sala de Prensa, "Reporte de
resultados 29/26"), no microdatos. Snapshoteado como
`data/raw/inegi_edr/preliminar/vintage=2026-08-15/EDR2025_RR.pdf`.

**Advertencia del propio INEGI, sin parafrasear (p. 4):** *"Para la
estadística definitiva, a publicarse en noviembre de 2026, se realizarán
confrontas con la SS para cuatro grupos de defunciones: maternas, de menores
de 5 años, **por agresiones (presuntos homicidios)** y las provocadas por
causas sujetas a vigilancia epidemiológica."* Los homicidios están nombrados
explícitamente entre lo que va a cambiar. Cualquier cifra de este reporte
usada en análisis debe marcarse **preliminar, sujeta a revisión en noviembre
2026** — no es un detalle técnico, es la razón por la que este documento
merece snapshot inmutable ahora: es la única forma de medir después qué tanto
corrigió la confronta.

Cifra nacional de homicidios (agresiones), 2025 preliminar: **27,989**
defunciones, tasa de **21.4** por 100,000 — por debajo de la tasa 2024
definitiva (25.8). Serie completa 2016–2025 (nacional, `tipo_defun=2`):

| Año | Homicidios | Tasa /100k |
| --- | ---: | ---: |
| 2016 | 24,559 | 19.9 |
| 2017 | 32,079 | 25.7 |
| 2018 | 36,685 | 29.1 |
| 2019 | 36,661 | 28.8 |
| 2020 | 36,773 | 29.1 |
| 2021 | 35,700 | 28.0 |
| 2022 | 33,287 | 25.9 |
| 2023 | 32,252 | 24.9 |
| 2024 | 33,550 | 25.8 |
| 2025 | **27,989** (preliminar) | **21.4** (preliminar) |

87.5% hombres, 11.3% mujeres. Arma de fuego: 70.8% de los casos. Grupo de edad
más afectado: 25–34 años (28.2%). El reporte también da homicidios por
**entidad federativa de registro** (no municipal, no microdatos) — el top:
Guanajuato (3,249), México (2,575), Chihuahua (2,106), Baja California
(2,095), Sinaloa (1,805).

**Límite duro para este proyecto**: es agregado estatal, no microdatos
municipales. No permite unir contra el SESNSP a nivel de celda como hace
`transform/revisiones.py` con los vintages del SESNSP — sirve como contexto
nacional y como el primer término de una futura comparación
preliminar-vs-definitiva, no como insumo de la conciliación municipal
(que sigue esperando la edición 2025 completa, ~noviembre 2026).

## Reexpresión detectada en edición 2022 (nota oficial, 21 de julio de 2026)

El propio sitio de INEGI declara: *"El 21 de julio de 2026 se reemplazó la
carpeta del conjunto de datos de 2022, debido a que se actualizó el nemónico
de la variable Tipo de defunción (presunto) en el Diccionario de datos, así
como los elementos del catálogo `presunta_defuncion_violenta`."*

Nuestro snapshot original de la edición 2022 es del **2026-07-09** — anterior
a ese reemplazo. Re-ingerido el 2026-08-15
(`observatorio ingest inegi-edr --edicion 2022`); el hash cambió, confirmando
que los bytes son distintos:

| Vintage | sha256 (prefijo) | Tamaño |
| --- | --- | --- |
| 2026-07-09 (pre-corrección) | `bd6b76a3…` | 32,132,690 B |
| 2026-08-15 (post-corrección) | `b2e1ebad…` | 31,589,565 B |

Ambos vintages se conservan — es exactamente el par que un futuro `diff`
análogo al de SESNSP necesitaría para medir qué cambió el catálogo, no solo
que cambió.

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

## Qué bloquea la conciliación, y qué no (revisado 2026-08-15)

Registrado porque el grafo de dependencias del proyecto se leía peor de lo que
es, y eso distorsiona la priorización.

**No la bloquea:**

- **`crosswalks/delitos.csv` poblado.** La conciliación de homicidios no
  necesita armonizar las 55 categorías del SESNSP contra nada. Compara una
  categoría bien definida de cada fuente: `Homicidio doloso` (subtipo nativo
  del SESNSP) contra `tipo_defun=2` / CIE-10 X850–Y099 (clasificación oficial
  de INEGI). Lo que sí hace falta es **dejar por escrito esa selección de
  códigos**, y su lugar natural son unas pocas filas del crosswalk
  (`fuente=inegi_defunciones`, con su `nivel_union` y `confianza`) — un puñado
  de filas, no el catálogo completo.
- **CONAPO y ADR-002.** La conciliación compara conteos contra conteos. Los
  denominadores solo hacen falta para expresarla en tasas, que es una
  presentación posterior, no la comparación.

**Sí la bloquea:**

- **Un módulo de transformación para la EDR.** Hoy solo hay snapshots crudos:
  el ZIP se conserva verbatim y nadie lo ha parseado. Es la única pieza de
  código faltante.
- **Una decisión metodológica previa** (ver rareza 1 abajo): año de ocurrencia
  vs. año de registro. Determina el grano al que se construye la tabla, así
  que se decide **antes** de escribir el transform, no después.

**Límite estructural, no defecto.** Una edición N contiene defunciones
*registradas* en el año N. El año de ocurrencia más reciente siempre viene
subcontado, porque sus registros tardíos caen en ediciones posteriores. Con
las ediciones 2022–2024 en mano, el año de ocurrencia 2024 todavía se está
llenando. Además el SESNSP llega a dic-2025 y la EDR a la edición 2024: **el
capítulo de conciliación siempre irá un año o más atrás que el de incidencia.**
Es una propiedad de las fuentes; comunicarla es parte del método.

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
