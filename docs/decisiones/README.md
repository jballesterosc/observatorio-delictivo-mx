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

## Decisiones pendientes

- **ADR-001 — Nivel geográfico del dashboard: estatal vs. municipal.**
  Determina almacenamiento, estrategia de suavizamiento y suite de validación.
  La ingesta no se bloquea por esto (siempre guardamos el dato municipal tal
  como lo publica el SESNSP); la agregación es decisión de la capa de
  transformación.
- **ADR-002 — Vintage único de proyecciones CONAPO** para los denominadores de
  toda la serie.
