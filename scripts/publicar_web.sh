#!/usr/bin/env bash
# Sincroniza docs/ hacia el repositorio público independiente de GitHub Pages
# (atlas-inundaciones-ec.github.io) sin hacer push automático (D-001 / AGENTS.md §4.2).
#
# Uso:
#   bash scripts/publicar_web.sh [--dry-run] [RUTA_DESTINO]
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

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
SRC="$REPO_ROOT/docs"

if [[ -z "$DEST" ]]; then
  case "$(uname -s)" in
    MINGW*|MSYS*|CYGWIN*)
      DEST="/c/Users/jconza/Documents/atlas-inundaciones-ec.github.io"
      ;;
    *)
      DEST="/mnt/c/Users/jconza/Documents/atlas-inundaciones-ec.github.io"
      ;;
  esac
fi

if [[ ! -d "$SRC" || ! -f "$SRC/index.html" ]]; then
  echo "ERROR: No se encontró $SRC/index.html" >&2
  exit 1
fi

if [[ ! -f "$SRC/.nojekyll" ]]; then
  echo "ERROR: Falta $SRC/.nojekyll (necesario para GitHub Pages)" >&2
  exit 1
fi

# Guardia de seguridad: nunca sincronizar datos sintéticos (D-009)
META="$SRC/data/manabi_impacto_meta.json"
if [[ -f "$META" ]] && grep -Eq '"sintetico"[[:space:]]*:[[:space:]]*true' "$META"; then
  echo "ERROR: $META indica 'sintetico': true. Abortando sincronización." >&2
  exit 1
fi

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
