#!/usr/bin/env python3
"""
DB Optimization Lab — benchmark de queries lentas vs optimizadas.

Uso:
    pip install -r requirements.txt
    python scripts/benchmark.py --runs 5 --manage-indexes
"""

from __future__ import annotations

import argparse
import os
import re
import statistics
import sys
import time
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

try:
    import psycopg2
except ImportError:
    print("Falta psycopg2. Instalá con: pip install -r requirements.txt")
    raise SystemExit(1) from None

LAB_ROOT = Path(__file__).resolve().parent.parent
SLOW_QUERIES_PATH = LAB_ROOT / "queries" / "01_slow_queries.sql"
OPTIMIZED_QUERIES_PATH = LAB_ROOT / "queries" / "03_optimized_queries.sql"
INDEXES_SQL_PATH = LAB_ROOT / "queries" / "02_create_indexes.sql"
DEFAULT_OUTPUT = Path("analysis/02_results_summary.md")

QUERY_HEADER_RE = re.compile(r"^--\s*(Q[1-6])\s*:", re.IGNORECASE)
EXPLAIN_LINE_RE = re.compile(r"^\s*EXPLAIN\b", re.IGNORECASE)

LAB_INDEXES = (
    "idx_orders_customer_status",
    "idx_orders_created_at",
    "idx_order_items_order_id",
    "idx_reviews_product_rating",
    "idx_products_name_trgm",
    "idx_products_description_trgm",
    "idx_customers_country_active",
    "idx_orders_customer_amount",
)

PAIR_DESCRIPTIONS = {
    "Q1": "Subconsultas correlacionadas → JOIN",
    "Q2": "LIKE '%…%' → índices GIN trigram",
    "Q3": "3 subconsultas → CTE una pasada",
    "Q4": "NOT IN → LEFT JOIN IS NULL",
    "Q5": "IN subquery → JOIN a categories",
    "Q6": "RANK() window → DISTINCT ON",
}

DB_CONFIG = {
    "host": os.getenv("PG_HOST", "localhost"),
    "port": int(os.getenv("PG_PORT", "5432")),
    "dbname": os.getenv("PG_DB", "ecommerce_lab"),
    "user": os.getenv("PG_USER", "postgres"),
    "password": os.getenv("PG_PASSWORD", ""),
}


def parse_runs(value: str) -> int:
    """Valida que --runs sea un entero >= 1."""
    try:
        runs = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("--runs debe ser un entero") from exc
    if runs < 1:
        raise argparse.ArgumentTypeError("--runs debe ser >= 1")
    return runs


