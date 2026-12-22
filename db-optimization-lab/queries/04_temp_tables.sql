-- Refactorizaciones con tablas temporales y CTEs para queries de reporte multi-paso.

-- Ejemplo 1: reporte mensual de ventas
-- Se materializa el subconjunto relevante una sola vez y se usa en dos queries distintas.

DROP TABLE IF EXISTS tmp_recent_orders;

CREATE TEMP TABLE tmp_recent_orders AS
SELECT
    order_id,
    customer_id,
    total_amount,
    status,
    DATE_TRUNC('month', created_at) AS order_month,
    created_at
FROM orders
WHERE created_at >= NOW() - INTERVAL '12 months'
  AND status IN ('delivered', 'shipped', 'processing');

CREATE INDEX ON tmp_recent_orders (order_month);
CREATE INDEX ON tmp_recent_orders (customer_id);
ANALYZE tmp_recent_orders;

-- Métricas mensuales — lectura rápida sobre ~150k filas en lugar de 1M
EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
SELECT
    order_month,
    COUNT(order_id)             AS total_orders,
    COUNT(DISTINCT customer_id) AS unique_customers,
    ROUND(SUM(total_amount), 2) AS revenue,
    ROUND(AVG(total_amount), 2) AS avg_order_value
FROM tmp_recent_orders
GROUP BY order_month
ORDER BY order_month;

-- Top 20 clientes del mismo período — misma tabla temporal, sin re-escanear orders
EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
SELECT
    c.customer_id,
    c.full_name,
    c.country,
    COUNT(t.order_id)      AS orders_count,
    SUM(t.total_amount)    AS total_spent
FROM tmp_recent_orders t
JOIN customers c ON c.customer_id = t.customer_id
GROUP BY c.customer_id, c.full_name, c.country
ORDER BY total_spent DESC
LIMIT 20;

DROP TABLE IF EXISTS tmp_recent_orders;


-- Ejemplo 2: CTE estándar vs MATERIALIZED
-- En PostgreSQL 12+ el planner puede hacer inline de CTEs no recursivos.
-- MATERIALIZED fuerza que el resultado se calcule una sola vez.

EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
WITH product_metrics AS MATERIALIZED (
    SELECT
        product_id,
        COUNT(*)                            AS review_count,
        ROUND(AVG(rating), 2)               AS avg_rating,
        COUNT(*) FILTER (WHERE is_verified) AS verified_count
    FROM reviews
    GROUP BY product_id
    HAVING COUNT(*) >= 3
)
SELECT
    c.name  AS category_name,
    p.product_id,
    p.name  AS product_name,
    p.price,
    pm.review_count,
    pm.avg_rating,
    pm.verified_count
FROM product_metrics pm
JOIN products p   ON p.product_id = pm.product_id
JOIN categories c ON c.category_id = p.category_id
WHERE p.is_active = TRUE
ORDER BY pm.avg_rating DESC, pm.review_count DESC
LIMIT 50;


-- Ejemplo 3: pipeline multi-paso para detección de churn
-- Requiere comparar historial completo vs actividad reciente — imposible en una query limpia.

DROP TABLE IF EXISTS tmp_customer_history;
DROP TABLE IF EXISTS tmp_recent_activity;

CREATE TEMP TABLE tmp_customer_history AS
SELECT
    customer_id,
    COUNT(*)          AS historical_orders,
    AVG(total_amount) AS historical_avg_value,
    MAX(created_at)   AS last_order_ever
FROM orders
WHERE status = 'delivered'
GROUP BY customer_id;

CREATE INDEX ON tmp_customer_history (customer_id);

CREATE TEMP TABLE tmp_recent_activity AS
SELECT
    customer_id,
    COUNT(*)          AS recent_orders,
    SUM(total_amount) AS recent_revenue
FROM orders
WHERE status = 'delivered'
  AND created_at >= NOW() - INTERVAL '6 months'
GROUP BY customer_id;

CREATE INDEX ON tmp_recent_activity (customer_id);

SELECT
    c.customer_id,
    c.full_name,
    c.email,
    c.country,
    h.historical_orders,
    ROUND(h.historical_avg_value, 2) AS avg_order_value,
    h.last_order_ever,
    COALESCE(r.recent_orders,  0)    AS recent_orders,
    COALESCE(r.recent_revenue, 0)    AS recent_revenue,
    CASE
        WHEN r.customer_id IS NULL                      THEN 'churned'
        WHEN r.recent_orders < h.historical_orders / 4  THEN 'at_risk'
        ELSE                                                 'active'
    END AS churn_status
FROM tmp_customer_history h
JOIN customers c            ON c.customer_id = h.customer_id
LEFT JOIN tmp_recent_activity r ON r.customer_id = h.customer_id
WHERE h.historical_orders >= 3
ORDER BY
    CASE
        WHEN r.customer_id IS NULL                      THEN 1
        WHEN r.recent_orders < h.historical_orders / 4  THEN 2
        ELSE                                                 3
    END,
    h.historical_avg_value DESC
LIMIT 100;

DROP TABLE IF EXISTS tmp_customer_history;
DROP TABLE IF EXISTS tmp_recent_activity;
