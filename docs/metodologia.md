# Metodología

> **Estado: esqueleto.** Las secciones marcadas `[PENDIENTE]` se completarán
> conforme avancen las fases del proyecto. Este documento es normativo: cuando
> el código y este documento discrepen, uno de los dos tiene un bug.

## 1. Alcance y universo

`[PENDIENTE]` — Definiciones por fijar en Fase 0:

- Lista de delitos cubiertos y su definición operativa.
- Año de inicio de las series (condicionado por la "nueva metodología" del
  SESNSP, vigente desde 2015).

**Nivel geográfico — resuelto.** Almacenamiento municipal; presentación
estatal por defecto; municipal solo sobre un piso de confiabilidad; sin
rankings municipales por tasa. La evidencia (el 80% de los municipios tiene
≤5 homicidios al año, con cambio interanual mediano de 100% en los chicos) y
las consecuencias están en [ADR-001](decisiones/001-nivel-geografico.md). Los
umbrales numéricos se fijan cuando haya denominadores CONAPO (§4).

## 2. Fuentes y sus naturalezas

Cada fuente mide un fenómeno distinto y **no son intercambiables**:

| Fuente | Qué mide realmente |
| --- | --- |
| SESNSP | Carpetas de investigación abiertas (delito *denunciado y registrado*) |
| ENVIPE | Victimización declarada en encuesta (incluye delitos nunca denunciados) |
| INEGI Defunciones | Muertes clasificadas como homicidio por registros vitales/forenses |
| ENSU | Percepción subjetiva de inseguridad en zonas urbanas |
| CONAPO | Población proyectada (denominadores) |

Las fichas técnicas por fuente viven en [`docs/fuentes/`](fuentes/).

**Estado de ENVIPE (2026-08-15): sin ficha, sin ingesta.** Solo aparece en
esta tabla y en el README. Vale registrar, porque condiciona lo que el
proyecto puede comparar en confianza institucional: el módulo de percepción
de ENVIPE incluye **confianza en instituciones de seguridad y justicia**
desglosada por corporación (policía municipal, estatal, Guardia Nacional,
ministerio público, jueces...), no un solo índice genérico. No se investigó la vía de descarga ni se propuso diseño de ingesta —
corresponde a una conversación aparte con el equipo.

## 3. Crosswalk de categorías delictivas

`[PENDIENTE]` — Enfoque general ya definido:

- El crosswalk (`crosswalks/delitos.csv`) es un catálogo curado a mano,
  versionado mediante una columna `version` y revisado vía PR.
- Toda equivalencia lleva un nivel de `confianza` (`alta`/`media`/`baja`).
- Toda equivalencia declara su **nivel de unión** (`nivel_union`): el nivel de
  la taxonomía fuente al que aplica el mapeo. La taxonomía del SESNSP tiene
  cuatro niveles (bien jurídico → tipo → subtipo → modalidad) y las fuentes de
  encuesta (ENVIPE) suelen alinear a `tipo` o `subtipo`, no a `modalidad`;
  unir al nivel equivocado corrompe silenciosamente las series armonizadas.
- **Regla dura**: los mapeos de confianza media/baja nunca se presentan como
  equivalencias exactas en tablas, gráficas ni texto del reporte. Se marcan.
- Por documentar: criterios de asignación de confianza; tratamiento de
  categorías que cambian de definición a lo largo del tiempo.

## 4. Denominadores y tasas

- Todas las tasas son por 100,000 habitantes con denominadores de CONAPO.
- **Se fija un solo vintage de proyecciones CONAPO para toda la serie**
  ([ADR-002](decisiones/002-vintage-conapo.md), propuesta). Mezclar vintages
  de proyección introduce quiebres artificiales en las tasas.
- Ingesta ya resuelta, solo manual (`observatorio ingest conapo --file`): el
  dataset `proyecciones-de-poblacion` del CKAN de datos.gob.mx existe, pero el
  sitio bloquea con un WAF a cualquier cliente que no sea un navegador (ver
  [ficha CONAPO](fuentes/conapo.md)).
- **Transform implementado** (`transform/tasas.py`, `observatorio transform
  tasas`): incidencia SESNSP ÷ denominador CONAPO, grano **anual** por ahora.
  Mensual queda pendiente a propósito: requeriría elegir un método de
  interpolación de la población entre años (elcri.men usa spline cúbico desde
  cada 1° de julio; ONC no documenta el suyo) — una decisión metodológica
  real, no un default a asumir en silencio.
