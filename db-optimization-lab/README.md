# DB Optimization Lab

Proyecto de optimización de consultas en PostgreSQL sobre una base de datos simulada
de e-commerce con alrededor de 4 millones de filas distribuidas en 6 tablas.
Todos los problemas en las queries lentas son intencionales — el objetivo es
identificarlos, entender por qué son lentos y corregirlos.


## Qué cubre este proyecto

**Lectura de planes de ejecución con EXPLAIN ANALYZE**
Cada query lenta incluye su plan de ejecución anotado. Se trabaja con sequential scans,
subconsultas correlacionadas que se ejecutan cientos de miles de veces, y sorts que
se desbordan a disco.

**Índices estratégicos**
Cada índice está justificado: por qué esa columna, por qué ese tipo (B-Tree vs GIN),
por qué parcial en lugar de completo, y cómo cambia el plan antes y después.
`queries/02_create_indexes.sql` crea **8 índices** (más la extensión `pg_trgm`).

**Refactorización de queries costosas**
Subconsultas correlacionadas reescritas como JOINs. Tres pasadas separadas sobre la
misma tabla colapsadas en un solo CTE. NOT IN reemplazado con LEFT JOIN para evitar
bugs silenciosos con NULLs. Window functions con RANK() cambiadas por DISTINCT ON,
manteniendo el mismo top 200 global.

**Tablas temporales y CTEs**
Para queries de reporte en múltiples pasos, materializar un resultado intermedio una
sola vez y leerlo varias veces es considerablemente más rápido que repetir el mismo scan.


## Estructura del proyecto

```
db-optimization-lab/
├── schema/          SQL para crear las tablas y generar ~4M filas de datos de prueba
├── queries/         Queries lentas, índices y versiones optimizadas
├── analysis/        Notas sobre el baseline, resultados y lecciones aprendidas
├── scripts/         Script de benchmarking en Python para medir tiempos antes/después
├── tests/           Tests de parseo, equivalencia y formateo del reporte
└── requirements.txt Dependencias de Python con versiones fijadas
```


## Cómo ejecutarlo

Se necesita PostgreSQL 15 o superior y Python 3.10+. Instalar dependencias:

```bash
pip install -r requirements.txt
```

Crear la base de datos y cargar el schema:

```bash
psql -U postgres -c "CREATE DATABASE ecommerce_lab;"
psql -U postgres -d ecommerce_lab -f schema/01_tables.sql
psql -U postgres -d ecommerce_lab -f schema/02_seed_data.sql
psql -U postgres -d ecommerce_lab -f schema/03_verify.sql
```

O usar el script de setup, que resuelve las rutas respecto de su propio directorio,
pide confirmación antes de `DROP DATABASE` y acepta `--force` para omitirla:

```bash
./setup.sh
./setup.sh --force
```

`schema/01_tables.sql` intenta crear `pg_stat_statements`. Si la extensión no está en
`shared_preload_libraries`, el setup informa el aviso y continúa.

El seed usa `setseed(0.42)` para ser reproducible, tarda entre 2 y 3 minutos y deja
`status`, `created_at`, `shipped_at`, `delivered_at` y `total_amount` coherentes con
`order_items`. Después de eso, ejecutar las queries lentas para establecer el baseline:

```bash
psql -U postgres -d ecommerce_lab -f queries/01_slow_queries.sql
```

Luego aplicar los índices y comparar las versiones optimizadas:

```bash
psql -U postgres -d ecommerce_lab -f queries/02_create_indexes.sql
psql -U postgres -d ecommerce_lab -f queries/03_optimized_queries.sql
```

Para hacer el benchmark automáticamente, midiendo las queries lentas sin índices y
las optimizadas después de aplicar `02_create_indexes.sql`:

```bash
python scripts/benchmark.py --runs 5 --manage-indexes --explain
```

El script descarta una corrida de warmup, registra los índices de `pg_indexes` en el
reporte y verifica que cada par lento/optimizado devuelva el mismo resultado.
Sin `--manage-indexes` mide el estado actual de la base y usa `--order` (`alternate`
por defecto). Con `--manage-indexes` mide en dos fases: por defecto primero las
lentas sin índices y después las optimizadas con índices. `--order fast-first`
invierte esas fases. Si la corrida se interrumpe después de borrar los índices,
el script intenta restaurarlos.

Genera un reporte en `analysis/02_results_summary.md` con los tiempos medianos
y el porcentaje de mejora por par de queries.


## Los datos

La base simula una tienda online con clientes, productos, órdenes, ítems de orden,
categorías y reseñas. No se agregaron índices más allá de las primary keys al inicio,
lo que refleja cómo queda una base antes de que alguien piense en performance.

Conteo de filas después del seed:

- order_items: ~3.000.000 filas
- orders: 1.000.000 filas
- reviews: 800.000 filas
- customers: 500.000 filas
- products: 50.000 filas
- categories: 200 filas


## Resultados

Se completan acá después de correr el benchmark.
El objetivo es al menos 80% de mejora en las queries principales.


## Stack

PostgreSQL 15, Python 3.10, psycopg2