def parse_non_negative_int(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("el valor debe ser un entero") from exc
    if parsed < 0:
        raise argparse.ArgumentTypeError("el valor debe ser >= 0")
    return parsed


def resolve_output_path(output: str | Path, lab_root: Path = LAB_ROOT) -> Path:
    """Resuelve la ruta de salida respecto de la raíz del laboratorio."""
    path = Path(output)
    if path.is_absolute():
        return path
    return (lab_root / path).resolve()


def strip_explain(sql: str) -> str:
    lines = [line for line in sql.splitlines() if not EXPLAIN_LINE_RE.match(line)]
    return "\n".join(lines).strip().rstrip(";").strip()


def parse_queries(sql_text: str) -> dict[str, str]:
    """Extrae Q1–Q6 de un archivo SQL, omitiendo prefijos EXPLAIN."""
    queries: dict[str, str] = {}
    current_id: str | None = None
    buf: list[str] = []

    def flush() -> None:
        if current_id is None:
            return
        statement = strip_explain("\n".join(buf))
        if statement:
            queries[current_id] = statement

    for line in sql_text.splitlines():
        match = QUERY_HEADER_RE.match(line.strip())
        if match:
            flush()
            current_id = match.group(1).upper()
            buf = []
            continue
        if current_id is not None:
            buf.append(line)
    flush()
    return queries


def parse_query_file(path: Path) -> dict[str, str]:
    return parse_queries(path.read_text(encoding="utf-8"))


def load_query_pairs(
    slow_path: Path = SLOW_QUERIES_PATH,
    optimized_path: Path = OPTIMIZED_QUERIES_PATH,
) -> list[dict[str, str]]:
    slow = parse_query_file(slow_path)
    fast = parse_query_file(optimized_path)
    missing = [qid for qid in (f"Q{i}" for i in range(1, 7)) if qid not in slow or qid not in fast]
    if missing:
        raise ValueError(f"Faltan queries en los archivos SQL: {', '.join(missing)}")
    pairs = []
    for i in range(1, 7):
        qid = f"Q{i}"
        pairs.append(
            {
                "id": qid,
                "slow_id": f"{qid}_slow",
                "fast_id": f"{qid}_fast",
                "slow_label": f"{qid}: versión lenta",
                "fast_label": f"{qid}: versión optimizada",
                "slow_sql": slow[qid],
                "fast_sql": fast[qid],
                "description": PAIR_DESCRIPTIONS[qid],
            }
        )
    return pairs


def split_sql_statements(sql_text: str) -> list[str]:
    statements: list[str] = []
    buf: list[str] = []
    for line in sql_text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        buf.append(line)
        if stripped.endswith(";"):
            statement = "\n".join(buf).strip()
            if statement:
                statements.append(statement)
            buf = []
    leftover = "\n".join(buf).strip()
    if leftover:
        statements.append(leftover)
    return statements


def connect():
    conn = psycopg2.connect(**DB_CONFIG)
    conn.autocommit = True
    return conn


def fetch_all(conn, sql: str) -> list[tuple[Any, ...]]:
    with conn.cursor() as cur:
        cur.execute(sql)
        return cur.fetchall()


def normalize_cell(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float):
        return f"{value:.6f}"
    if isinstance(value, memoryview):
        return bytes(value)
    return value


def normalize_rows(rows: list[tuple[Any, ...]]) -> list[tuple[Any, ...]]:
    return [tuple(normalize_cell(cell) for cell in row) for row in rows]


def compare_query_results(
    slow_rows: list[tuple[Any, ...]],
    fast_rows: list[tuple[Any, ...]],
) -> dict[str, Any]:
    """Compara conjunto y orden de dos resultados."""
    slow_norm = normalize_rows(slow_rows)
    fast_norm = normalize_rows(fast_rows)
    equal = slow_norm == fast_norm
    detail = ""
    if not equal:
        if len(slow_norm) != len(fast_norm):
            detail = f"cantidad de filas distinta: slow={len(slow_norm)} optimized={len(fast_norm)}"
        else:
            for idx, (left, right) in enumerate(zip(slow_norm, fast_norm, strict=True)):
                if left != right:
                    detail = f"primera diferencia en fila {idx}: slow={left!r} optimized={right!r}"
                    break
            if not detail:
                detail = "los resultados difieren"
    return {
        "equal": equal,
        "slow_count": len(slow_norm),
        "fast_count": len(fast_norm),
        "detail": detail,
    }


def execution_order(order: str, run_index: int) -> tuple[str, str]:
    if order == "fast-first":
        return ("fast", "slow")
    if order == "slow-first":
        return ("slow", "fast")
    if run_index % 2 == 0:
        return ("slow", "fast")
    return ("fast", "slow")


def reported_execution_order(order: str, manage_indexes: bool) -> str:
    """Orden real usado en la medición.

    Con `--manage-indexes` las fases van separadas: no se puede alternar
    lenta/optimizada sobre el mismo estado de índices. `alternate` se trata
    como `slow-first`.
    """
    if not manage_indexes:
        return order
    if order == "fast-first":
        return "fast-first"
    return "slow-first"


def summarize_times(times: list[float]) -> dict[str, float]:
    return {
        "min": round(min(times), 1),
        "max": round(max(times), 1),
        "mean": round(statistics.mean(times), 1),
        "median": round(statistics.median(times), 1),
    }


def explain_buffers(conn, sql: str) -> dict[str, Any]:
    with conn.cursor() as cur:
        cur.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + sql)
        payload = cur.fetchone()[0]
    root = payload[0]
    plan = root.get("Plan", {})
    return {
        "shared_hit_blocks": plan.get("Shared Hit Blocks", 0),
        "shared_read_blocks": plan.get("Shared Read Blocks", 0),
        "execution_time_ms": root.get("Execution Time"),
    }