- **Comparado contra tres fuentes de referencia (2026-08-25)** antes de
  escribir el transform, para no inventar metodología: **elcri.men**, cuyo
  código fuente real (no solo su página) resultó usar los mismos dos archivos
  de CONAPO que este proyecto — se verificaron cifras exactas contra su fuente
  directa, no solo el nombre del dataset. **ONC** confirma en su nota
  metodológica el mismo principio (carpetas ÷ proyección CONAPO × 100,000)
  sin especificar el producto exacto de CONAPO. **México Evalúa** no se pudo
  verificar de primera mano (su PDF de metodología dio 403); lo reportado por
  fuentes secundarias — que usan CONAPO 2015–2019 pero cambian a estimaciones
  de INEGI (Marco de Muestreo de Viviendas) para 2020–2025 — se deja anotado
  como no confirmado, no como adoptado ni descartado.
- **Huecos de denominador reales, no fabricados.** SESNSP trae 11 claves de
  municipio sin población CONAPO en el vintage vigente: 8 son cubetas
  administrativas propias de SESNSP sin geografía real ("No Especificado",
  "Otros Municipios"), y 3 son municipios reales de creación reciente que la
  proyección de CONAPO todavía no incorpora (Villa de Pozos, S.L.P.; Eldorado
  y Juan José Ríos, Sinaloa). Ninguno recibe una tasa fabricada: el transform
  conserva el conteo crudo y marca `sin_denominador_motivo` con la razón.
- Por documentar: tratamiento de municipios de población muy pequeña (umbral
  mínimo de población y/o suavizamiento para rankings) — ADR-001, ahora
  desbloqueado con denominadores reales en mano.

## 5. Cifra negra

`[PENDIENTE]` — La incidencia del SESNSP subestima el delito real porque solo
captura lo denunciado y registrado. La ENVIPE estima la *cifra negra*
(proporción de delitos no denunciados o sin carpeta de investigación) a nivel
estatal y por tipo de delito.

Por documentar: qué series se ajustan por cifra negra y cómo; cómo se
comunica la incertidumbre del ajuste; qué series se publican *sin* ajustar y
con qué advertencia.

## 6. Conciliación SESNSP ↔ INEGI de homicidios

`[PENDIENTE]` — Rasgo analítico distintivo del proyecto, diseñado desde el
inicio como salida central del pipeline (no un agregado tardío).

Los homicidios dolosos del SESNSP (carpetas de investigación) y las
defunciones por homicidio del INEGI (registros vitales/forenses) divergen de
forma sistemática: unidades de conteo distintas (carpetas vs. víctimas),
momentos de registro distintos, criterios de clasificación distintos.

Que esta conciliación sea necesaria no es especulación: el corte dic-2025 del
SESNSP contiene celdas municipales con conteo **-1** — un valor publicado que
no puede ser literalmente cierto (ver anomalías conocidas, §7) — evidencia
concreta de que las cifras del SESNSP son artefactos administrativos, no
verdad de campo.

**Resuelto (2026-08-15), tras inspeccionar los snapshots de la EDR:**

- **Definición de cada serie.** SESNSP: subtipo `Homicidio doloso` de su propia
  taxonomía. INEGI: `tipo_defun=2` ("Homicidio (Agresión)") y/o CIE-10
  X850–Y099. Ambas son clasificaciones **nativas y oficiales** de su fuente, de
  modo que la comparación no depende de armonizar taxonomías: no hace falta
  poblar `crosswalks/delitos.csv` para este capítulo. Sí hace falta registrar
  la selección de códigos de INEGI como filas del crosswalk, con su
  `nivel_union` y `confianza`.
- **Insumos disponibles.** Los microdatos traen fecha de ocurrencia
  (`anio_ocur`, `mes_ocurr`) *y* de registro (`anio_regis`, `mes_regis`), más
  las tres variantes geográficas (`_ocurr`, `_regis`, `_resid`). El rezago de
  registro puede tratarse con propiedad, no aproximarse.
- **La conciliación no depende de CONAPO ni de ADR-002**: compara conteos
  contra conteos. Las tasas son una presentación posterior.

**Pendiente, y en este orden:**

1. **ADR-003 — año de ocurrencia vs. año de registro.** Es la decisión central
   y determina el grano de la tabla, así que se toma **antes** de escribir el
   transform. Ver la rareza 1 de la [ficha EDR](fuentes/inegi-edr.md): de los
   32,252 homicidios registrados en 2023, 30,905 ocurrieron ese año y el resto
   arrastra una cola de décadas, con 156 de año desconocido.
