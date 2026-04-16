# DB Optimization Lab

A PostgreSQL query optimization project built to practice real database performance work:
reading execution plans, creating strategic indexes, and rewriting expensive queries.

The dataset is a simulated e-commerce database with around 4 million rows across 6 tables.
All the problems in the slow queries are intentional — the goal is to identify them,
understand why they're slow, and fix them.


## What this project covers

**Reading execution plans with EXPLAIN ANALYZE**
Every slow query in this project comes with its execution plan annotated. You'll see
what a sequential scan looks like, why a correlated subquery running 500,000 times is
catastrophic, and how to spot a sort spilling to disk.

**Strategic indexes**
Not just "add an index and hope for the best." Each index here is justified: why that
column, why that type (B-Tree vs GIN), why partial vs full, and what the before/after
plan looks like.

**Refactoring expensive queries**
Correlated subqueries rewritten as JOINs. Three separate passes over the same table
collapsed into a single CTE. NOT IN replaced with LEFT JOIN to avoid silent NULL bugs.
RANK() window functions swapped for PostgreSQL-native DISTINCT ON.

**Temporary tables and CTEs**
For multi-step report queries, materializing an intermediate result once and then
reading it multiple times is often much faster than repeating the same scan.


## Project structure

```
db-optimization-lab/
├── schema/          SQL to create tables and generate ~4M rows of test data
├── queries/         Slow queries, indexes, and optimized rewrites
├── analysis/        Notes on baseline findings, results, and lessons learned
└── scripts/         Python benchmarking script that measures before/after times
```


## How to run it

You need PostgreSQL 15 or later. Start by creating the database and loading the schema:

```bash
psql -U postgres -c "CREATE DATABASE ecommerce_lab;"
psql -U postgres -d ecommerce_lab -f schema/01_tables.sql
psql -U postgres -d ecommerce_lab -f schema/02_seed_data.sql
psql -U postgres -d ecommerce_lab -f schema/03_verify.sql
```

The seed script generates around 4.35 million rows and takes 2 to 3 minutes.
After that, run the slow queries to establish a baseline:

```bash
psql -U postgres -d ecommerce_lab -f queries/01_slow_queries.sql
```

Then apply the indexes and compare the optimized versions:

```bash
psql -U postgres -d ecommerce_lab -f queries/02_create_indexes.sql
psql -U postgres -d ecommerce_lab -f queries/03_optimized_queries.sql
```

To benchmark everything automatically:

```bash
pip install psycopg2-binary
python scripts/benchmark.py --runs 5
```

This generates a Markdown report in `analysis/02_results_summary.md` with the
median execution times and improvement percentages for each query pair.


## What the data looks like

The database simulates an online store with customers, products, orders, order line
items, categories, and reviews. No artificial indexes beyond primary keys were added
at the start — the schema reflects what a database looks like before anyone thought
about query performance.

Row counts after seeding:

- order_items: ~3,000,000 rows
- orders: 1,000,000 rows
- reviews: 800,000 rows
- customers: 500,000 rows
- products: 50,000 rows
- categories: 200 rows


## Results

Results will be filled in here after running the benchmark on Day 6.
The target is at least 80% improvement on the primary queries.


## Tech stack

PostgreSQL 15, Python 3.10, psycopg2
