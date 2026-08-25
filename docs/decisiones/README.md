# Registro de decisiones (ADRs)

Decisiones de alcance, arquitectura y metodología que condicionan el resto del
proyecto. Una decisión por archivo, numeradas: `NNN-titulo-corto.md`.

Formato mínimo por ADR:

```markdown
# ADR-NNN: Título

- **Estado**: propuesta | aceptada | reemplazada por ADR-XXX
- **Fecha**: YYYY-MM-DD

## Contexto
Qué problema o disyuntiva motiva la decisión.

## Decisión
Qué se decidió, en una frase directa.

## Consecuencias
Qué habilita, qué cierra, qué riesgos asume.
```

## Decisiones tomadas

- [**ADR-001 — Nivel geográfico de presentación**](001-nivel-geografico.md)
  (aceptada 2026-08-13): almacenamiento municipal, presentación estatal por
  defecto, municipal solo sobre un piso de confiabilidad, sin rankings
  municipales por tasa.

## Decisiones pendientes

- **ADR-002 — Vintage único de proyecciones CONAPO** para los denominadores de
  toda la serie. Bloquea además los umbrales concretos de ADR-001. La ingesta
  ya está resuelta (manual, `observatorio ingest conapo --file`; la vía
  automática está bloqueada de forma permanente por un WAF, ver
  [ficha CONAPO](../fuentes/conapo.md)) — lo pendiente es la decisión
  metodológica misma, no la mecánica de descarga.
- **ADR-003 — Año de ocurrencia vs. año de registro** en la conciliación
  SESNSP↔INEGI. Determina el grano de la tabla de conciliación, así que se
  decide **antes** de escribir el transform de la EDR. Los insumos para
  decidirlo ya están snapshoteados; ver `metodologia.md` §6 y la
  [ficha EDR](../fuentes/inegi-edr.md).