def measure_pair(
    conn,
    slow_sql: str,
    fast_sql: str,
    runs: int,
    warmup: int,
    order: str,
    capture_explain: bool,
) -> dict[str, Any]:
    for _ in range(warmup):
        fetch_all(conn, slow_sql)
        fetch_all(conn, fast_sql)

    slow_times: list[float] = []
    fast_times: list[float] = []
    slow_rows: list[tuple[Any, ...]] = []
    fast_rows: list[tuple[Any, ...]] = []

    for run_index in range(runs):
        for which in execution_order(order, run_index):
            sql = slow_sql if which == "slow" else fast_sql
            started = time.perf_counter()
            rows = fetch_all(conn, sql)
            elapsed_ms = (time.perf_counter() - started) * 1000
            if which == "slow":
                slow_times.append(elapsed_ms)
                slow_rows = rows
            else:
                fast_times.append(elapsed_ms)
                fast_rows = rows

    result: dict[str, Any] = {
        "slow_stats": summarize_times(slow_times),
        "fast_stats": summarize_times(fast_times),
        "slow_rows": slow_rows,
        "fast_rows": fast_rows,
        "equivalence": compare_query_results(slow_rows, fast_rows),
    }
    if capture_explain:
        result["slow_explain"] = explain_buffers(conn, slow_sql)
        result["fast_explain"] = explain_buffers(conn, fast_sql)
    return result


def list_indexes(conn) -> list[dict[str, str]]:
    sql = """
        SELECT schemaname, tablename, indexname, indexdef
        FROM pg_indexes
        WHERE schemaname = 'public'
        ORDER BY tablename, indexname
    """
    with conn.cursor() as cur:
        cur.execute(sql)
        rows = cur.fetchall()
    return [
        {
            "schemaname": row[0],
            "tablename": row[1],
            "indexname": row[2],
            "indexdef": row[3],
        }
        for row in rows
    ]


def drop_lab_indexes(conn) -> None:
    with conn.cursor() as cur:
        for index_name in LAB_INDEXES:
            cur.execute(f"DROP INDEX CONCURRENTLY IF EXISTS {index_name}")


def drop_invalid_lab_indexes(conn) -> None:
    """Elimina índices de laboratorio inválidos que IF NOT EXISTS no reemplaza."""
    sql = """
        SELECT idx.relname
        FROM pg_index i
        JOIN pg_class idx ON idx.oid = i.indexrelid
        JOIN pg_namespace n ON n.oid = idx.relnamespace
        WHERE n.nspname = 'public'
          AND NOT i.indisvalid
          AND idx.relname = ANY(%s)
    """
    with conn.cursor() as cur:
        cur.execute(sql, (list(LAB_INDEXES),))
        invalid = [row[0] for row in cur.fetchall()]
        for index_name in invalid:
            cur.execute(f"DROP INDEX CONCURRENTLY IF EXISTS {index_name}")


def apply_lab_indexes(conn, sql_path: Path = INDEXES_SQL_PATH) -> None:
    drop_invalid_lab_indexes(conn)
    statements = split_sql_statements(sql_path.read_text(encoding="utf-8"))
    with conn.cursor() as cur:
        for statement in statements:
            cur.execute(statement)


def compute_improvement(slow_median: float, fast_median: float) -> str:
    if slow_median == 0:
        return "N/A"
    improvement = ((slow_median - fast_median) / slow_median) * 100
    return f"{improvement:.1f}%"


