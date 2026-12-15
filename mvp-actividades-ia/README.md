# Aula · Actividades IA

MVP independiente para transformar un programa de curso en actividades docentes con rúbrica, generadas por agentes de IA.

## Funcionalidades

- Inicio de sesión con cuentas de docentes (`data/users.json`, contraseñas cifradas con scrypt). Cada docente ve solo sus cursos y actividades. Crear una cuenta: `npm run create-user -- <usuario> <contraseña>` (mínimo 8 caracteres).
- Carga de PDF/DOCX del programa y creación del curso (extracción determinista, sin IA). **Zona protegida.**
- **Módulo de actividades** (en la página de cada curso): lista de actividades guardadas con su rúbrica.
  - **Crear**: wizard Tipo → Contenido → Rúbrica (este paso se omite en Recreativa) → agentes → se guarda automáticamente.
  - Cada actividad tiene tres partes separadas: **guía docente** (cómo aplicarla en clase; solo tipos con `guiaDocente: true` en el catálogo, hoy Recreativa; solo en pantalla, no va al PDF), **entregable del estudiante** (habla directo al alumno con todo el material: caso, preguntas, roles…; es lo que se exporta a PDF) y **rúbrica** (si el tipo la requiere; va al PDF). Las actividades del formato anterior se muestran con un aviso para eliminarlas y crearlas de nuevo.
  - **Exportables con plantilla UDP** (logo, «Facultad de Ingeniería y Ciencias», tipografía y espaciado comunes; `agents/activities/pdf_*.py`): **entregable del estudiante** (formato «guía de tarea» con problemas numerados, especificaciones, ejemplos en recuadro, código con numeración y condiciones de entrega; o formato «solemne» con Nombre/Rut, cuadro de puntajes, normas, Art. 50 y partes con puntaje), **rúbrica** (tabla de puntajes con subtotales por grupo, total y «Descuentos y condiciones») y **pauta de corrección** (solo pruebas, exclusiva del docente). Cada uno también en **Word (.docx)**. Los textos institucionales (normas, artículo del reglamento, descuentos habituales) están en `agents/catalog/institution.json`; las fuentes (Liberation Sans/Mono, licencia OFL) y el logo en `agents/assets/`.
  - **Escala de la rúbrica**: «Nota» (puntaje total y exigencia) o «Décimas» (máximo de 0,1 a 6,0 décimas que se suman a la nota; sin exigencia). Los descuentos y condiciones los escribe el docente (nunca un agente).
  - **Editar contenido**: el docente corrige el texto a mano sin gastar IA; el servidor revalida todo.
  - **Tope diario**: `ACTIVITY_DAILY_LIMIT` ejecuciones de agentes por docente y día (por defecto 25; 0 = sin tope).
  - Banderas por tipo en el catálogo: `pideDuracion` (Prueba, Laboratorio, Recreativa: minutos), `pideFechaEntrega` (Tarea, Investigación: fecha y hora; el sistema la agrega al PDF como última instrucción, el agente nunca escribe fechas), `consideraciones` (Tarea: normas como uso de IA o plagio, creadas por el agente según el contexto) `formato` (`tarea` o `prueba`: plantilla del PDF), `puntajePorPregunta` y `pauta` (Prueba: las partes llevan puntos que suman el total de la rúbrica y cada pregunta lleva su solución modelo, que se revisa con el Agente Revisor).
  - **Ver**: actividad completa + rúbrica, con **Descargar PDF**.
  - **Editar**: reutiliza el paso «Rúbrica» del wizard (precargado); el Agente de Rúbricas regenera la rúbrica y la actividad se mantiene.
  - **Reutilizar** (en la lista y dentro de cada actividad), sin modificar la original: **copiar tal cual** (sin IA), en el mismo curso u otro, con rúbrica e imágenes; o **versión nueva con IA**, indicando qué cambia y marcando las preguntas que deben quedar idénticas (esas las copia el código). En las pruebas el puntaje total siempre se respeta (el código reparte los puntos) y se muestra un informe de qué cambió, qué se mantiene y qué revisar. El plan de las fases siguientes está en [docs/plan-reutilizacion.md](docs/plan-reutilizacion.md).
  - **Importar PDF o Word** (en la lista de actividades): convierte una prueba o actividad hecha fuera de la app en una editable y reutilizable. La IA solo ordena el texto; lo que el archivo no traiga (pauta, puntajes, consideraciones) queda marcado y se avisa, igual que las preguntas cuyo texto no coincide con el original. La rúbrica la propone la IA. El archivo no se guarda; máximo 5 MB, 20 páginas y 24.000 caracteres; se rechaza si trae un RUT o está escaneado, y no se importan sus imágenes. No aplica a Recreativa.
  - **Mi agente** (arriba, en cualquier pantalla de actividades): se suben hasta 3 pruebas (PDF o Word) o se eligen hasta 5 actividades guardadas, y se obtiene una **guía de estilo** en reglas que el docente lee, corrige, apaga o borra. Se usa al crear y regenerar actividades; los parámetros del asistente y los puntajes totales mandan. No entrena un modelo: solo se guardan las reglas (tabla `teacher_style`), nunca los archivos, y se descartan las reglas que copien frases de los ejemplos.
  - **Logo** (en **Configuración**): se elige una vez y va en el encabezado de todos los PDF y Word del docente. Pestaña **De la plataforma** (compartidos; hoy solo el de la UDP, que es el de por defecto; se agregan en `agents/catalog/institution.json`) y pestaña **Mis logos** (hasta 6 propios, privados). El texto de la facultad no cambia.
  - **Eliminar**.
  - **Imágenes** (en «Editar contenido», dentro de cada problema o pregunta): PNG, JPG o WebP de hasta 8 MB, máximo 3 por sección y 8 por actividad, con descripción obligatoria, leyenda y tamaño. Salen en pantalla, PDF y Word. El servidor las achica a 1600 px, quita metadatos y las guarda en un bucket **privado** de Supabase Storage; la base solo guarda su ficha (`activity_images`) y el navegador las pide a la app, que verifica el dueño. Al quitarlas o borrar la actividad o el curso, se eliminan con la API de Storage (los restos de un curso borrado se limpian en la siguiente subida o eliminación). Los agentes no pueden adjuntarlas.
  - **Numeración**: las imágenes salen como «Figura 1», «Figura 2»… en pantalla, PDF y Word.
  - **Crear imagen o diagrama con IA** (en «Editar contenido»): el docente escribe lo que necesita y elige **ilustración** (modelo de imagen, ver [docs/informe-imagenes.md](docs/informe-imagenes.md); tope `IMAGE_DAILY_LIMIT`, 10 al día) o un **diagrama** de flujo o arquitectura, secuencia o clases UML. En los diagramas el agente solo describe cajas y flechas en JSON validado y el dibujo lo hace `agents/activities/diagram_*.py`.
  - **Proponer preguntas sobre esta imagen**: la IA mira la imagen del documento (la suya, sin redibujarla) y propone de 1 a 5 preguntas con respuesta esperada. El docente elige cuáles agregar. En una prueba la pregunta entra como parte nueva sin cambiar el puntaje total y su respuesta va a la pauta.
  - Ningún agente de imágenes recibe la pauta de corrección; todo cuenta en el tope diario y el docente lo revisa antes de guardar.

