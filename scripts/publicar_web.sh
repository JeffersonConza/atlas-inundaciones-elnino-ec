#!/usr/bin/env bash
# Sincroniza docs/ hacia el repositorio público independiente de GitHub Pages
# (atlas-inundaciones-ec.github.io) sin hacer push automático (D-001 / AGENTS.md §4.2).
#
# Uso:
#   bash scripts/publicar_web.sh [--dry-run] [RUTA_DESTINO]
#
# Variable de entorno opcional (AGENTS.md §3.2):
#   ATLAS_WEB_DIR  Ruta del repositorio destino (por defecto: ../atlas-inundaciones-ec.github.io)
#
# Compatible con Git Bash (MINGW64) y WSL.

set -euo pipefail

DRY_RUN=0
DEST=""
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=1 ;;
    -h|--help)
      echo "Uso: bash scripts/publicar_web.sh [--dry-run] [RUTA_DESTINO]"
      exit 0
      ;;
    *)
      if [[ -z "$DEST" ]]; then
        DEST="$arg"
      else
        echo "Argumento inesperado: $arg" >&2
        exit 2
      fi
      ;;
  esac
done

normalize_abs_path() {
  local raw="$1"
  if command -v realpath >/dev/null 2>&1; then
    local resolved
    if resolved="$(realpath -m -- "$raw" 2>/dev/null)"; then
      if [[ "$resolved" != "/" ]]; then
        resolved="${resolved%/}"
      fi
      printf '%s\n' "$resolved"
      return 0
    fi
  fi
  # Respaldo puro en bash (p. ej. Git Bash sin GNU realpath -m)
  local abs="$raw"
  if [[ "$abs" != /* ]]; then
    abs="$PWD/$abs"
  fi
  local -a parts=() out=()
  local IFS="/"
  read -r -a parts <<< "$abs"
  local p
  for p in "${parts[@]}"; do
    case "$p" in
      ""|".") continue ;;
      "..")
        if (( ${#out[@]} > 0 )); then
          unset 'out[${#out[@]}-1]'
        fi
        ;;
      *) out+=("$p") ;;
    esac
  done
  if (( ${#out[@]} == 0 )); then
    printf '/\n'
  else
    local joined=""
    for p in "${out[@]}"; do
      joined+="/$p"
    done
    printf '%s\n' "$joined"
  fi
}

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_ROOT="$(normalize_abs_path "$SCRIPT_DIR/..")"
SRC="$REPO_ROOT/docs"
HOME_ABS=""
if [[ -n "${HOME:-}" ]]; then
  HOME_ABS="$(normalize_abs_path "$HOME")"
fi

if [[ -z "$DEST" ]]; then
  DEST="${ATLAS_WEB_DIR:-$REPO_ROOT/../atlas-inundaciones-ec.github.io}"
fi
DEST="$(normalize_abs_path "$DEST")"

# --- Guardias de seguridad del destino (antes de tocar o borrar nada) ---
if [[ "$DEST" == "/" ]]; then
  echo "ERROR: El destino no puede ser '/'." >&2
  exit 1
fi
if [[ -n "$HOME_ABS" && "$DEST" == "$HOME_ABS" ]]; then
  echo "ERROR: El destino no puede ser HOME ($HOME_ABS)." >&2
  exit 1
fi
if [[ "$DEST" == "$REPO_ROOT" ]]; then
  echo "ERROR: El destino no puede ser la raíz del repositorio ($REPO_ROOT)." >&2
  exit 1
fi
if [[ "$DEST" == "$REPO_ROOT"/* ]]; then
  echo "ERROR: El destino ($DEST) no puede estar dentro del repositorio ($REPO_ROOT)." >&2
  exit 1
fi
if [[ "$REPO_ROOT" == "$DEST"/* ]]; then
  echo "ERROR: El destino ($DEST) no puede ser un directorio ancestro del repositorio ($REPO_ROOT)." >&2
  exit 1
fi
if [[ -e "$DEST" && ! -d "$DEST" ]]; then
  echo "ERROR: El destino ($DEST) existe pero no es un directorio." >&2
  exit 1
fi
if [[ -d "$DEST" ]] && [[ -n "$(ls -A -- "$DEST" 2>/dev/null)" ]]; then
  DEST_NAME="$(basename -- "$DEST")"
  if [[ ! -e "$DEST/.git" ]]; then
    echo "ERROR: El destino ($DEST) no está vacío y no contiene .git. Abortando sin borrar nada." >&2
    exit 1
  fi
  if [[ "$DEST_NAME" != *.github.io ]]; then
    echo "ERROR: El destino ($DEST) no está vacío y su nombre ('$DEST_NAME') no termina en '.github.io'. Abortando sin borrar nada." >&2
    exit 1
  fi
fi

# --- Guardias del origen ---
if [[ ! -d "$SRC" || ! -f "$SRC/index.html" ]]; then
  echo "ERROR: No se encontró $SRC/index.html" >&2
  exit 1
fi

if [[ ! -f "$SRC/.nojekyll" ]]; then
  echo "ERROR: Falta $SRC/.nojekyll (necesario para GitHub Pages)" >&2
  exit 1
fi

# Guardia de seguridad: validar todos los *_impacto_meta.json (sintetico=false y aviso obligatorio)
REQUIRED_DISCLAIMER="Estimación satelital independiente, no es cifra oficial."
META_FILES=()
while IFS= read -r meta_path; do
  [[ -n "$meta_path" ]] && META_FILES+=("$meta_path")
done < <(find "$SRC/data" -type f -name '*_impacto_meta.json' | sort)

if (( ${#META_FILES[@]} == 0 )); then
  echo "ERROR: No se encontró ningún *_impacto_meta.json en $SRC/data. Abortando sincronización." >&2
  exit 1
fi

for meta_file in "${META_FILES[@]}"; do
  if grep -Eq '"sintetico"[[:space:]]*:[[:space:]]*true' "$meta_file"; then
    echo "ERROR: $meta_file indica 'sintetico': true. Abortando sincronización." >&2
    exit 1
  fi
  if ! grep -Fq "\"aviso\": \"$REQUIRED_DISCLAIMER\"" "$meta_file" && \
     ! grep -Eq "\"aviso\"[[:space:]]*:[[:space:]]*\"${REQUIRED_DISCLAIMER//./\\.}\"" "$meta_file"; then
    echo "ERROR: $meta_file no contiene el aviso obligatorio ('$REQUIRED_DISCLAIMER'). Abortando sincronización." >&2
    exit 1
  fi
done

FILE_COUNT="$(find "$SRC" -type f | wc -l | tr -d ' ')"
echo "Origen : $SRC ($FILE_COUNT archivos)"
echo "Destino: $DEST"

if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "[dry-run] Verificaciones OK. No se modificó ningún archivo."
  if [[ -d "$DEST" ]]; then
    echo "[dry-run] El destino existe."
  else
    echo "[dry-run] El destino aún no existe (se crearía al sincronizar)."
  fi
  exit 0
fi

mkdir -p "$DEST"

if command -v rsync >/dev/null 2>&1; then
  rsync -a --delete --exclude='.git' "$SRC/" "$DEST/"
else
  # Respaldo portable para Git Bash sin rsync: limpiar todo salvo .git y copiar
  find "$DEST" -mindepth 1 -maxdepth 1 ! -name '.git' -exec rm -rf {} +
  cp -r "$SRC/." "$DEST/"
fi

echo
echo "Sincronización completada (sin commit ni push automático)."
echo "Recordatorio D-001 / AGENTS.md §4.2: publicar solo tras revisión previa con la SNGR."
echo
echo "Siguientes pasos manuales:"
echo "  cd \"$DEST\""
echo "  git status"
echo "  git add -A"
echo "  git commit -m \"Actualizar atlas: corte YYYY-MM-DD\""
echo "  git push origin main"
