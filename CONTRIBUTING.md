# Guía de contribución

Gracias por tu interés en contribuir. Este proyecto es **infraestructura
primero**: la documentación, las rutas de contribución y la reproducibilidad
son entregables centrales. Si algo de esta guía no funciona tal como está
escrito, eso es un bug — abre un issue.

## Montar el entorno

Necesitas [uv](https://docs.astral.sh/uv/getting-started/installation/). Todo
lo demás (incluida la versión exacta de Python) lo resuelve el lockfile:

```bash
git clone https://github.com/jballesterosc/observatorio-delictivo-mx.git
cd observatorio-delictivo-mx
uv sync
```

`uv sync` instala las versiones **exactas** registradas en `uv.lock`. No
actualices dependencias como efecto secundario de otro cambio: los bumps de
dependencias van en PRs propios que regeneran el lockfile (`uv lock --upgrade`)
y explican el motivo.

Verifica que todo quedó bien:

```bash
uv run observatorio --help
make test
```

## Correr el pipeline

```bash
make ingest-sesnsp   # descarga el archivo vigente del SESNSP y crea un snapshot
make transform       # regenera data/processed/ desde data/raw/
```

Reglas del flujo de datos:

- **`data/raw/` es inmutable.** La ingesta solo *agrega* snapshots nuevos bajo
  `data/raw/<fuente>/vintage=YYYY-MM-DD/`. Nunca edites ni borres un snapshot
  existente; si una descarga salió mal, borra el directorio del vintage
  completo antes de que se comparta y vuelve a correr la ingesta.
- **`data/processed/` y `data/catalog/` son regenerables.** Cualquier cosa ahí
  puede destruirse y reconstruirse con `make transform`. No edites esos
  archivos a mano.
- Los payloads crudos no van a git; los `manifest.json` sí. Si tu PR toca la
  ingesta, incluye el manifiesto del vintage con el que probaste.

## Reproducir las cifras publicadas

Cada reporte publicado declara los vintages exactos de sus insumos. Para
reproducirlo:

1. Haz checkout del tag del reporte (p. ej. `git checkout reporte-2026`).
2. `uv sync` — el lockfile de ese tag fija el entorno con el que se generó.
3. Consigue los vintages declarados: verifica con los `manifest.json`
   (SHA-256) que tus archivos crudos son byte por byte los mismos. Mientras el
   espejo durable de vintages no esté en línea (ver limitación en
   [`docs/metodologia.md`](docs/metodologia.md#limitaciones-conocidas)), si el
   SESNSP ya reemplazó el archivo de la URL registrada, solicita el snapshot
   abriendo un issue.
4. `make reproduce` — regenera las tablas y las cifras del reporte. El
   resultado debe coincidir exactamente; si no coincide, es un bug de
   reproducibilidad y queremos saberlo.

## Agregar una fuente nueva

Una fuente nueva es un PR con estas piezas (usa el SESNSP como referencia):

1. **Módulo de ingesta** en `src/observatorio/ingestion/<fuente>.py`, usando la
   lógica compartida de snapshot/hash/manifiesto de `base.py`. La regla de oro:
   descargar → hashear → guardar inmutable bajo `vintage=YYYY-MM-DD/` → nunca
   sobreescribir.
2. **Ficha técnica** en `docs/fuentes/<fuente>.md`: URL oficial, cadencia,
   geografía, diccionario de datos y rarezas conocidas (encoding, cambios de
   esquema, reexpresiones retroactivas).
3. **Comando CLI** registrado en `src/observatorio/cli.py`
   (`observatorio ingest <fuente>`), y un target en el `Makefile`.
4. **Pruebas** en `tests/` que cubran al menos el parseo del formato crudo
   (con una muestra pequeña anonimizada o truncada, no el archivo completo).
5. Si la fuente introduce categorías nuevas, la entrada correspondiente en el
   crosswalk (ver abajo).

## Cambios al crosswalk de categorías

`crosswalks/delitos.csv` es un catálogo **curado a mano** y es de las piezas de
mayor riesgo del proyecto: un mapeo incorrecto corrompe silenciosamente todas
las series armonizadas.

- Los cambios van **solo vía PR revisado**, nunca generados por código.
- El archivo tiene nombre estable; el versionado vive en la columna `version`
  (la historia fina la lleva git). No crees archivos `delitos_v2.csv`.
- Toda fila lleva `confianza` (`alta` / `media` / `baja`). Los mapeos de
  confianza media o baja **nunca se presentan como equivalencias exactas** en
  salidas del pipeline; documenta en `notas` por qué el mapeo no es exacto.
- En el PR explica la fuente de la definición (documento oficial, código
  penal, catálogo del SESNSP/INEGI) que justifica el mapeo.

## Estilo y convenciones

- Código y nombres de columnas de salida en español donde el dominio lo es
  (`entidad`, `municipio`, `tipo_delito`); infraestructura genérica en inglés
  está bien.
- Commits y PRs descriptivos: qué cambia y por qué. Si el cambio afecta cifras
  publicadas o el contrato de reproducibilidad, dilo explícitamente.
- Las decisiones de alcance/arquitectura se registran como ADR en
  `docs/decisiones/` (ver el README de ese directorio).

## ¿Dudas?

Abre un issue. Preguntas sobre metodología, fuentes o cómo empezar a
contribuir son bienvenidas — que la respuesta termine mejorando esta guía es
exactamente el punto.
