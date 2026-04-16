#!/usr/bin/env python3
"""
DB Optimization Lab — Día 6
Archivo: scripts/benchmark.py

Mide el tiempo promedio de cada query (lenta vs optimizada)
y genera un reporte comparativo en Markdown.

Uso:
    pip install psycopg2-binary
    python scripts/benchmark.py --runs 5
"""

import argparse
import time
import statistics
import os
from datetime import datetime

try:
    import psycopg2
    import psycopg2.extras
except ImportError:
    print("❌ Falta psycopg2. Instalá con: pip install psycopg2-binary")
    raise SystemExit(1)

# ----------------------------------------------------------------
# Configuración de conexión — ajustar según tu entorno
# ----------------------------------------------------------------
DB_CONFIG = {
    "host":     os.getenv("PG_HOST",     "localhost"),
    "port":     int(os.getenv("PG_PORT", "5432")),
    "dbname":   os.getenv("PG_DB",       "ecommerce_lab"),
    "user":     os.getenv("PG_USER",     "postgres"),
    "password": os.getenv("PG_PASSWORD", ""),
}

# ----------------------------------------------------------------
# Queries a medir: (id, label, sql)
# ----------------------------------------------------------------
QUERIES = [
    # ---- QUERY 1 ----
    (
        "Q1_slow",
        "Q1: Subconsultas correlacionadas (SLOW)",
        """
        SELECT c.customer_id, c.full_name,
            (SELECT COUNT(*) FROM orders o WHERE o.customer_id = c.customer_id) AS total_orders,
            (SELECT COALESCE(SUM(o.total_amount),0) FROM orders o WHERE o.customer_id = c.customer_id) AS ltv
        FROM customers c
        WHERE c.country = 'AR' AND c.is_active = TRUE
        ORDER BY ltv DESC LIMIT 100
        """,
    ),
    (
        "Q1_fast",
        "Q1: JOIN + GROUP BY (OPTIMIZED)",
        """
        SELECT c.customer_id, c.full_name,
            COALESCE(agg.total_orders,0) AS total_orders,
            COALESCE(agg.lifetime_value,0) AS ltv
        FROM customers c
        LEFT JOIN (
            SELECT customer_id, COUNT(*) AS total_orders, SUM(total_amount) AS lifetime_value
            FROM orders GROUP BY customer_id
        ) agg ON agg.customer_id = c.customer_id
        WHERE c.country = 'AR' AND c.is_active = TRUE
        ORDER BY ltv DESC NULLS LAST LIMIT 100
        """,
    ),
    # ---- QUERY 3 ----
    (
        "Q3_slow",
        "Q3: 3 subconsultas sobre orders (SLOW)",
        """
        SELECT sub_total.customer_id, sub_total.full_name,
               sub_total.total_orders, sub_avg.avg_order_value, sub_last.last_order_date
        FROM (
            SELECT c.customer_id, c.full_name, COUNT(o.order_id) AS total_orders
            FROM customers c LEFT JOIN orders o ON o.customer_id = c.customer_id
            WHERE o.status = 'delivered' GROUP BY c.customer_id, c.full_name
        ) sub_total
        JOIN (SELECT customer_id, AVG(total_amount) AS avg_order_value FROM orders
              WHERE status = 'delivered' GROUP BY customer_id) sub_avg
            ON sub_avg.customer_id = sub_total.customer_id
        JOIN (SELECT customer_id, MAX(created_at) AS last_order_date FROM orders
              WHERE status = 'delivered' GROUP BY customer_id) sub_last
            ON sub_last.customer_id = sub_total.customer_id
        ORDER BY sub_total.total_orders DESC LIMIT 50
        """,
    ),
    (
        "Q3_fast",
        "Q3: CTE una sola pasada (OPTIMIZED)",
        """
        WITH delivered_orders AS (
            SELECT customer_id,
                   COUNT(*) AS total_orders,
                   AVG(total_amount) AS avg_order_value,
                   MAX(created_at) AS last_order_date
            FROM orders WHERE status = 'delivered'
            GROUP BY customer_id
        )
        SELECT c.customer_id, c.full_name,
               d.total_orders,
               ROUND(d.avg_order_value::NUMERIC, 2) AS avg_order_value,
               d.last_order_date
        FROM customers c
        JOIN delivered_orders d ON d.customer_id = c.customer_id
        ORDER BY d.total_orders DESC LIMIT 50
        """,
    ),
    # ---- QUERY 6 ----
    (
        "Q6_slow",
        "Q6: RANK() window function (SLOW)",
        """
        SELECT * FROM (
            SELECT order_id, customer_id, total_amount, status, created_at,
                   RANK() OVER (PARTITION BY customer_id ORDER BY total_amount DESC) AS rank_by_value
            FROM orders
            WHERE status IN ('delivered', 'shipped')
        ) ranked WHERE rank_by_value = 1
        ORDER BY total_amount DESC LIMIT 200
        """,
    ),
    (
        "Q6_fast",
        "Q6: DISTINCT ON (OPTIMIZED)",
        """
        SELECT DISTINCT ON (customer_id) order_id, customer_id, total_amount, status, created_at
        FROM orders
        WHERE status IN ('delivered', 'shipped')
        ORDER BY customer_id, total_amount DESC
        LIMIT 200
        """,
    ),
]


