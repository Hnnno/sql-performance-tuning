-- Queries intencionalmente no optimizadas. Ejecutar con EXPLAIN ANALYZE para
-- establecer el baseline antes de aplicar índices o refactorizaciones.

-- Q1: correlated subquery en SELECT — se ejecuta una vez por fila de customers
EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
SELECT
    c.customer_id,
    c.full_name,
    c.email,
    (SELECT COUNT(*) FROM orders o WHERE o.customer_id = c.customer_id)              AS total_orders,
    (SELECT COALESCE(SUM(o.total_amount), 0) FROM orders o WHERE o.customer_id = c.customer_id) AS lifetime_value
FROM customers c
WHERE c.country = 'AR'
  AND c.is_active = TRUE
ORDER BY lifetime_value DESC, c.customer_id
LIMIT 100;


-- Q2: LIKE con wildcard al inicio — impide uso de índice B-Tree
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
ORDER BY p.price DESC, p.product_id;


-- Q3: orders escaneada tres veces — una subconsulta por cada métrica
EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
SELECT
    sub_total.customer_id,
    sub_total.full_name,
    sub_total.total_orders,
    sub_avg.avg_order_value,
    sub_last.last_order_date
FROM (
    SELECT c.customer_id, c.full_name, COUNT(o.order_id) AS total_orders
    FROM customers c
    LEFT JOIN orders o ON o.customer_id = c.customer_id
    WHERE o.status = 'delivered'
    GROUP BY c.customer_id, c.full_name
) sub_total
JOIN (
    SELECT customer_id, ROUND(AVG(total_amount)::NUMERIC, 2) AS avg_order_value
    FROM orders
    WHERE status = 'delivered'
    GROUP BY customer_id
) sub_avg ON sub_avg.customer_id = sub_total.customer_id
JOIN (
    SELECT customer_id, MAX(created_at) AS last_order_date
    FROM orders
    WHERE status = 'delivered'
    GROUP BY customer_id
) sub_last ON sub_last.customer_id = sub_total.customer_id
ORDER BY sub_total.total_orders DESC, sub_total.customer_id
LIMIT 50;


-- Q4: NOT IN con subquery — plan costoso y bug silencioso si hay NULLs
EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
SELECT
    p.product_id,
    p.name,
    p.price,
    p.stock
FROM products p
WHERE p.product_id NOT IN (
    SELECT DISTINCT oi.product_id
    FROM order_items oi
    JOIN orders o ON o.order_id = oi.order_id
    WHERE o.created_at >= NOW() - INTERVAL '6 months'
)
  AND p.is_active = TRUE
  AND p.stock > 0
ORDER BY p.stock DESC, p.product_id;


-- Q5: subquery en IN + agregación sobre reviews sin índice
EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
SELECT
    p.product_id,
    p.name,
    p.price,
    COUNT(r.review_id)                                      AS review_count,
    ROUND(AVG(r.rating), 2)                                 AS avg_rating,
    COUNT(r.review_id) FILTER (WHERE r.is_verified = TRUE)  AS verified_reviews
FROM products p
LEFT JOIN reviews r ON r.product_id = p.product_id
WHERE p.category_id IN (
    SELECT category_id FROM categories WHERE name LIKE 'Electronics%'
)
GROUP BY p.product_id, p.name, p.price
HAVING COUNT(r.review_id) > 5
ORDER BY avg_rating DESC, review_count DESC, p.product_id
LIMIT 20;


-- Q6: RANK() window function — sort sobre ~900k filas, puede caer a disco
-- Desempate estable: total_amount DESC, order_id. El SELECT externo omite rank_by_value
-- para que el resultado coincida con la versión DISTINCT ON.
EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT)
SELECT
    order_id,
    customer_id,
    total_amount,
    status,
    created_at
FROM (
    SELECT
        o.order_id,
        o.customer_id,
        o.total_amount,
        o.status,
        o.created_at,
        RANK() OVER (
            PARTITION BY o.customer_id
            ORDER BY o.total_amount DESC, o.order_id
        ) AS rank_by_value
    FROM orders o
    WHERE o.status IN ('delivered', 'shipped')
) ranked
WHERE rank_by_value = 1
ORDER BY total_amount DESC, order_id
LIMIT 200;