2. Módulo de transformación de la EDR (la única pieza de código faltante).
3. Métricas de divergencia publicadas y su interpretación.
4. Reglas de cuándo la divergencia es señal de problema de datos vs. diferencia
   metodológica esperada.

**Límite que el capítulo debe declarar.** Una edición contiene defunciones
registradas en ese año, así que el año de ocurrencia más reciente siempre viene
subcontado. Con ediciones 2022–2024 y el SESNSP hasta dic-2025, la conciliación
va estructuralmente un año o más atrás que la incidencia.

## 7. Revisiones retroactivas y vintages

El SESNSP **reexpresa meses anteriores**: el archivo publicado cada mes puede
cambiar cifras de todo el histórico. El pipeline lo maneja así:

- Cada descarga se guarda como snapshot inmutable bajo
  `data/raw/<fuente>/vintage=YYYY-MM-DD/` con un `manifest.json` (SHA-256,
  URL, timestamp, tamaño). Nada se sobreescribe jamás.
- Toda tabla procesada lleva su columna `vintage`, de modo que cualquier cifra
  publicada traza hasta el archivo fuente exacto del que salió.
- La reexpresión se **mide**, con `observatorio diff sesnsp --desde <A>
  --hasta <B>`. El comando compara dos tablas de hechos ya procesadas al grano
  de celda (`municipio_clave × fecha × subtipo × modalidad`) y escribe una
  tabla de revisiones bajo `data/processed/sesnsp/revisiones/`.

  Tres reglas lo mantienen honesto:

  1. **Comparar, nunca corregir.** Una revisión es un hecho nuevo, no un
     arreglo de la tabla anterior; ninguna tabla de hechos se modifica.
  2. **Solo lee tablas procesadas**; no descarga nada.
  3. **Tres clases separadas** — `cambiada`, `nueva`, `desaparecida`. Una celda
     que la fuente borra es un evento distinto de una que cambia de valor.
     Sumarlas esconde justo lo que interesa. Por la misma razón la tabla
     conserva `conteo_antes` nulo para una celda nueva: "no existía" y "existía
     en cero" son afirmaciones distintas.

- `[PENDIENTE]` — umbral a partir del cual una reexpresión amerita alerta, y
  publicación periódica de la serie de revisiones. Requiere ≥2 vintages para
  calibrarse con datos reales.

**Por qué esto importa más de lo que parece.** Los tableros del dominio
muestran la cifra vigente y pisan la de ayer, así que estructuralmente no
pueden responder "¿qué decía la cifra oficial de marzo de 2024 en marzo de
2024?". Los snapshots inmutables por vintage y la columna `vintage` en cada
fila hacen que este proyecto sí pueda. Un vintage no capturado **no es
reconstruible después**: cuando el SESNSP publica el corte siguiente, lo que
decía el anterior se pierde salvo que alguien lo haya guardado.

**Anomalías conocidas en la fuente.** Los valores publicados se conservan tal
cual en las tablas de hechos — fidelidad a la fuente — incluso cuando son
literalmente imposibles (p. ej. conteos negativos: el corte dic-2025 trae dos
celdas con -1). Cada anomalía conocida se registra en
`crosswalks/anomalias_conocidas.csv` con la celda exacta, el valor observado,
el corte y vintage donde se observó, la **observación como hecho** y cualquier
explicación **como hipótesis claramente marcada** — no publicamos historias
causales que no podemos sostener. La validación permite, con advertencia
visible, solo las anomalías registradas; **cualquier anomalía nueva en un
vintage futuro detiene la transformación**. Registrar corte/vintage de
observación permite distinguir después "sigue anómalo" de "ya corregido por
una reexpresión", en vez de arrastrar excepciones obsoletas.

## 8. Limitaciones conocidas

### 8.1 El contrato de verificación depende de un espejo durable (sin resolver)

Los manifiestos versionados en git (SHA-256 + URL + fecha) permiten verificar
que una descarga coincide byte por byte con nuestro vintage **solo mientras el
SESNSP siga sirviendo ese mismo archivo**. Como el SESNSP sobreescribe sus
archivos publicados al reexpresar, la URL registrada eventualmente servirá
bytes distintos a los del manifiesto — y en ese momento "clona y verifica"
deja de funcionar en silencio para vintages viejos.