def measure_query(conn, sql: str, runs: int) -> dict:
    """Ejecuta la query `runs` veces y devuelve estadísticas de tiempo (ms)."""
    times = []
    with conn.cursor() as cur:
        for _ in range(runs):
            # Limpiar caché de shared buffers entre runs (requiere superuser en prod)
            # cur.execute("SELECT pg_prewarm('orders', 'buffer')") — opcional
            t0 = time.perf_counter()
            cur.execute(sql)
            cur.fetchall()
            elapsed_ms = (time.perf_counter() - t0) * 1000
            times.append(elapsed_ms)
            conn.rollback()  # no queremos acumular estado

    return {
        "min":    round(min(times), 1),
        "max":    round(max(times), 1),
        "mean":   round(statistics.mean(times), 1),
        "median": round(statistics.median(times), 1),
    }


def run_benchmarks(runs: int) -> list[dict]:
    print(f"\n🔬 Iniciando benchmark ({runs} runs por query)...")
    print(f"📡 Conectando a {DB_CONFIG['dbname']}@{DB_CONFIG['host']}\n")

    results = []
    conn = psycopg2.connect(**DB_CONFIG)

    for query_id, label, sql in QUERIES:
        print(f"  ⏳ {label}...")
        stats = measure_query(conn, sql, runs)
        results.append({"id": query_id, "label": label, "stats": stats})
        print(f"     → median: {stats['median']} ms  |  mean: {stats['mean']} ms")

    conn.close()
    return results


def compute_improvement(slow_median: float, fast_median: float) -> str:
    if slow_median == 0:
        return "N/A"
    improvement = ((slow_median - fast_median) / slow_median) * 100
    return f"{improvement:.1f}%"


def generate_markdown_report(results: list[dict], runs: int) -> str:
    pairs = [
        ("Q1_slow",  "Q1_fast",  "Subconsultas correlacionadas → JOIN"),
        ("Q3_slow",  "Q3_fast",  "3 subconsultas → CTE una pasada"),
        ("Q6_slow",  "Q6_fast",  "RANK() window → DISTINCT ON"),
    ]

    by_id = {r["id"]: r for r in results}
    now   = datetime.now().strftime("%Y-%m-%d %H:%M")

    lines = [
        "# Resultados de Benchmark",
        f"\n**Fecha:** {now}  |  **Runs por query:** {runs}",
        "\n## Comparativa antes / después\n",
        "| Optimización | Tiempo slow (ms) | Tiempo optimizado (ms) | Mejora |",
        "|---|---|---|---|",
    ]

    for slow_id, fast_id, description in pairs:
        slow = by_id.get(slow_id)
        fast = by_id.get(fast_id)
        if not slow or not fast:
            continue
        s_med = slow["stats"]["median"]
        f_med = fast["stats"]["median"]
        imp   = compute_improvement(s_med, f_med)
        lines.append(f"| {description} | {s_med} ms | {f_med} ms | **{imp}** |")

    lines += [
        "\n## Detalle por query\n",
    ]

    for r in results:
        s = r["stats"]
        lines.append(f"### {r['label']}")
        lines.append(f"- min: {s['min']} ms | median: {s['median']} ms | mean: {s['mean']} ms | max: {s['max']} ms\n")

    lines += [
        "\n---",
        "_Generado por scripts/benchmark.py_",
    ]

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Benchmark DB Optimization Lab")
    parser.add_argument("--runs",   type=int, default=3,   help="Runs por query (default: 3)")
    parser.add_argument("--output", type=str, default="analysis/02_results_summary.md",
                        help="Archivo de salida del reporte")
    args = parser.parse_args()

    results = run_benchmarks(args.runs)
    report  = generate_markdown_report(results, args.runs)

    os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as f:
        f.write(report)

    print(f"\n✅ Reporte guardado en: {args.output}")
    print("\n" + "=" * 50)
    print("RESUMEN RÁPIDO")
    print("=" * 50)

    for line in report.splitlines():
        if line.startswith("| ") and "Mejora" not in line and "---" not in line:
            print(line)


if __name__ == "__main__":
    main()
