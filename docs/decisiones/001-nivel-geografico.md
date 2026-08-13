# ADR-001: Nivel geográfico de presentación

- **Estado**: aceptada
- **Fecha**: 2026-08-13

## Contexto

El SESNSP publica incidencia a nivel municipal (2,486 claves al corte dic-2025)
y el pipeline la guarda tal cual. Queda por decidir a qué nivel se **presentan**
las cifras, que es una decisión distinta de a qué nivel se **almacenan**.

Medición sobre el vintage 2026-07-09 (homicidio doloso, año 2025):

| Métrica | Valor |
| --- | --- |
| Municipios | 2,486 |
| Con **cero** homicidios en el año | 1,082 (44%) |
| Con 1–5 | 910 (37%) |
| Mediana por municipio | **1 al año** |
| Top 50 municipios | 50% del total nacional |
| Top 250 | 80% del total nacional |

Volatilidad interanual 2024 → 2025, por tamaño:

| Conteo 2024 | Municipios | Cambio porcentual **mediano** |
| --- | --- | --- |
| 1–5 | 920 | **100%** |
| 6–20 | 353 | 43% |
| 21–50 | 111 | 35% |
| 50+ | 102 | 31% |

El 80% de los municipios tiene ≤5 homicidios al año, y en los chicos el cambio
interanual *mediano* es de 100%. Un municipio que pasa de 2 a 4 se renderiza
como "los homicidios se duplicaron". Dividir entre un denominador poblacional
chico amplifica el efecto en vez de corregirlo: es el problema clásico de área
pequeña, donde el ruido de muestreo domina a la señal.

## Decisión

Se almacena **siempre** a nivel municipal. La presentación es **estatal por
defecto**, y la municipal se muestra solo por encima de un piso de
confiabilidad.

1. **Almacenamiento**: municipal, sin cambios. La ingesta nunca se condicionó a
   esta decisión y sigue sin condicionarse.
2. **Presentación por defecto**: estatal (32 unidades, todas con masa
   suficiente para que una tasa sea interpretable).
3. **Municipal**: visible solo si el municipio supera un umbral de población
   **y** un conteo esperado mínimo. Por debajo del piso se publican conteos
   crudos sin tasa por 100,000, o se suprime la celda de forma explícita —
   nunca se publica una tasa que el denominador no sostiene.
4. **Prohibido**: publicar rankings municipales por tasa. El encabezado
   "municipio más violento de México" es, casi siempre, un artefacto de
   población pequeña; el proyecto no lo produce.

Los valores concretos del umbral y del conteo mínimo se fijan cuando existan
denominadores CONAPO (bloqueado por ADR-002) y se documentan en
`metodologia.md` §4.

## Consecuencias

- **Habilita** un MVP estatal defendible sin esperar a resolver el problema de
  área pequeña, que es un proyecto estadístico en sí mismo.
- **Cierra** la puerta a la salida más viral y menos sostenible del dominio
  (el ranking municipal), a propósito y por escrito.
- **Asume** el costo de que el detalle municipal exista en las tablas pero no
  en las salidas publicadas mientras no haya denominadores. El dato está ahí
  para quien consulte el parquet; lo que se restringe es lo que el proyecto
  afirma en su propia voz.
- **Deja pendiente** el suavizamiento (contracción empírica de Bayes hacia la
  media estatal) como vía futura para publicar municipal de forma responsable.
  Se consideró y se pospuso: requiere método documentado y validado, y sin
  CONAPO no es implementable hoy.