def generate_markdown_report(
    results: list[dict[str, Any]],
    runs: int,
    *,
    indexes_before: list[dict[str, str]] | None = None,
    indexes_after: list[dict[str, str]] | None = None,
    warmup: int = 1,
    order: str = "alternate",
    manage_indexes: bool = False,
    capture_explain: bool = False,
) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [
        "# Resultados de Benchmark",
        f"\n**Fecha:** {now}  |  **Runs por query:** {runs}  |  **Warmup descartado:** {warmup}",
        f"\n**Orden de ejecución:** {reported_execution_order(order, manage_indexes)}  |  "
        f"**Índices controlados (`--manage-indexes`):** "
        f"{'sí' if manage_indexes else 'no'}",
        "\n## Índices presentes (`pg_indexes`)\n",
    ]

    def append_index_table(title: str, indexes: list[dict[str, str]] | None) -> None:
        lines.append(f"### {title}\n")
        if not indexes:
            lines.append("_No se registraron índices._\n")
            return
        lines.append("| Tabla | Índice | Definición |")
        lines.append("|---|---|---|")
        for item in indexes:
            indexdef = item["indexdef"].replace("|", "\\|")
            lines.append(f"| {item['tablename']} | `{item['indexname']}` | `{indexdef}` |")
        lines.append("")

    if manage_indexes:
        append_index_table(
            "Antes de medir queries lentas (sin índices de laboratorio)",
            indexes_before,
        )
        append_index_table("Antes de medir queries optimizadas (con índices)", indexes_after)
    else:
        append_index_table("Estado al iniciar el benchmark", indexes_before or indexes_after)

    lines += [
        "## Comparativa antes / después\n",
        "| Query | Optimización | Tiempo slow (ms) | "
        "Tiempo optimizado (ms) | Mejora | Equivalencia |",
        "|---|---|---|---|---|---|",
    ]

    for result in results:
        slow_med = result["slow_stats"]["median"]
        fast_med = result["fast_stats"]["median"]
        improvement = compute_improvement(slow_med, fast_med)
        eq = result["equivalence"]
        eq_label = "OK" if eq["equal"] else f"DIFF ({eq['detail']})"
        lines.append(
            f"| {result['id']} | {result['description']} | {slow_med} ms | {fast_med} ms | "
            f"**{improvement}** | {eq_label} |"
        )

    lines += ["\n## Detalle por query\n"]
    for result in results:
        for kind, label_key, stats_key in (
            ("slow", "slow_label", "slow_stats"),
            ("fast", "fast_label", "fast_stats"),
        ):
            stats = result[stats_key]
            lines.append(f"### {result[label_key]}")
            lines.append(
                f"- min: {stats['min']} ms | median: {stats['median']} ms | "
                f"mean: {stats['mean']} ms | max: {stats['max']} ms"
            )
            if capture_explain:
                explain = result.get(f"{kind}_explain") or {}
                lines.append(
                    f"- buffers: hits={explain.get('shared_hit_blocks', 'n/a')} | "
                    f"reads={explain.get('shared_read_blocks', 'n/a')} | "
                    f"explain_ms={explain.get('execution_time_ms', 'n/a')}"
                )
            lines.append("")

    mismatches = [r for r in results if not r["equivalence"]["equal"]]
    lines.append("## Verificación de equivalencia\n")
    if mismatches:
        lines.append("**ALERTA:** hay pares lento/optimizado con resultados distintos.\n")
        for result in mismatches:
            lines.append(f"- {result['id']}: {result['equivalence']['detail']}")
        lines.append("")
    else:
        lines.append("Los 6 pares devolvieron el mismo conjunto y el mismo orden.\n")

    lines += [
        "---",
        "_Generado por scripts/benchmark.py_",
    ]
    return "\n".join(lines)


