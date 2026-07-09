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

## `geo/`

Catálogo geográfico (claves INEGI de entidades y municipios) usado para
normalizar claves y nombres entre fuentes.
