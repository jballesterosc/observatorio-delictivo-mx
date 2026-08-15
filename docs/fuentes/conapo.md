# CONAPO — Proyecciones de población

- **Rol en el pipeline**: denominadores de todas las tasas por 100,000
  habitantes (Fase 2; bloqueado por ADR-002, el vintage único de proyección).
- **Estado**: fuente identificada, ingesta pendiente.

## Vía de descarga: identificada 2026-07-09, **bloqueada desde 2026-08**

El dataset **`proyecciones-de-poblacion`** (organización `conapo`, 11
recursos) estaba en el catálogo CKAN de datos.gob.mx, con el mismo patrón de
resolución que usaba la ingesta del SESNSP:

```
https://www.datos.gob.mx/api/3/action/package_show?id=proyecciones-de-poblacion
```

**Esa vía ya no funciona.** Verificado el 2026-08-15:

| Destino | Estado |
| --- | --- |
| `datos.gob.mx/api/3/...` (CKAN, API) | **403** |
| `datos.gob.mx/dataset/proyecciones-de-poblacion` (web) | **403** |
| `gob.mx/conapo` (portal) | 200 |

No es específico de CONAPO: `datos.gob.mx` bloquea a nivel de sitio, igual que
al SESNSP (ver [ficha SESNSP](sesnsp.md) y `metodologia.md` §8.2). El portal de
CONAPO sí responde, así que existe una vía — pero **está por identificar**, y
el plan anotado en julio quedó obsoleto sin que nada fallara visiblemente.

Consecuencia para la planeación: CONAPO está en la ruta crítica del reporte
anual (sin denominadores no hay tasas), y su vía de descarga hoy es una
incógnita, no un pendiente de programar. Resolver la vía es trabajo previo a
ADR-002, porque no se puede elegir un vintage de proyecciones sin ver primero
cuáles publica CONAPO y en qué forma.
