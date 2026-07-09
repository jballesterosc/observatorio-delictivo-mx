# data/raw — snapshots inmutables

Cada descarga cruda vive bajo `<fuente>[/<conjunto>]/vintage=YYYY-MM-DD/`
(p. ej. `sesnsp/incidencia_municipal/vintage=2026-07-09/`) con:

- el archivo tal como se descargó (bytes intactos, sin recodificar), y
- un `manifest.json` con SHA-256, URL de origen, timestamp de descarga y tamaño.

Reglas:

- **Nunca se sobreescribe ni se edita un snapshot existente.** El SESNSP
  reexpresa meses anteriores; la historia de vintages es el registro de esas
  reexpresiones.
- Los payloads están gitignoreados (pesan cientos de MB); los `manifest.json`
  sí se versionan y son el contrato de verificación. Ver la limitación sobre
  el espejo durable en `docs/metodologia.md`.
- El particionado `vintage=YYYY-MM-DD` es estilo Hive: DuckDB y polars lo leen
  nativamente como columna.
