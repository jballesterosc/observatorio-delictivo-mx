# Observatorio Delictivo MX

Pipeline **abierto y reproducible** de datos sobre incidencia delictiva,
victimización y percepción de seguridad en México.

## Por qué existe este proyecto

México tiene muchos dashboards y reportes de datos delictivos. Le falta
**infraestructura reproducible y abierta**. Este proyecto llena ese hueco.

Su producto principal no es un reporte ni una gráfica: es un pipeline
documentado y contribuible. Cualquier investigadorx, periodista o tomadorx de
decisiones puede clonar este pipeline y construir sobre él.

- El **reporte anual** de tendencias delictivas es la demostración insignia
  del pipeline. Toma como referencia el análisis anual del UChicago Crime Lab
  para Chicago.
- El **dashboard** cubre 32 entidades, con series mensuales y trimestrales.
  Es el subproducto que prueba que el pipeline corre de forma continua.
- Cada decisión de diseño prioriza **reproducibilidad y adoptabilidad**.
  Cualquier persona puede clonar este repositorio y reproducir exactamente
  las cifras publicadas.

## Fuentes de datos

| Fuente | Cadencia | Geografía | Naturaleza | Rol en el pipeline |
| --- | --- | --- | --- | --- |
| [SESNSP — Incidencia Delictiva](https://www.gob.mx/sesnsp/acciones-y-programas/datos-abiertos-de-incidencia-delictiva) | Mensual | Municipal | Delitos denunciados | Columna vertebral del dashboard |
| [INEGI — ENVIPE](https://www.inegi.org.mx/programas/envipe/) | Anual (sept.) | Estatal | Encuesta de victimización | Corrige la cifra negra y ancla el reporte anual |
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

1. **Ingesta** (`src/observatorio/ingestion/`): un job por fuente, cada uno
   con su propia cadencia. El job descarga el archivo crudo. Calcula su hash
   SHA-256. Lo guarda como *snapshot inmutable*, marcado con un **vintage**
   (la fecha de descarga, en formato `vintage=YYYY-MM-DD`). El pipeline nunca
   sobreescribe un snapshot. El SESNSP reexpresa meses anteriores, y el
   pipeline preserva esa historia completa.
2. **Transformación** (`src/observatorio/transform/`): normaliza los datos a
   formato largo (`entidad, municipio, fecha, tipo_delito, conteo, fuente,
   vintage`). Aplica el crosswalk versionado de categorías delictivas. Une
   los denominadores de CONAPO. Calcula tasas por 100,000 habitantes. Esta
   capa también incluye la conciliación SESNSP↔INEGI de homicidios.
3. **Servicio** (`serving/`): el dashboard lee las tablas procesadas. El
   reporte anual es un documento parametrizado, construido desde esas mismas
   tablas.

## Compromiso: libre y gratuito

Cualquier persona puede correr y adoptar este proyecto **sin pagar nada**. No
hay niveles de pago, licencias, ni servicios hospedados de paga. Esto aplica
tanto a quien mantiene el proyecto como a quien lo clona.

Hoy todo el stack cumple este principio: Python, polars, DuckDB, httpx,
typer, pytest, certifi, Quarto y uv son software libre o de licencia
permisiva. **El equipo evalúa toda elección futura de dependencia o servicio
contra este principio.** Si una pieza deja de ser gratuita, el equipo la
reemplaza. Nadie le pide dinero a quien adopta el proyecto.

## Contrato de reproducibilidad

- **Snapshots inmutables**: el pipeline guarda cada descarga cruda con su
  hash y su fecha de descarga. Nunca reescribe `data/raw/`.
- **Manifiestos versionados**: git no incluye los archivos crudos pesados. Sí
  incluye su `manifest.json` (SHA-256, URL, fecha, tamaño). Cualquier persona
  puede verificar que su descarga coincide, byte por byte, con nuestro
  vintage.
- **Limitación conocida**: el SESNSP sobreescribe los archivos que publica.
  Por eso, con el tiempo, la URL registrada dará bytes distintos a los del
  manifiesto. Este proyecto necesita un **espejo durable de vintages en
  Zenodo**. No es un extra opcional: es parte del contrato. Ver
  [`docs/metodologia.md`](docs/metodologia.md#limitaciones-conocidas) para el
  estado actual.
- **Salidas deterministas**: mismos insumos → mismas tablas procesadas →
  mismas cifras en el reporte.
- **Dependencias pineadas**: `uv.lock` fija versiones exactas de todo el
  árbol de dependencias. `.python-version` fija el intérprete.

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

Cada tabla procesada es un archivo **parquet** bajo `data/processed/`. El
pipeline la regenera en cualquier momento desde `data/raw/` con `transform`.
No hace falta un servidor ni una base de datos: DuckDB, polars o pandas la
leen directo.

| Tabla | Ruta | Grano | Cómo se produce |
| --- | --- | --- | --- |
| Incidencia SESNSP | `data/processed/sesnsp/incidencia_municipal/vintage=YYYY-MM-DD/incidencia_municipal.parquet` | municipio × mes × categoría delictiva | `observatorio transform sesnsp` |
| Revisiones SESNSP | `data/processed/sesnsp/revisiones/de=A_a=B/` | celda revisada entre dos vintages | `observatorio diff sesnsp` |
| Tasas municipales | `data/processed/tasas/vintage=YYYY-MM-DD/tasas_municipal.parquet` | municipio × año × categoría | `observatorio transform tasas` |
| Tasas estatales | `data/processed/tasas/vintage=YYYY-MM-DD/tasas_estatal.parquet` | entidad × año × categoría | `observatorio transform tasas` |

Las tablas de tasas agregan datos a nivel **anual**. El nivel mensual queda
pendiente, a propósito (ver
[`docs/metodologia.md`](docs/metodologia.md#4-denominadores-y-tasas)).

A veces CONAPO no tiene un denominador de población para un municipio. En ese
caso, `poblacion` y `tasa` quedan en `null`. El pipeline nunca fabrica ese
valor. Hay dos razones posibles:

- el código de municipio es una cubeta administrativa de SESNSP, sin
  geografía real, o
- el municipio es de creación reciente, y la proyección vigente de CONAPO
  todavía no lo incluye.

La columna `sin_denominador_motivo` registra cuál de las dos aplica.

Ejemplo con DuckDB. Ajusta el vintage al que tengas en `data/processed/`.
Consulta `docs/USO.md` para la guía completa, paso a paso:

```sql
-- tasa de homicidio doloso 2025 por entidad
-- (suma las modalidades: la tabla las trae separadas por fila)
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

La tabla registra el vintage de CONAPO usado para el denominador, en la
columna `vintage_conapo`. `docs/decisiones/002-vintage-conapo.md` también lo
registra. Este vintage cambia solo con una decisión deliberada. Nunca cambia
en silencio entre corridas.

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

Las contribuciones son bienvenidas. La documentación es un entregable de
primera clase, no un pendiente. Lee [`CONTRIBUTING.md`](CONTRIBUTING.md)
para:

- cómo montar el entorno y correr el pipeline,
- cómo agregar una fuente nueva,
- cómo reproducir las cifras publicadas,
- cómo proponer cambios al crosswalk de categorías delictivas.

## Estado del proyecto

**Ingesta**: SESNSP, INEGI EDR y CONAPO tienen cada uno su propio módulo, con
snapshots reales en `data/raw/`.

**Transformación**: el pipeline implementa tres piezas, y ya las corrió
contra datos reales:

- incidencia SESNSP, en formato largo y validado,
- revisiones y reexpresiones,
- tasas por 100,000 habitantes (municipal y estatal).

Todavía falta código para la conciliación SESNSP↔INEGI y para el crosswalk
de categorías.

**Servicio**: el dashboard y el reporte anual (`serving/`) todavía no
existen.

Ver [`docs/decisiones/`](docs/decisiones/) para las decisiones de alcance,
pendientes y tomadas.
