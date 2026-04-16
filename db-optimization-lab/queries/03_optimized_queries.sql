-- Versiones optimizadas de queries/01_slow_queries.sql.
-- Correr después de queries/02_create_indexes.sql.

-- Q1: JOIN + GROUP BY en lugar de dos subconsultas correlacionadas
EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
SELECT
    c.customer_id,
    c.full_name,
    c.email,
    COALESCE(agg.total_orders,   0) AS total_orders,
    COALESCE(agg.lifetime_value, 0) AS lifetime_value
FROM customers c
LEFT JOIN (
    SELECT customer_id, COUNT(*) AS total_orders, SUM(total_amount) AS lifetime_value
    FROM orders
    GROUP BY customer_id
) agg ON agg.customer_id = c.customer_id
WHERE c.country = 'AR'
  AND c.is_active = TRUE
ORDER BY lifetime_value DESC NULLS LAST
LIMIT 100;


-- Q2: misma query — ahora el planner usa los índices GIN trigram
EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
SELECT
    p.product_id,
    p.name,
    p.price,
    c.name AS category_name
FROM products p
JOIN categories c ON c.category_id = p.category_id
WHERE p.name LIKE '%Premium%'
   OR p.description LIKE '%highly%'
ORDER BY p.price DESC;


-- Q3: CTE con una sola pasada sobre orders
EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
WITH delivered AS (
    SELECT
        customer_id,
        COUNT(*)          AS total_orders,
        AVG(total_amount) AS avg_order_value,
        MAX(created_at)   AS last_order_date
    FROM orders
    WHERE status = 'delivered'
    GROUP BY customer_id
)
SELECT
    c.customer_id,
    c.full_name,
    d.total_orders,
    ROUND(d.avg_order_value::NUMERIC, 2) AS avg_order_value,
    d.last_order_date
FROM customers c
JOIN delivered d ON d.customer_id = c.customer_id
ORDER BY d.total_orders DESC
LIMIT 50;


-- Q4: LEFT JOIN IS NULL en lugar de NOT IN — evita el bug de NULLs y mejora el plan
EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
SELECT
    p.product_id,
    p.name,
    p.price,
    p.stock
FROM products p
LEFT JOIN (
    SELECT DISTINCT oi.product_id
    FROM order_items oi
    JOIN orders o ON o.order_id = oi.order_id
    WHERE o.created_at >= NOW() - INTERVAL '6 months'
) recent ON recent.product_id = p.product_id
WHERE recent.product_id IS NULL
  AND p.is_active = TRUE
  AND p.stock > 0
ORDER BY p.stock DESC;


-- Q5: JOIN directo a categories en lugar de subquery en IN
EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
SELECT
    p.product_id,
    p.name,
    p.price,
    COUNT(r.review_id)                                      AS review_count,
    ROUND(AVG(r.rating), 2)                                 AS avg_rating,
    COUNT(r.review_id) FILTER (WHERE r.is_verified = TRUE)  AS verified_reviews
FROM products p
JOIN categories cat ON cat.category_id = p.category_id
LEFT JOIN reviews r  ON r.product_id = p.product_id
WHERE cat.name LIKE 'Electronics%'
GROUP BY p.product_id, p.name, p.price
HAVING COUNT(r.review_id) > 5
ORDER BY avg_rating DESC, review_count DESC
LIMIT 20;


-- Q6: DISTINCT ON en lugar de RANK() — puede usar el índice parcial directamente
EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
SELECT DISTINCT ON (customer_id)
    order_id,
    customer_id,
    total_amount,
    status,
    created_at
FROM orders
WHERE status IN ('delivered', 'shipped')
ORDER BY customer_id, total_amount DESC
LIMIT 200;