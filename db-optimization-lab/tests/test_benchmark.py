from __future__ import annotations

import argparse
from pathlib import Path

import benchmark
import pytest

LAB_ROOT = Path(__file__).resolve().parent.parent


SAMPLE_SQL = """
-- Q1: demo
EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
SELECT 1 AS customer_id
ORDER BY customer_id;

-- Q2: demo
EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
SELECT 2 AS product_id;
"""


def test_parse_runs_accepts_positive_integers():
    assert benchmark.parse_runs("1") == 1
    assert benchmark.parse_runs("5") == 5


@pytest.mark.parametrize("value", ["0", "-3"])
def test_parse_runs_rejects_values_below_one(value):
    with pytest.raises(argparse.ArgumentTypeError, match=">= 1"):
        benchmark.parse_runs(value)


def test_parse_runs_rejects_non_integers():
    with pytest.raises(argparse.ArgumentTypeError, match="entero"):
        benchmark.parse_runs("tres")


def test_parser_rejects_runs_below_one():
    parser = benchmark.build_parser()
    with pytest.raises(SystemExit):
        parser.parse_args(["--runs", "0"])


def test_parse_queries_strips_explain_and_extracts_ids():
    parsed = benchmark.parse_queries(SAMPLE_SQL)
    assert set(parsed) == {"Q1", "Q2"}
    assert parsed["Q1"].startswith("SELECT 1 AS customer_id")
    assert "EXPLAIN" not in parsed["Q1"]
    assert parsed["Q2"] == "SELECT 2 AS product_id"


def test_parse_lab_query_files_covers_six_pairs():
    pairs = benchmark.load_query_pairs()
    assert [pair["id"] for pair in pairs] == ["Q1", "Q2", "Q3", "Q4", "Q5", "Q6"]
    slow = benchmark.parse_query_file(LAB_ROOT / "queries" / "01_slow_queries.sql")
    fast = benchmark.parse_query_file(LAB_ROOT / "queries" / "03_optimized_queries.sql")
    assert set(slow) == set(fast) == {"Q1", "Q2", "Q3", "Q4", "Q5", "Q6"}
    assert "DISTINCT ON (customer_id)" in fast["Q6"]
    assert "ORDER BY total_amount DESC, order_id" in fast["Q6"]
    assert "LIMIT 200" in fast["Q6"]
    assert "RANK()" in slow["Q6"]
    assert "ROUND(AVG(total_amount)::NUMERIC, 2)" in slow["Q3"]
    assert "ROUND(AVG(total_amount)::NUMERIC, 2)" in fast["Q3"]


def test_compare_query_results_detects_equal_and_different_rows():
    equal = benchmark.compare_query_results([(1, "a"), (2, "b")], [(1, "a"), (2, "b")])
    assert equal["equal"] is True
    different = benchmark.compare_query_results([(1, "a")], [(1, "b")])
    assert different["equal"] is False
    assert "primera diferencia" in different["detail"]
    length_mismatch = benchmark.compare_query_results([(1,)], [(1,), (2,)])
    assert length_mismatch["equal"] is False
    assert "cantidad de filas distinta" in length_mismatch["detail"]


def test_resolve_output_path_is_relative_to_lab_root():
    resolved = benchmark.resolve_output_path("analysis/02_results_summary.md")
    assert resolved == (LAB_ROOT / "analysis" / "02_results_summary.md").resolve()
    absolute = Path("/tmp/custom-report.md")
    assert benchmark.resolve_output_path(absolute) == absolute


def test_generate_markdown_report_includes_indexes_and_equivalence():
    results = [
        {
            "id": "Q1",
            "description": "Subconsultas correlacionadas → JOIN",
            "slow_label": "Q1: versión lenta",
            "fast_label": "Q1: versión optimizada",
            "slow_stats": {"min": 10.0, "median": 12.0, "mean": 12.5, "max": 15.0},
            "fast_stats": {"min": 1.0, "median": 1.2, "mean": 1.3, "max": 1.5},
            "equivalence": {
                "equal": True,
                "slow_count": 2,
                "fast_count": 2,
                "detail": "",
            },
        }
    ]
    indexes = [
        {
            "schemaname": "public",
            "tablename": "orders",
            "indexname": "orders_pkey",
            "indexdef": "CREATE UNIQUE INDEX orders_pkey ON public.orders USING btree (order_id)",
        }
    ]
    report = benchmark.generate_markdown_report(
        results,
        runs=3,
        indexes_before=indexes,
        warmup=1,
        order="alternate",
        manage_indexes=False,
    )
    assert "# Resultados de Benchmark" in report
    assert "orders_pkey" in report
    assert "Q1" in report
    assert "OK" in report
    assert "Los 6 pares devolvieron el mismo conjunto y el mismo orden." in report


def test_generate_markdown_report_alerts_on_mismatch():
    results = [
        {
            "id": "Q6",
            "description": "RANK() window → DISTINCT ON",
            "slow_label": "Q6: versión lenta",
            "fast_label": "Q6: versión optimizada",
            "slow_stats": {"min": 10.0, "median": 12.0, "mean": 12.5, "max": 15.0},
            "fast_stats": {"min": 1.0, "median": 1.2, "mean": 1.3, "max": 1.5},
            "equivalence": {
                "equal": False,
                "slow_count": 200,
                "fast_count": 200,
                "detail": "primera diferencia en fila 0",
            },
        }
    ]
    report = benchmark.generate_markdown_report(results, runs=1, manage_indexes=True)
    assert "ALERTA" in report
    assert "Q6" in report
    assert "DIFF" in report


def test_execution_order_alternate_and_fixed():
    assert benchmark.execution_order("slow-first", 1) == ("slow", "fast")
    assert benchmark.execution_order("fast-first", 0) == ("fast", "slow")
    assert benchmark.execution_order("alternate", 0) == ("slow", "fast")
    assert benchmark.execution_order("alternate", 1) == ("fast", "slow")


def test_reported_execution_order_for_managed_indexes():
    assert benchmark.reported_execution_order("alternate", False) == "alternate"
    assert benchmark.reported_execution_order("alternate", True) == "slow-first"
    assert benchmark.reported_execution_order("slow-first", True) == "slow-first"
    assert benchmark.reported_execution_order("fast-first", True) == "fast-first"
    report = benchmark.generate_markdown_report(
        [],
        runs=1,
        order="alternate",
        manage_indexes=True,
    )
    assert "**Orden de ejecución:** slow-first" in report


def test_split_sql_statements_skips_comments():
    sql = """
    -- comentario
    CREATE EXTENSION IF NOT EXISTS pg_trgm;
    CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_demo ON orders (order_id);
    ANALYZE;
    """
    statements = benchmark.split_sql_statements(sql)
    assert statements[0].startswith("CREATE EXTENSION")
    assert "CONCURRENTLY IF NOT EXISTS" in statements[1]
    assert statements[2] == "ANALYZE;"