## Configuración (primera vez en una máquina)

```bash
cd mvp-actividades-ia
npm install
python -m pip install -r agents/requirements.txt   # pypdf, fpdf2, python-docx y psycopg
cp .env.example .env.local                          # completar DATABASE_URL, SUPABASE_URL, SUPABASE_SECRET_KEY, SESSION_SECRET y OPENROUTER_API_KEY
npm run dev -- -p 3100
```

Crear al menos una cuenta (`npm run create-user -- <usuario> <contraseña>`), abrir `http://localhost:3100` e ingresar con ella.

La persistencia se realiza en Supabase PostgreSQL. Los campos variables de cursos
y actividades se almacenan en columnas `jsonb`; `DATABASE_URL` nunca se versiona.
Aplica `supabase/migrations/20261207_initial_schema.sql` en el SQL Editor de
Supabase antes de iniciar la aplicación. Después ejecuta `python scripts/setup_storage.py`:
crea las tablas de imágenes, «Mi agente» y logos, y el bucket privado.

## Arquitectura del módulo de actividades

```
Next.js (UI + API)                          Python (agents/)
/courses/[id]/activities/new  ── POST /api/activities ──► activity_flow.py (JSON por stdin)
  wizard: contenido, tipo CREA,                              ├─ params.py      valida TODO lo del wizard
  modalidad, duración, rúbrica                               ├─ activity_agent.py  Agente de Actividades
                                                             ├─ rubric_agent.py    Agente de Rúbricas (recibe la actividad)
/courses/[id]/activities/[aid]  ◄── GET/PUT/DELETE ──────    ├─ schemas.py     esquema estricto + totales calculados
  editor + "Exportar PDF"       ◄── GET …/pdf ──────────     ├─ store.py       Supabase PostgreSQL (JSONB)
                                                             └─ pdf_export.py  PDF (fpdf2)
```

- Cada agente: rol fijo, datos del docente aislados en `<datos>`, salida JSON validada; si no cumple, se reintenta
  indicando el error; si el modelo falla, se usa el modelo de respaldo. **Nunca se inventa contenido**: si fallan, error.
