# Crosswalks y catálogos curados

Catálogos **curados a mano** que son fuente de verdad del proyecto. A
diferencia de `data/` (generado por máquina, regenerable), estos archivos
cambian **solo vía PR revisado** y su historia la lleva git.

## `delitos.csv`

Crosswalk de categorías delictivas entre fuentes (SESNSP, INEGI, ENVIPE) y la
taxonomía armonizada del proyecto.

- **Nombre de archivo estable.** El versionado vive en la columna `version`,
  no en el nombre del archivo (nada de `delitos_v2.csv`: crea ambigüedad sobre
  si reemplaza o coexiste, y duplica lo que git ya registra).
- Columnas:
  - `version` — versión del crosswalk en la que la fila entró o cambió.
  - `fuente` — fuente de origen de la categoría (`sesnsp`, `inegi_defunciones`, `envipe`).
  - `nivel_union` — nivel de la taxonomía de la fuente al que se une el mapeo.
    Para SESNSP (taxonomía de 4 niveles): `bien_juridico` / `tipo` / `subtipo`
    / `modalidad`. Declararlo explícito es obligatorio: unir al nivel
    equivocado es exactamente donde la armonización se rompe en silencio —
    p. ej. las categorías de ENVIPE suelen alinear a `tipo` o `subtipo`,
    casi nunca a `modalidad`.
  - `categoria_fuente` — categoría textual tal como aparece en la fuente.
  - `categoria_armonizada` — categoría de la taxonomía del proyecto.
  - `confianza` — `alta` / `media` / `baja`. Los mapeos `media`/`baja` nunca
    se presentan como equivalencias exactas en salidas del pipeline.
  - `notas` — justificación y caveats del mapeo.

## `anomalias_conocidas.csv`

Registro curado de anomalías **observadas en la fuente publicada** (p. ej.
conteos negativos, que no pueden ser literalmente ciertos). Los valores se
conservan tal cual en la tabla de hechos — fidelidad a la fuente, nunca se
recortan ni editan — y la validación los permite *solo* si están registrados
aquí, con advertencia visible. **Cualquier anomalía nueva en un vintage futuro
detiene la transformación**: esa es la alarma que este registro preserva.

Disciplina de honestidad por fila:

- `observacion` registra el **hecho** con certeza ("valor -1 en la fuente
  publicada; causa no determinada").
- `hipotesis` registra cualquier explicación **claramente marcada como
  hipótesis no verificada** — no publicamos historias causales que no podemos
  sostener.
- `data_cut_observado` y `vintage_observado` registran el corte y el vintage
  donde se observó (misma disciplina corte-vs-vintage que el resto del
  pipeline): una reexpresión futura puede corregir la celda, y esto permite
  distinguir "sigue anómalo" de "ya corregido" en lugar de arrastrar
  excepciones obsoletas.
- La coincidencia exige también `valor_observado`: si la celda cambia (p. ej.
  de -1 a -2), deja de estar permitida y vuelve a fallar.

## `geo/`

Catálogo geográfico (claves INEGI de entidades y municipios) usado para
normalizar claves y nombres entre fuentes.
