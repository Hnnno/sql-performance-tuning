#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

PG_USER="${PG_USER:-postgres}"
PG_HOST="${PG_HOST:-localhost}"
PG_PORT="${PG_PORT:-5432}"
DB="${PG_DB:-ecommerce_lab}"
FORCE=0

usage() {
    cat <<EOF
Uso: $(basename "$0") [--force]

Crea la base '$DB', aplica el schema y carga el seed.

  --force    Omite la confirmación antes de DROP DATABASE
  -h, --help Muestra esta ayuda
EOF
}

for arg in "$@"; do
    case "$arg" in
        --force) FORCE=1 ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            echo "Argumento desconocido: $arg" >&2
            usage >&2
            exit 1
            ;;
    esac
done

PSQL=(psql -U "$PG_USER" -h "$PG_HOST" -p "$PG_PORT" -v ON_ERROR_STOP=1)

echo "Conectando a $PG_HOST:$PG_PORT como $PG_USER"

if [[ "$FORCE" -ne 1 ]]; then
    if [[ ! -t 0 ]]; then
        echo "DROP DATABASE requiere confirmación. Reejecutá con --force en modo no interactivo." >&2
        exit 1
    fi
    read -r -p "Esto eliminará la base '$DB' si existe. ¿Continuar? [y/N] " reply
    case "$reply" in
        y|Y|yes|YES) ;;
        *)
            echo "Operación cancelada."
            exit 1
            ;;
    esac
fi

"${PSQL[@]}" -d postgres -c "DROP DATABASE IF EXISTS $DB WITH (FORCE);"
"${PSQL[@]}" -d postgres -c "CREATE DATABASE $DB;"
echo "Base de datos '$DB' creada."

"${PSQL[@]}" -d "$DB" -f "$SCRIPT_DIR/schema/01_tables.sql" -q
echo "Tablas creadas."

echo "Generando datos (~4M filas, 2-3 minutos)..."
START=$(date +%s)
"${PSQL[@]}" -d "$DB" -f "$SCRIPT_DIR/schema/02_seed_data.sql" -q
echo "Datos generados en $(($(date +%s) - START))s."

"${PSQL[@]}" -d "$DB" -f "$SCRIPT_DIR/schema/03_verify.sql"
