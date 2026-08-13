# Uso del observatorio — guía rápida del operador

Esta guía es para **usar** el pipeline, no para entender cómo está programado por
dentro. Si sabes moverte en una terminal, con esto puedes descargar los datos,
procesarlos y mirar los resultados. No necesitas leer el código.

Piensa en el pipeline como una máquina de tres pasos. Cada paso es **un comando**.

---

## Antes de empezar (una sola vez)

Todo corre con `uv`, que se encarga solo de las dependencias. No instales nada a
mano. Desde la carpeta del repositorio:

```bash
uv sync
```

Esto prepara el entorno con las versiones exactas fijadas en el proyecto. Si
`uv sync` corre sin error, ya estás listo.

Para ver todo lo que el pipeline puede hacer en cualquier momento:

```bash
uv run observatorio --help
```

Este comando es de solo lectura: no puede romper nada. Cuando olvides un comando,
empieza por aquí — la lista se actualiza sola conforme se agregan fuentes.

---

## Los dos comandos que usarás siempre

### 1. Descargar datos — `ingest`

```bash
uv run observatorio ingest sesnsp
```

Va al catálogo de datos abiertos del gobierno, descarga el archivo de incidencia
delictiva del SESNSP y lo guarda con una huella digital (el *hash*) en una carpeta
fechada bajo `data/raw/`. **Nunca sobreescribe** — cada descarga queda congelada.

- Corre esto cuando quieras datos frescos.
- Si el corte disponible viene rezagado, el comando te lo avisa.
- La fecha de la carpeta se llama *vintage* (cuándo lo bajaste), distinta del
  *corte* de los datos (hasta qué mes llegan). Las dos cosas importan.

### 2. Procesar y validar — `transform`

```bash
uv run observatorio transform sesnsp
```

Toma el archivo crudo (que viene en una forma incómoda, "ancha") y lo reordena a
una tabla limpia y "larga": una fila por lugar-mes-delito, con su conteo. En el
camino corre **todas las validaciones**. Si algo no cuadra, **se niega a escribir**
— nunca obtienes una salida corrupta en silencio.

Cuando termina bien, verás algo así:

```
✓ años vs corte:            años 2015–2025, corte 2025-12
✓ política 0-vs-null:       0 celdas nulas antes del corte, 0 pobladas después
✓ conservación de totales:  total ancho == total largo
✓ conservación de filas:    celdas no nulas == filas de hechos
✓ claves geográficas:       entidades y municipios coherentes
✓ conteos no negativos:     negativos conocidos permitidos, 0 nuevos
Tabla de hechos: .../incidencia_municipal.parquet (30,755,928 filas)
```

Todo en verde = la tabla se escribió. Un ✗ = algo cambió en la fuente y el
pipeline paró a propósito para que lo revises. Eso es el sistema funcionando,
no fallando.

**Atajo equivalente:** `make transform`.

---

## Cómo mirar los datos que produce

La salida limpia queda como un archivo *parquet* bajo `data/processed/`. Es una
tabla; solo necesitas una forma de hacerle preguntas.

La más cómoda es la terminal de **DuckDB** (el mismo motor que usa el pipeline).
Le escribes preguntas en SQL, que se lee casi como inglés:

```bash
# ábrelo desde la carpeta del repositorio: las rutas de abajo son relativas
duckdb
```

Ya adentro, por ejemplo (ajusta la fecha del vintage a la última descarga):

```sql
-- ¿cuántas filas hay en total?
SELECT count(*)
FROM 'data/processed/sesnsp/incidencia_municipal/vintage=2026-07-09/incidencia_municipal.parquet';

-- las 10 filas más altas de un delito en un estado
SELECT municipio, fecha, conteo
FROM 'data/processed/sesnsp/incidencia_municipal/vintage=2026-07-09/incidencia_municipal.parquet'
WHERE entidad = 'Jalisco' AND subtipo ILIKE '%homicidio%'
ORDER BY conteo DESC
LIMIT 10;
```

Nota: usa `ILIKE`, no `LIKE`, para buscar texto. Las categorías vienen
capitalizadas en la fuente (`Homicidio doloso`), y `LIKE` distingue mayúsculas:
`LIKE '%homicidio%'` no devuelve nada. `ILIKE` ignora la diferencia.

No tienes que memorizar SQL. Cuando quieras una pregunta nueva, pídemela y te doy
la consulta lista para copiar.

---

## El archivo que hace todo esto confiable

Abre cualquier `manifest.json` bajo `data/raw/sesnsp/` — es texto plano legible.
Muestra el hash, la URL de origen, la fecha y el corte de esos datos. **Ese
archivo es el contrato de reproducibilidad**: cualquiera puede verificar que su
descarga coincide con la tuya, byte por byte. No necesitas herramientas para
leerlo, es solo texto.

---

## Flujo típico de trabajo

```bash
uv run observatorio ingest sesnsp      # 1. bajar datos frescos
uv run observatorio transform sesnsp   # 2. procesar y validar
duckdb                                  # 3. mirar la tabla resultante
```

Eso es todo. La complejidad real está sellada detrás de estos comandos — por
diseño. Si algo en esta guía no se entiende o no funciona como dice, **el que se
arregla es este documento, no tú**: anótalo y lo corregimos. Eres el primer
usuario, así que eres la mejor prueba de si esto es realmente usable.