**Resolución requerida (no opcional): un espejo durable de vintages en
Zenodo**, donde vivan los bytes crudos de cada snapshot, referenciado desde
los manifiestos. El espejo es parte del contrato de reproducibilidad, no un
extra. **La elección es Zenodo específicamente** — preservación académica de
datos, gratuita tanto para hospedar como para descargar — porque mantiene el
contrato de reproducibilidad gratuito para todo el mundo, en línea con el
compromiso "libre y gratuito" del README; un bucket S3 a esa escala no lo
sería. El espejo es lo que preserva los vintages después de que el SESNSP
sobreescribe los archivos reexpresados, y Zenodo es la opción que mantiene
esa garantía gratuita a perpetuidad. **Estado actual: pendiente de
implementar.** Mientras tanto:

- El contrato completo (verificación byte por byte de cualquier vintage
  histórico) solo está garantizado para quien conserve los snapshots locales.
- Quien necesite un vintage que el SESNSP ya reemplazó puede solicitarlo vía
  issue; los mantenedores conservan todos los snapshots.
- Ninguna comunicación del proyecto debe prometer verificación byte por byte
  de vintages históricos "desde la fuente" hasta que el espejo exista.

### 8.2 La única vía de descarga automatizable rezaga meses — y desde 2026-08-13, el catálogo la bloquea

**Actualización 2026-08-13.** El API del CKAN de datos.gob.mx responde **403
Forbidden**, incluido `site_read` (el endpoint trivial de salud): es un bloqueo
a nivel de sitio, no algo específico de nuestro dataset. El 2026-07-09
funcionaba. Consecuencias:

- El resolutor vía `package_show` dejó de funcionar. La ingesta ahora cae a un
  **sondeo directo de nombres** contra `repodatos.atdt.gob.mx`, que sigue
  sirviendo los CSV abiertamente (200). Es la misma URL que el catálogo
  publica; no se rodea ningún control de acceso.
- El sondeo es epistémicamente **más débil** que el catálogo: entrega *el corte
  más nuevo que encontró*, no *el corte vigente según el catálogo*. El
  manifiesto lo registra con `method: "repodatos_sondeo"` y un
  `resolution_caveat` explícito, para que un análisis posterior no lea esa
  cifra como si el catálogo la hubiera confirmado.
- **El rezago no mejoró**: al 2026-08-13, `IDM_NM_ene26.csv` … `IDM_NM_jun26.csv`
  siguen devolviendo 503 en repodatos. El corte más nuevo automatizable sigue
  siendo `dic25`, el mismo que hace un mes. Restaurar la automatización **no**
  produce un vintage nuevo: para eso hace falta `--file`.

El resto de esta sección sigue vigente:

La página oficial del SESNSP está detrás de un challenge anti-bot de
JavaScript. Este proyecto **no automatiza su evasión** — sería frágil,
adversarial y una base legalmente gris para infraestructura cuyo valor es ser
confiable y adoptable. La vía automatizable es el espejo CKAN de
datos.gob.mx, y ese espejo **rezaga meses** respecto a la página oficial (al
2026-07-09: corte dic-2025 en el espejo vs. ~may-2026 en la página).

Consecuencias, dichas sin maquillaje:

- La cadencia de refresco automático del dashboard es "cuando el espejo CKAN
  se actualice", **no** mensual. Un dashboard alimentado solo por la vía
  automática puede ir meses atrás sin que nada falle visiblemente.
- Los cortes frescos requieren intervención manual: descargar el archivo
  desde la página oficial en un navegador y snapshotearlo con
  `observatorio ingest sesnsp --file <archivo>` — entra al mismo flujo de
  hash/manifiesto y es un vintage de primera clase.
- La ingesta advierte cuando el corte descargado está rezagado respecto a la
  fecha actual.

Mejor que quien adopte el proyecto lea esto aquí a que descubra que su
dashboard lleva meses silenciosamente desactualizado.

### 8.3 Otras limitaciones

`[PENDIENTE]` — al menos: cifra negra (sec. 5); no comparabilidad entre
fuentes (sec. 2); ruido de municipios pequeños (sec. 4); cambios de
metodología del SESNSP previos a 2015; rezago de registro de defunciones
INEGI.

## 9. Registro de decisiones

Las decisiones de alcance y arquitectura con consecuencias metodológicas se
documentan como ADRs en [`docs/decisiones/`](decisiones/).
