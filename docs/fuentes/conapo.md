# CONAPO — Proyecciones de población

- **Rol en el pipeline**: denominadores de todas las tasas por 100,000
  habitantes (Fase 2; bloqueado por ADR-002, el vintage único de proyección).
- **Estado**: ingesta implementada, **solo manual** (`observatorio ingest
  conapo --file ...`). Ver `src/observatorio/ingestion/conapo.py`.

## Vía de descarga: bloqueada por un WAF, no por falta de identificarla

El dataset **`proyecciones-de-poblacion`** (organización `conapo`, 11
recursos, de los cuales 4 sirven de denominador — ver más abajo) está en el
catálogo CKAN de datos.gob.mx, con el mismo patrón de resolución que usaba la
ingesta del SESNSP:

```
https://www.datos.gob.mx/api/3/action/package_show?id=proyecciones-de-poblacion
```

Esto en algún momento se leyó como "vía identificada, ingesta pendiente de
escribir". **No es así**: la vía en sí está bloqueada, y no por una cuestión
de IP o de disponibilidad intermitente. Re-verificado en vivo 2026-08-25 con
`curl`, variando solo el `User-Agent`:

| Cliente | User-Agent | Resultado |
| --- | --- | --- |
| `curl` (explícito) | `curl/8.0` | **403** |
| `python-requests` | `python-requests/2.31` | **403** |
| Este proyecto | `observatorio-delictivo-mx/0.1 (...)` | **403** |
| `curl` con UA de Chrome falsificado | `Mozilla/5.0 ... Chrome/120.0 ...` | 200 |

El 403 lo sirve un WAF de **Akamai** ("Access Denied", con referencia
`akamai-grn`) — un bloqueo deliberado por firma de cliente, no un error de
red ni un límite de tasa. Es el mismo patrón que bloquea a `datos.gob.mx` en
general (ver [ficha SESNSP](sesnsp.md) y `metodologia.md` §8.2): responde 200
solo a clientes que se identifican como navegador.

Este proyecto no automatiza rodeos de controles anti-bot — falsificar un
User-Agent de navegador para pasar el WAF de Akamai sería exactamente eso, el
mismo principio por el que la página oficial del SESNSP tampoco se automatiza.
Por eso `conapo.py` **no tiene vía automática**: `ingest conapo` requiere
`--file`, igual que la página oficial del SESNSP.

Consecuencia para la planeación: el bloqueador técnico (cómo traer los datos)
ya no es una incógnita — es manual, de forma permanente, salvo que CONAPO
publique un canal distinto sin este WAF. Lo que sigue pendiente de ADR-002 es
la decisión metodológica (qué vintage de proyecciones fijar para toda la
serie), no la mecánica de descarga.

## Los 4 recursos usados como denominador

Del dataset completo (11 recursos: migración, fecundidad, esperanza de vida
también incluidos) solo estos 4 entran al pipeline:

| Clave interna | Patrón de archivo | Contenido |
| --- | --- | --- |
| `municipal_quinquenal` | `pobproy_quinq1` | Población por municipio y grupos quinquenales de edad |
| `municipal_grupos_amplios` | `pobproy_ggrupos` | Población por municipio, grupos de edad amplios (0-11/12-29/30-59/60+) |
| `municipal_indicadores` | `pobproy_inddemo` | Indicadores demográficos por municipio (edad mediana, envejecimiento, dependencia) |
| `estatal_poblacion_mitad_ano` | `00_Pob_Mitad_1950_2070` | Población estatal a mitad de año, 1950-2070 |

**Trampa real al buscar estos recursos a mano en el catálogo**, verificada
2026-08-24: la etiqueta `name` de un recurso CKAN no es confiable. El recurso
rotulado "Indicadores demográficos para los municipios de México" en realidad
sirve `pobproy_ggrupos.csv` (grupos de edad amplios, no indicadores); los
indicadores de verdad están en el recurso rotulado "Proyecciones de
población, indicadores demográficos", que sirve `pobproy_inddemo.csv`. Al
descargar a mano, verifica el nombre real de archivo en la URL de descarga,
no la etiqueta que muestra la página — y pasa la clave correcta con
`--resource` si el nombre de archivo descargado no la delata solo.
