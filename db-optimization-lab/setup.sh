#!/usr/bin/env bash
set -e

PG_USER="${PG_USER:-postgres}"
PG_HOST="${PG_HOST:-localhost}"
PG_PORT="${PG_PORT:-5432}"
DB="ecommerce_lab"
PSQL="psql -U $PG_USER -h $PG_HOST -p $PG_PORT"

echo "Conectando a $PG_HOST:$PG_PORT como $PG_USER"

$PSQL -c "DROP DATABASE IF EXISTS $DB;" postgres
$PSQL -c "CREATE DATABASE $DB;" postgres
echo "Base de datos '$DB' creada."

$PSQL -d $DB -f schema/01_tables.sql -q
echo "Tablas creadas."

echo "Generando datos (~4M filas, 2-3 minutos)..."
START=$(date +%s)
$PSQL -d $DB -f schema/02_seed_data.sql -q
echo "Datos generados en $(($(date +%s) - START))s."

$PSQL -d $DB -f schema/03_verify.sql