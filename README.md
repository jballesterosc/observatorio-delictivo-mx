# Observatorio Delictivo MX

Pipeline **abierto y reproducible** de datos sobre incidencia delictiva,
victimización y percepción de seguridad en México.

## Por qué existe este proyecto

El espacio de datos delictivos en México está lleno de dashboards y reportes,
pero es escaso en **infraestructura reproducible y abierta**. Este proyecto
llena ese hueco: el producto principal no es un reporte ni una gráfica, sino un
pipeline documentado y contribuible que cualquier investigadorx, periodista o
tomadorx de decisiones puede clonar y sobre el cual puede construir.

- El **reporte anual** de tendencias delictivas es la demostración insignia de
  la calidad del pipeline (inspirado en el análisis anual del UChicago Crime Lab
  para Chicago).
- El **dashboard** (32 entidades, series mensuales/trimestrales) es el
  subproducto que prueba que el pipeline corre de forma continua.
- Toda decisión de diseño se optimiza para **reproducibilidad y adoptabilidad**:
  cualquier persona debe poder clonar este repositorio y reproducir exactamente
  nuestras cifras publicadas.

## Fuentes de datos

| Fuente | Cadencia | Geografía | Naturaleza | Rol en el pipeline |
| --- | --- | --- | --- | --- |
| [SESNSP — Incidencia Delictiva](https://www.gob.mx/sesnsp/acciones-y-programas/datos-abiertos-de-incidencia-delictiva) | Mensual | Municipal | Delitos denunciados | Columna vertebral del dashboard |
| [INEGI — ENVIPE](https://www.inegi.org.mx/programas/envipe/) | Anual (sept.) | Estatal | Encuesta de victimización | Corrige la cifra negra; ancla el reporte anual |
| [INEGI — Defunciones por homicidio](https://www.inegi.org.mx/programas/mortalidad/) | Anual | Municipal | Estadísticas vitales/forenses | Conciliación contra homicidios SESNSP (rasgo distintivo) |
| [INEGI — ENSU](https://www.inegi.org.mx/programas/ensu/) | Trimestral | Urbana | Percepción de seguridad | Serie trimestral de percepción |
| [CONAPO — Proyecciones de población](https://www.gob.mx/conapo) | Anual | Estatal/municipal | Estimaciones de población | Denominadores de todas las tasas |

Cada fuente tiene una ficha técnica en [`docs/fuentes/`](docs/fuentes/) con su
URL, cadencia, diccionario de datos y rarezas conocidas.

## Arquitectura

```
Ingesta  ──►  Transformación  ──►  Servicio
(snapshots     (formato largo,      (dashboard +
 inmutables     crosswalk, tasas)    reporte anual)
 por vintage)
```

1. **Ingesta** (`src/observatorio/ingestion/`): un job por fuente, cada uno con
   su propia cadencia. Descarga el archivo crudo, calcula su hash SHA-256 y lo
   guarda como *snapshot inmutable* etiquetado con un **vintage** (fecha de
   descarga, formato `vintage=YYYY-MM-DD`). Nunca se sobreescribe nada: el
   SESNSP reexpresa meses anteriores y esa historia debe preservarse.
2. **Transformación** (`src/observatorio/transform/`): normaliza a formato
   largo (`entidad, municipio, fecha, tipo_delito, conteo, fuente, vintage`),
   aplica el crosswalk versionado de categorías, une los denominadores de
   CONAPO y calcula tasas por 100,000 habitantes. Aquí vive también la
   conciliación SESNSP↔INEGI de homicidios.
3. **Servicio** (`serving/`): el dashboard lee las tablas procesadas; el
   reporte anual es un documento parametrizado construido desde esas mismas
   tablas.

## Compromiso: libre y gratuito

Este proyecto debe poder correrse y adoptarse **sin pagar nada** — sin
niveles de pago, licencias, ni servicios hospedados de paga, ni para quien lo
mantiene ni para quien lo clona. Todo el stack lo cumple hoy (Python, polars,
DuckDB, httpx, typer, pytest, certifi, Quarto, uv: software libre o de
licencia permisiva) y **toda elección futura de dependencia o servicio se
evalúa contra este principio**. Si una pieza deja de ser gratuita, se
reemplaza; no se le pide dinero a quien adopta el proyecto.

## Contrato de reproducibilidad

- **Snapshots inmutables**: cada descarga cruda se conserva con su hash y fecha
  de descarga. `data/raw/` nunca se reescribe.
- **Manifiestos versionados**: los archivos crudos pesados no se suben a git,
  pero su `manifest.json` (SHA-256, URL, timestamp, tamaño) sí. Cualquiera
  puede verificar que su descarga coincide byte por byte con nuestro vintage.
- **Limitación conocida**: el SESNSP sobreescribe los archivos que publica, de
  modo que la URL registrada eventualmente servirá bytes distintos a los del
  manifiesto. Por eso un **espejo durable de vintages en Zenodo** es parte
  requerida del contrato — no un extra opcional. Ver
  [`docs/metodologia.md`](docs/metodologia.md#limitaciones-conocidas) para el
  estado actual.
- **Salidas deterministas**: mismos insumos → mismas tablas procesadas → mismas
  cifras en el reporte.
- **Dependencias pineadas**: `uv.lock` fija versiones exactas de todo el árbol
  de dependencias, y `.python-version` fija el intérprete.

## Inicio rápido

Requiere [uv](https://docs.astral.sh/uv/):

```bash
git clone https://github.com/jballesterosc/observatorio-delictivo-mx.git
cd observatorio-delictivo-mx
uv sync            # crea el entorno con las versiones exactas del lockfile
uv run observatorio --help
```

Comandos principales (vía `Makefile`):

```bash
make ingest-sesnsp   # descarga y snapshotea la incidencia delictiva municipal
make transform       # regenera las tablas procesadas desde data/raw/
make reproduce       # reproduce las cifras del último reporte publicado
make test            # corre la suite de validación
```

## Cómo consumir los datos

Cada tabla procesada es un archivo **parquet** bajo `data/processed/`,
regenerable en cualquier momento desde `data/raw/` con `transform` — no hace
falta un servidor ni una base de datos, se lee directo con DuckDB, polars o
pandas.

| Tabla | Ruta | Grano | Cómo se produce |
| --- | --- | --- | --- |
| Incidencia SESNSP | `data/processed/sesnsp/incidencia_municipal/vintage=YYYY-MM-DD/incidencia_municipal.parquet` | municipio × mes × categoría delictiva | `observatorio transform sesnsp` |
| Revisiones SESNSP | `data/processed/sesnsp/revisiones/de=A_a=B/` | celda revisada entre dos vintages | `observatorio diff sesnsp` |
| Tasas municipales | `data/processed/tasas/vintage=YYYY-MM-DD/tasas_municipal.parquet` | municipio × año × categoría | `observatorio transform tasas` |
| Tasas estatales | `data/processed/tasas/vintage=YYYY-MM-DD/tasas_estatal.parquet` | entidad × año × categoría | `observatorio transform tasas` |

Las tablas de tasas agregan a nivel **anual** (el mensual queda pendiente a
propósito — ver [`docs/metodologia.md`](docs/metodologia.md#4-denominadores-y-tasas))
y traen `poblacion`/`tasa` en `null`, nunca fabricados, cuando CONAPO no tiene
denominador para ese municipio (código administrativo de SESNSP sin
geografía real, o municipio de creación reciente que la proyección vigente
aún no incluye) — la columna `sin_denominador_motivo` dice por qué.

Ejemplo con DuckDB (ajusta el vintage al que tengas en `data/processed/`;
consulta `docs/USO.md` para la guía completa paso a paso):

```sql
-- tasa de homicidio doloso 2025 por entidad (agrega las modalidades:
-- el grano de la tabla las trae separadas)
SELECT entidad,
       sum(conteo) AS conteo,
       any_value(poblacion) AS poblacion,
       round(sum(conteo) / any_value(poblacion) * 100000, 1) AS tasa
FROM 'data/processed/tasas/vintage=2026-08-13/tasas_estatal.parquet'
WHERE subtipo = 'Homicidio doloso' AND "año" = 2025
GROUP BY entidad
ORDER BY tasa DESC
LIMIT 10;
```

El vintage de CONAPO usado para el denominador queda registrado en la propia
tabla (columna `vintage_conapo`) y en `docs/decisiones/002-vintage-conapo.md`
— cambia solo con una decisión deliberada, nunca en silencio entre corridas.

## Estructura del repositorio

```
docs/            metodología, fichas por fuente, registro de decisiones (ADRs)
data/raw/        snapshots inmutables por vintage (payloads fuera de git,
                 manifiestos dentro)
data/processed/  tablas tidy en parquet, 100% regenerables desde data/raw/
data/catalog/    base DuckDB derivada
crosswalks/      catálogos curados a mano (crosswalk de delitos, geografía) —
                 cambian solo vía PR revisado
src/observatorio/  paquete Python: ingesta, transformación, validación, CLI
serving/         dashboard y reporte anual (consumen las tablas procesadas)
tests/           pruebas
```

## Cómo contribuir

Las contribuciones son bienvenidas y la documentación es un entregable de
primera clase, no un pendiente. Lee [`CONTRIBUTING.md`](CONTRIBUTING.md) para:

- cómo montar el entorno y correr el pipeline,
- cómo agregar una fuente nueva,
- cómo reproducir las cifras publicadas,
- cómo proponer cambios al crosswalk de categorías delictivas.

## Estado del proyecto

Ingesta: SESNSP, INEGI EDR y CONAPO tienen módulo propio y snapshots reales en
`data/raw/`. Transformación: incidencia SESNSP (formato largo, validado),
revisiones/reexpresiones, y tasas por 100,000 habitantes (municipal y
estatal) están implementadas y corridas contra datos reales; la conciliación
SESNSP↔INEGI y el crosswalk de categorías siguen sin código. El dashboard y
el reporte anual (`serving/`) todavía no existen. Ver
[`docs/decisiones/`](docs/decisiones/) para las decisiones de alcance
pendientes y tomadas.