- Modelo por agente en `.env.local` (`ACTIVITY_AGENT_MODEL`, `RUBRIC_AGENT_MODEL`, `FALLBACK_AGENT_MODEL`).
- Catálogo de tipos de actividad en `agents/catalog/activity_types.json` (`id`, `titulo`, `descripcion`, `instrucciones`, `requiereRubrica`):
  Prueba o Solemne, Examen, Investigación, Tarea, Laboratorio práctico (con rúbrica) y Recreativa (sin rúbrica). Examen es igual que Prueba, pero su título lo pone el sistema: «Examen de <curso>» (`tituloFijo`). Recreativa trae su lista `dinamicas` (juego de roles, preguntas de reflexión, caso, lluvia de ideas, debate, share, fichas, video y reflexión, quiz, mapa conceptual, elevator pitch); las que tienen `pidePersonas: true` piden la cantidad de personas por grupo (2–15). Editar ese JSON cambia el wizard y el contexto del agente.

## Formato de la rúbrica (JSON)

```json
{
  "escala": "nota", "puntajeTotal": 40, "exigencia": 60, "puntajeAprobacion": 24,
  "niveles": [{ "id": "N1", "nombre": "Excelente", "porcentaje": 100 }, { "id": "N2", "nombre": "Insuficiente", "porcentaje": 20 }],
  "criterios": [{ "id": "c1", "nombre": "…", "descripcion": "…", "puntaje": 12, "grupo": "Programa (opcional)", "descriptores": { "N1": "…", "N2": "…" } }],
  "descuentos": [{ "situacion": "…", "cambio": "…" }]
}
```

El docente indica solo puntaje total, exigencia, cantidad de criterios y cantidad de niveles; el Agente de Rúbricas crea niveles (nombres y %), criterios y descriptores. `puntajeTotal` y `puntajeAprobacion` los calcula el servidor; el puntaje de cada celda es `puntaje × porcentaje`.

## Pruebas

```bash
npm test                 # unitarias Python: validación, inyección, agentes (LLM simulado), aislamiento, PDF
npm run test:ui          # lógica del editor: figuras numeradas y puntajes al agregar preguntas
npm run test:http        # seguridad HTTP contra el servidor en ejecución (no consume IA)
                         #   requiere: TEST_USER, TEST_PASSWORD, TEST_COURSE_ID (y BASE_URL si no es :3100)
npm run test:live        # agentes reales en OpenRouter frente a intentos de manipulación (cuesta centavos)
```

## Recomendaciones y pendientes

Ver [docs/recomendaciones.md](docs/recomendaciones.md).

## Modelos de IA

El Agente de Actividades y el Agente de Rúbricas usan `anthropic/claude-haiku-5.5` (respaldo `openai/gpt-5.4-mini`), elegidos con un benchmark de 15 modelos, 321 corridas reales y dos jueces ciegos. Detalle, costos y trade-offs en [docs/informe-modelos.md](docs/informe-modelos.md). Para repetir la comparación: `cd agents && python -m benchmark.run_benchmark generate` (ver el informe, sección 7).

## Corrector de entregas (revisión docente)

Desde una actividad con rúbrica, abre **Corregir entrega con IA**. Sube una entrega PDF sin datos personales.
Se usa la pauta guardada en las secciones de la actividad. Si falta una respuesta, adjunta una pauta PDF
completa. La pauta adjunta reemplaza la guardada solo para esta corrección. Se lee texto seleccionable,
sin OCR ni imágenes, hasta 20 páginas y 24.000 caracteres por archivo y 4 MB entre ambos.
Verifica la anonimización antes de subirlos. Los filtros de RUT y correos no identifican todos los datos personales.

La IA propone un nivel y un comentario por criterio. El servidor calcula los puntos según el porcentaje
del nivel (sin evidencia equivale a cero). En escala de nota usa dos tramos lineales de 1 a 4 y de 4 a 7,
con el 4 en la exigencia, y redondea a un decimal. Una exigencia de 100 % requiere revisión manual.
En décimas entrega los puntos acumulados. Aplica los descuentos manualmente, revisa la pauta y ajusta
la nota y los comentarios antes de aprobar y descargar el informe de texto. La descarga es local.
El flujo no registra notas oficiales, no publica resultados y no conserva las entregas ni el borrador al salir.

### Configuración y pruebas

Además de DATABASE_URL y la configuración institucional existente de OpenRouter, el servidor requiere
GRADING_AGENT_MODEL y GRADING_RISK_APPROVED=1 en .env.local solo tras autorización formal para evaluación.
GRADING_FALLBACK_MODEL es optativo y debe estar autorizado para el mismo uso. El corrector no usa el respaldo
general. Hay un intento por modelo y rigen los límites de generación del docente. Los registros del servidor
incluyen modelo, tokens y costo cuando el proveedor informa esos valores, sin el texto enviado.

Con el entorno Python activo, ejecuta desde mvp-actividades-ia:

- `python -m unittest discover -s agents/tests -t agents -p test_grading.py` para pruebas sin consumo de IA.
  La prueba de persistencia usa el usuario reservado de pruebas en una base de desarrollo con las migraciones aplicadas.
- `RUN_LIVE_AGENT_TESTS=1 python -m unittest discover -s agents/tests -t agents -p test_live_grading.py`
  para probar una suma sintética con el proveedor habilitado. Consume créditos. Nunca usa un curso real.