def run_benchmarks(
    runs: int,
    warmup: int,
    order: str,
    manage_indexes: bool,
    capture_explain: bool,
) -> tuple[list[dict[str, Any]], list[dict[str, str]], list[dict[str, str]] | None]:
    print(f"\nIniciando benchmark ({runs} runs por query, warmup={warmup}, order={order})...")
    print(f"Conectando a {DB_CONFIG['dbname']}@{DB_CONFIG['host']}\n")

    pairs = load_query_pairs()
    results: list[dict[str, Any]] = []
    conn = None
    indexes_before: list[dict[str, str]] = []
    indexes_after: list[dict[str, str]] | None = None

    indexes_need_restore = False
    phase_order = reported_execution_order(order, manage_indexes)
    try:
        conn = connect()
        if manage_indexes:
            if phase_order == "fast-first":
                print("Aplicando queries/02_create_indexes.sql antes de medir...")
                apply_lab_indexes(conn)
            else:
                print("Eliminando índices de laboratorio para medir el baseline...")
                drop_lab_indexes(conn)
                indexes_need_restore = True
        indexes_before = list_indexes(conn)
        print(f"Índices registrados: {len(indexes_before)}")

        measured_slow: dict[str, dict[str, Any]] = {}
        measured_fast: dict[str, dict[str, Any]] = {}
        if manage_indexes:
            def measure_phase(kind: str, sql_key: str, label_key: str, indexed: bool) -> None:
                state = "con índices" if indexed else "sin índices"
                for pair in pairs:
                    print(f"  Midiendo {pair[label_key]} ({state})...")
                    sql = pair[sql_key]
                    for _ in range(warmup):
                        fetch_all(conn, sql)
                    times: list[float] = []
                    rows: list[tuple[Any, ...]] = []
                    for _ in range(runs):
                        started = time.perf_counter()
                        rows = fetch_all(conn, sql)
                        times.append((time.perf_counter() - started) * 1000)
                    payload = {
                        "stats": summarize_times(times),
                        "rows": rows,
                        "explain": explain_buffers(conn, sql) if capture_explain else None,
                    }
                    if kind == "slow":
                        measured_slow[pair["id"]] = payload
                    else:
                        measured_fast[pair["id"]] = payload
                    print(f"     → median: {payload['stats']['median']} ms")

            if phase_order == "fast-first":
                measure_phase("fast", "fast_sql", "fast_label", indexed=True)
                print("Eliminando índices de laboratorio para medir el baseline...")
                drop_lab_indexes(conn)
                indexes_need_restore = True
                indexes_after = indexes_before
                indexes_before = list_indexes(conn)
                measure_phase("slow", "slow_sql", "slow_label", indexed=False)
                print("Restaurando queries/02_create_indexes.sql...")
                apply_lab_indexes(conn)
                indexes_need_restore = False
            else:
                measure_phase("slow", "slow_sql", "slow_label", indexed=False)
                print("Aplicando queries/02_create_indexes.sql...")
                apply_lab_indexes(conn)
                indexes_need_restore = False
                indexes_after = list_indexes(conn)
                print(f"Índices registrados tras CREATE INDEX: {len(indexes_after)}")
                measure_phase("fast", "fast_sql", "fast_label", indexed=True)

            for pair in pairs:
                slow_info = measured_slow[pair["id"]]
                fast_info = measured_fast[pair["id"]]
                equivalence = compare_query_results(slow_info["rows"], fast_info["rows"])
                result = {
                    "id": pair["id"],
                    "description": pair["description"],
                    "slow_label": pair["slow_label"],
                    "fast_label": pair["fast_label"],
                    "slow_stats": slow_info["stats"],
                    "fast_stats": fast_info["stats"],
                    "equivalence": equivalence,
                }
                if capture_explain:
                    result["slow_explain"] = slow_info["explain"]
                    result["fast_explain"] = fast_info["explain"]
                results.append(result)
                status = "OK" if equivalence["equal"] else f"DIFF: {equivalence['detail']}"
                print(f"  {pair['id']} equivalencia: {status}")
        else:
            for pair in pairs:
                print(f"  Midiendo par {pair['id']}...")
                measured = measure_pair(
                    conn,
                    pair["slow_sql"],
                    pair["fast_sql"],
                    runs=runs,
                    warmup=warmup,
                    order=order,
                    capture_explain=capture_explain,
                )
                result = {
                    "id": pair["id"],
                    "description": pair["description"],
                    "slow_label": pair["slow_label"],
                    "fast_label": pair["fast_label"],
                    "slow_stats": measured["slow_stats"],
                    "fast_stats": measured["fast_stats"],
                    "equivalence": measured["equivalence"],
                }
                if capture_explain:
                    result["slow_explain"] = measured["slow_explain"]
                    result["fast_explain"] = measured["fast_explain"]
                results.append(result)
                status = (
                    "OK"
                    if measured["equivalence"]["equal"]
                    else f"DIFF: {measured['equivalence']['detail']}"
                )
                print(
                    f"     → slow {measured['slow_stats']['median']} ms | "
                    f"fast {measured['fast_stats']['median']} ms | equivalencia: {status}"
                )
            indexes_after = indexes_before
    finally:
        if conn is not None:
            try:
                if indexes_need_restore:
                    print("Restaurando índices de laboratorio tras un fallo...")
                    apply_lab_indexes(conn)
            except Exception as restore_error:
                print(f"No se pudieron restaurar los índices: {restore_error}")
            conn.close()

    return results, indexes_before, indexes_after


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Benchmark DB Optimization Lab")
    parser.add_argument(
        "--runs",
        type=parse_runs,
        default=3,
        help="Runs por query (default: 3, mínimo: 1)",
    )
    parser.add_argument(
        "--warmup",
        type=parse_non_negative_int,
        default=1,
        help="Corridas de warmup descartadas antes de medir (default: 1)",
    )
    parser.add_argument(
        "--order",
        choices=("alternate", "slow-first", "fast-first"),
        default="alternate",
        help="Orden de ejecución entre lenta y optimizada (default: alternate)",
    )
    parser.add_argument(
        "--manage-indexes",
        action="store_true",
        help=(
            "Mide queries lentas sin índices de laboratorio y optimizadas "
            "después de aplicar 02_create_indexes.sql"
        ),
    )
    parser.add_argument(
        "--explain",
        action="store_true",
        help="Captura EXPLAIN (ANALYZE, BUFFERS) y reporta hits/reads",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=str(DEFAULT_OUTPUT),
        help="Archivo de salida del reporte (relativo a la raíz del laboratorio)",
    )
    parser.add_argument(
        "--fail-on-diff",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Sale con código 1 si algún par lento/optimizado difiere (default: true)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    results, indexes_before, indexes_after = run_benchmarks(
        runs=args.runs,
        warmup=args.warmup,
        order=args.order,
        manage_indexes=args.manage_indexes,
        capture_explain=args.explain,
    )
    report = generate_markdown_report(
        results,
        args.runs,
        indexes_before=indexes_before,
        indexes_after=indexes_after,
        warmup=args.warmup,
        order=args.order,
        manage_indexes=args.manage_indexes,
        capture_explain=args.explain,
    )

    output_path = resolve_output_path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(report, encoding="utf-8")

    print(f"\nReporte guardado en: {output_path}")
    print("\n" + "=" * 50)
    print("RESUMEN RÁPIDO")
    print("=" * 50)

    mismatches = [r for r in results if not r["equivalence"]["equal"]]
    for result in results:
        eq = "OK" if result["equivalence"]["equal"] else "DIFF"
        print(
            f"{result['id']}: slow {result['slow_stats']['median']} ms | "
            f"fast {result['fast_stats']['median']} ms | {eq}"
        )

    if mismatches:
        print("\nALERTA: hay queries cuyos resultados no coinciden:")
        for result in mismatches:
            print(f"  - {result['id']}: {result['equivalence']['detail']}")
        if args.fail_on_diff:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
