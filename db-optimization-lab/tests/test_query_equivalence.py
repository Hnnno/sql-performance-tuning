from __future__ import annotations

import os

import benchmark
import pytest

psycopg2 = pytest.importorskip("psycopg2")


def _can_connect() -> bool:
    try:
        conn = psycopg2.connect(
            host=os.getenv("PG_HOST", "localhost"),
            port=int(os.getenv("PG_PORT", "5432")),
            dbname=os.getenv("PG_DB", "ecommerce_lab"),
            user=os.getenv("PG_USER", "postgres"),
            password=os.getenv("PG_PASSWORD", ""),
        )
    except Exception:
        return False
    conn.close()
    return True


pytestmark = pytest.mark.skipif(not _can_connect(), reason="PostgreSQL no disponible")


@pytest.fixture
def conn():
    connection = benchmark.connect()
    try:
        yield connection
    finally:
        connection.close()


def test_seed_coherence(conn):
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT COUNT(*)
            FROM orders
            WHERE (status IN ('pending', 'processing', 'cancelled')
                   AND (shipped_at IS NOT NULL OR delivered_at IS NOT NULL))
               OR (status = 'shipped' AND (shipped_at IS NULL OR delivered_at IS NOT NULL))
               OR (status = 'delivered' AND (shipped_at IS NULL OR delivered_at IS NULL))
               OR (shipped_at IS NOT NULL AND shipped_at < created_at)
               OR (delivered_at IS NOT NULL AND delivered_at < created_at)
               OR (
                    delivered_at IS NOT NULL
                    AND shipped_at IS NOT NULL
                    AND delivered_at < shipped_at
               )
               OR (shipped_at IS NOT NULL AND shipped_at > NOW())
               OR (delivered_at IS NOT NULL AND delivered_at > NOW())
            """
        )
        assert cur.fetchone()[0] == 0

        cur.execute(
            """
            SELECT COUNT(*)
            FROM orders o
            LEFT JOIN (
                SELECT
                    order_id,
                    ROUND(
                        SUM(quantity * unit_price * (1 - COALESCE(discount_pct, 0) / 100.0)),
                        2
                    ) AS total
                FROM order_items
                GROUP BY order_id
            ) s ON s.order_id = o.order_id
            WHERE o.total_amount IS DISTINCT FROM COALESCE(s.total, 0)
            """
        )
        assert cur.fetchone()[0] == 0


def test_apply_lab_indexes_replaces_invalid_index(conn):
    with conn.cursor() as cur:
        cur.execute("DROP INDEX IF EXISTS idx_orders_created_at")
        try:
            cur.execute(
                "CREATE UNIQUE INDEX CONCURRENTLY idx_orders_created_at ON orders (status)"
            )
        except Exception:
            conn.rollback()
            conn.autocommit = True
        cur.execute(
            """
            SELECT indisvalid
            FROM pg_index i
            JOIN pg_class c ON c.oid = i.indexrelid
            WHERE c.relname = 'idx_orders_created_at'
            """
        )
        row = cur.fetchone()
        assert row is not None
        assert row[0] is False

    benchmark.apply_lab_indexes(conn)

    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT i.indisvalid, pg_get_indexdef(c.oid)
            FROM pg_index i
            JOIN pg_class c ON c.oid = i.indexrelid
            WHERE c.relname = 'idx_orders_created_at'
            """
        )
        valid, indexdef = cur.fetchone()
        assert valid is True
        assert "UNIQUE" not in indexdef


def test_six_slow_and_optimized_queries_are_equivalent(conn):
    pairs = benchmark.load_query_pairs()
    assert len(pairs) == 6
    for pair in pairs:
        slow_rows = benchmark.fetch_all(conn, pair["slow_sql"])
        fast_rows = benchmark.fetch_all(conn, pair["fast_sql"])
        comparison = benchmark.compare_query_results(slow_rows, fast_rows)
        assert comparison["equal"], f"{pair['id']}: {comparison['detail']}"
