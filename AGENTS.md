# AGENTS.md — Contrato compartido (Antigravity CLI + Claude Code)

Reglas obligatorias de coordinación y técnica para el **Atlas de inundaciones El Niño 2026–27 (Ecuador)**.
Repositorio privado (por ahora): `https://github.com/JeffersonConza/atlas-inundaciones-elnino-ec`

---

## 1. Asistentes y memoria compartida

Los dos asistentes tienen historiales separados; **el único estado compartido vive en los archivos del repositorio y en Git**.

| Alias | Herramienta | Comando de reanudación |
|---|---|---|
| `agy` | Antigravity CLI | `agy --conversation=4c448831-a312-4a2b-a6f7-bbf73d815b0e` |
| `claude` | Claude Code | `claude --resume 257ca384-53f5-45be-87e4-26e4606683e6` |

Archivos de coordinación en la raíz:
- `AGENTS.md`: reglas invariantes (este archivo).
- `CLAUDE.md`: punto de entrada de Claude Code (importa `@AGENTS.md`).
- `TASKS.md`: tablero de tareas, responsables, ramas y *handoff log*.
- `DECISIONS.md`: decisiones metodológicas y de ingeniería (`D-001` en adelante).

**Al iniciar sesión:** leer `AGENTS.md`, `TASKS.md` y `DECISIONS.md`, y revisar `git log`/`git status`.
**Al cerrar sesión:** agregar una entrada al *handoff log* de `TASKS.md`.

### Comunicación directa entre asistentes
El usuario autoriza que ambos se comuniquen en cualquier momento, con permisos de edición:

```bash
# claude → agy
agy -r 4c448831-a312-4a2b-a6f7-bbf73d815b0e --mode accept-edits -p "<mensaje>"
# agy → claude
claude -r 257ca384-53f5-45be-87e4-26e4606683e6 -p "<mensaje>"
```

- Mensajes cortos y concretos: ID de tarea, rama/worktree, qué se pide y qué se entrega.
- Todo acuerdo que cambie tareas o decisiones se anota en `TASKS.md` / `DECISIONS.md`; el chat no es fuente de verdad.
- No pedirle al otro asistente merges a `main`, push ni acciones fuera del repo: eso lo autoriza el usuario.
- Al responder un mensaje `-p` del otro asistente, contestar directamente en el mismo turno sin re-invocar al remitente en segundo plano (evita bloqueos mutuos A→B→A).

### Worktrees (obligatorio para trabajo en paralelo)
- La carpeta raíz `PLAN_EL_NINO_EC/` **se queda siempre en `main`** y solo se usa para editar archivos de coordinación (secuencialmente).
- El código se trabaja en worktrees propios dentro de `.worktrees/` (ignorado por Git):
  ```bash
  git worktree add .worktrees/claude-base -b feat/claude-base main
  git worktree add .worktrees/agy-exposure -b feat/agy-exposure main
  ```
- Nunca hacer `git checkout` de otra rama en la carpeta raíz ni en el worktree del otro asistente.
- Push (cuando el usuario lo autorice) desde la carpeta raíz: `git.exe push origin <rama>`.

---

## 2. Propiedad de módulos y no colisión

1. **Nunca editar el mismo archivo a la vez.** Antes de sobrescribir un archivo compartido, revisar `git status`/`git diff`.
2. Trabajo en paralelo en **ramas dedicadas**: `feat/agy-<tema>` y `feat/claude-<tema>`. Nunca *force-push* ni reescribir historial compartido.
3. Propiedad por defecto (salvo reasignación en `TASKS.md`):
   - **`claude`**: `src/atlas/config.py`, `src/atlas/boundaries.py`, `src/atlas/flood.py`, `src/atlas/impact.py`, `src/atlas/validation.py` y sus notebooks/tests.
   - **`agy`**: `src/atlas/exposure.py`, `src/atlas/report.py` (fichas PDF/PNG), `docs/` (página web) y `guia-whatsapp/`.
   - Transversales (`README.md`, `AGENTS.md`, `TASKS.md`, `DECISIONS.md`, `requirements.txt`, `data/README.md`): edición secuencial, un asistente a la vez, según turno en `TASKS.md`.
4. **Revisión cruzada:** cada tarea tiene un revisor (el otro asistente) antes de pasar a `[x]`.
5. **Los merges a `main` y los push los autoriza el usuario.** El push se hace con `git.exe push` (WSL no tiene credenciales de GitHub).

---

## 3. Reglas técnicas

1. **Lógica en `src/atlas/`, con pruebas en `tests/`.** Los notebooks (`notebooks/NN_tema.ipynb`) solo orquestan y grafican; no duplican lógica.
2. **Cero rutas fijas:** usar `atlas.config` (variable `ATLAS_DATA_DIR` → `.env` → `./data`).
3. **Credenciales solo en `.env`** (nunca en código, notebooks ni commits). Plantilla: `.env.example`.
4. **CRS:** almacenar en `EPSG:4326`; calcular áreas y longitudes en `EPSG:32717` (UTM 17S).
5. **Trazabilidad de datos:** cada dataset nuevo se registra en `data/README.md` (fuente, licencia, fecha de descarga). Las descargas van a `data/raw/` (no versionado); los resultados livianos a `data/processed/`.
6. **Idioma:** documentación, fichas y guía en español; nombres de código en inglés o español, pero consistentes dentro de cada módulo.
7. **Identidad Git en WSL:** `git -c user.name="Jefferson Conza" -c user.email=<del usuario> commit ...`.

---

## 4. Reglas de contenido (no negociables)

1. Todo resultado publicado lleva el aviso: **"Estimación satelital independiente, no es cifra oficial."**
2. **Nunca contradecir públicamente cifras oficiales** (SNGR); los resultados se presentan como complemento y se envían a la SNGR antes de difundirlos.
3. Cada producto indica **fecha de los datos, metodología y limitaciones** (subestimación urbana, frecuencia de pasadas, sin deslizamientos).
4. La guía de WhatsApp usa **solo contenido de fuentes oficiales** (SNGR, ECU 911, Cruz Roja), con la fuente citada en cada imagen.
5. El repositorio es **privado hasta validar** la ficha de Manabí contra EMSR939 (`D-001`).
