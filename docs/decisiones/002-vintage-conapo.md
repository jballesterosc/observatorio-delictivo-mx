# ADR-002: Vintage único de proyecciones CONAPO

- **Estado**: propuesta
- **Fecha**: 2026-08-25

## Contexto

Todas las tasas del proyecto se calculan por 100,000 habitantes con
denominadores de CONAPO (`metodologia.md` §4). CONAPO no publica sus
proyecciones una sola vez: las revisa de forma irregular, y la propia
plataforma lo advierte en la página del dataset:

> Algunas bases de datos pueden incluir actualizaciones retroactivas por lo
> que la información histórica puede cambiar en actualizaciones posteriores.

Eso significa que una revisión futura puede cambiar la población que CONAPO
asigna a un año *ya transcurrido* — no solo agregar años nuevos. Si el
pipeline tomara siempre "la revisión vigente al momento de correr", dos
corridas del mismo reporte en fechas distintas podrían mostrar tasas
distintas para el mismo año histórico, sin que haya cambiado nada del delito
en sí — sería un quiebre artificial en la serie, indistinguible de una
señal real salvo que alguien recuerde que el denominador cambió. Es el mismo
riesgo de reexpresión que motiva el manejo de vintages del SESNSP (§7), pero
del lado del denominador en vez del numerador.

**Estado de la ingesta (resuelto, ver [ficha CONAPO](../fuentes/conapo.md)):**
la vía de descarga automática está bloqueada de forma permanente por un WAF
de Akamai; la ingesta es manual (`observatorio ingest conapo --file`). El
2026-08-25 se snapshotearon los 4 recursos usados como denominador, bajo
`vintage=2026-08-25`, declarando como origen
`https://www.datos.gob.mx/dataset/proyecciones-de-poblacion`:

| Clave interna | Archivo | Filas | Cobertura |
| --- | --- | --- | --- |
| `municipal_indicadores` | `pobproy_inddemo.csv` | 126,226 | 1990–2040, 2,475 municipios |
| `municipal_quinquenal` | `pobproy_quinq1.csv` | 252,451 | 1990–2040, municipio × sexo × grupo quinquenal de edad |
| `municipal_grupos_amplios` | `pobproy_ggrupos.csv` | 252,451 | 1990–2040, municipio × sexo × grupo amplio de edad |
| `estatal_poblacion_mitad_ano` | `00_Pob_Mitad_1950_2070.csv` | 711,041 | 1970–2070, entidad × sexo × edad simple |

La página del catálogo declara **una sola revisión disponible**: "Última
actualización 27 de octubre de 2025, 14:01 (UTC-05:00)" — no hay vintages
alternativos entre los que elegir hoy. La decisión no es *cuál* de varias
revisiones usar, sino **fijar esta como la vigente para todo el proyecto** y
dejar escrito el protocolo para cuando CONAPO publique la siguiente.

## Decisión

Se fija la revisión de CONAPO capturada en `vintage=2026-08-25` (metadato de
origen: actualización del 2025-10-27) como el **único denominador poblacional
para toda la serie histórica del proyecto**, mientras esta ADR no se
enmiende.

1. **Todo cálculo de tasa** (municipal o estatal, cualquier año que cubran
   SESNSP/INEGI) toma la población de estos 4 archivos bajo este vintage —
   nunca de una revisión distinta, aunque el pipeline se vuelva a correr
   meses después.
2. **Una revisión nueva de CONAPO no reemplaza esta silenciosamente.** Igual
   que un vintage del SESNSP, el snapshot `vintage=2026-08-25` es inmutable.
   Si CONAPO publica una revisión posterior, eso abre una decisión explícita
   (issue o enmienda a esta ADR) sobre si adoptarla — nunca un swap
   automático del denominador bajo series ya publicadas.
3. **Los umbrales numéricos de ADR-001** (piso de población y de conteo
   esperado para mostrar un municipio) se fijan como trabajo subsecuente,
   ahora que existen denominadores reales — no los fija esta ADR.
4. **Mecánica de unión — resuelta al escribir el transform (2026-08-25).**
   `municipal_indicadores` trae `POB_MIT_ENT` (población estatal a mitad de
   año) repetida por fila municipal; se verificó, cifra exacta para varias
   entidad × año, que coincide con sumar `estatal_poblacion_mitad_ano` por
   entidad × año. `transform/tasas.py` usa `POB_MIT_ENT` como autoritativo
   para el denominador estatal — no hace falta cargar el archivo estatal,
   mucho más grande, y `validate/tasas.py` verifica en cada corrida que
   `POB_MIT_ENT` sea constante dentro de cada entidad × año (si CONAPO
   cambiara de forma y dejara de serlo, la transformación se detiene en vez
   de promediar u ocultar la discrepancia).

## Consecuencias

- **Desbloquea** los umbrales concretos de ADR-001 y el capítulo de
  tendencias/tasas del reporte anual, ambos detenidos hasta tener
  denominadores reales.
- **Asume** que, si CONAPO revisa esta proyección más adelante, las series
  ya publicadas con el vintage 2026-08-25 no se actualizan retroactivamente
  sin una decisión explícita — el proyecto puede quedar temporalmente
  desalineado con la proyección más reciente de CONAPO, a cambio de que
  ninguna tasa histórica cambie por sorpresa.
- **Dejó pendiente, a propósito**, la mecánica exacta de unión (punto 4) y el
  valor concreto de los umbrales de ADR-001: son decisiones de
  implementación y de evidencia numérica respectivamente, no decisiones de
  vintage, y se resuelven al escribir el transform de tasas.
