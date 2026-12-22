-- Seed reproducible. Ejecutar con psql.
-- Los volúmenes por defecto generan ~4.35M filas. Se pueden reducir, por ejemplo:
--   psql -v n_customers=300 -v n_products=120 -v n_orders=800 \
--        -v n_order_items=2400 -v n_reviews=2000 -f schema/02_seed_data.sql

\if :{?n_categories}
\else
\set n_categories 200
\endif
\if :{?n_customers}
\else
\set n_customers 500000
\endif
\if :{?n_products}
\else
\set n_products 50000
\endif
\if :{?n_orders}
\else
\set n_orders 1000000
\endif
\if :{?n_order_items}
\else
\set n_order_items 3000000
\endif
\if :{?n_reviews}
\else
\set n_reviews 800000
\endif

SET client_min_messages TO WARNING;
SELECT setseed(0.42);

INSERT INTO categories (name, parent_id)
SELECT
    CASE (i % 20)
        WHEN 0  THEN 'Electronics'
        WHEN 1  THEN 'Clothing'
        WHEN 2  THEN 'Home & Garden'
        WHEN 3  THEN 'Sports'
        WHEN 4  THEN 'Books'
        WHEN 5  THEN 'Toys'
        WHEN 6  THEN 'Beauty'
        WHEN 7  THEN 'Automotive'
        WHEN 8  THEN 'Food & Beverages'
        WHEN 9  THEN 'Office Supplies'
        WHEN 10 THEN 'Music'
        WHEN 11 THEN 'Movies'
        WHEN 12 THEN 'Software'
        WHEN 13 THEN 'Pet Supplies'
        WHEN 14 THEN 'Health'
        WHEN 15 THEN 'Jewelry'
        WHEN 16 THEN 'Tools'
        WHEN 17 THEN 'Baby'
        WHEN 18 THEN 'Travel'
        ELSE         'Outdoor'
    END || ' - Sub ' || i::TEXT,
    NULLIF((i - 1) % 10, 0)
FROM generate_series(1, :n_categories) AS s(i);

INSERT INTO customers (email, full_name, country, city, created_at, is_active)
SELECT
    'user' || i || '@' ||
        CASE (i % 8)
            WHEN 0 THEN 'gmail.com'
            WHEN 1 THEN 'hotmail.com'
            WHEN 2 THEN 'yahoo.com'
            WHEN 3 THEN 'outlook.com'
            WHEN 4 THEN 'protonmail.com'
            WHEN 5 THEN 'icloud.com'
            WHEN 6 THEN 'zoho.com'
            ELSE        'live.com'
        END,
    'Customer ' || i,
    CASE (i % 5)
        WHEN 0 THEN 'AR'
        WHEN 1 THEN 'BR'
        WHEN 2 THEN 'MX'
        WHEN 3 THEN 'CL'
        ELSE        'CO'
    END,
    CASE (i % 10)
        WHEN 0 THEN 'Buenos Aires'
        WHEN 1 THEN 'São Paulo'
        WHEN 2 THEN 'Ciudad de México'
        WHEN 3 THEN 'Santiago'
        WHEN 4 THEN 'Bogotá'
        WHEN 5 THEN 'Lima'
        WHEN 6 THEN 'Montevideo'
        WHEN 7 THEN 'Asunción'
        WHEN 8 THEN 'Quito'
        ELSE        'Caracas'
    END,
    NOW() - (random() * INTERVAL '3 years'),
    (random() > 0.1)
FROM generate_series(1, :n_customers) AS s(i);

INSERT INTO products (category_id, name, description, price, stock, is_active, created_at)
SELECT
    (i % :n_categories) + 1,
    'Product ' || i || ' - ' ||
        CASE (i % 6)
            WHEN 0 THEN 'Premium'
            WHEN 1 THEN 'Basic'
            WHEN 2 THEN 'Pro'
            WHEN 3 THEN 'Lite'
            WHEN 4 THEN 'Ultra'
            ELSE        'Standard'
        END,
    'Description for product ' || i || ', category ' || ((i % :n_categories) + 1) || '.',
    ROUND((random() * 999 + 1)::NUMERIC, 2),
    (random() * 1000)::INT,
    (random() > 0.05),
    NOW() - (random() * INTERVAL '2 years')
FROM generate_series(1, :n_products) AS s(i);

INSERT INTO orders (customer_id, status, total_amount, created_at, shipped_at, delivered_at)
SELECT
    customer_id,
    status,
    0,
    created_at,
    shipped_at,
    CASE
        WHEN status = 'delivered'
            THEN LEAST(
                NOW(),
                shipped_at + ((1 + random() * 6) * INTERVAL '1 day')
            )
        ELSE NULL
    END AS delivered_at
FROM (
    SELECT
        customer_id,
        status,
        created_at,
        CASE
            WHEN status IN ('shipped', 'delivered')
                THEN LEAST(
                    NOW(),
                    created_at + ((1 + random() * 4) * INTERVAL '1 day')
                )
            ELSE NULL
        END AS shipped_at
    FROM (
        SELECT
            (random() * (:n_customers - 1) + 1)::INT AS customer_id,
            CASE
                WHEN rnd < 0.10 THEN 'pending'
                WHEN rnd < 0.20 THEN 'processing'
                WHEN rnd < 0.40 THEN 'shipped'
                WHEN rnd < 0.85 THEN 'delivered'
                ELSE                 'cancelled'
            END AS status,
            NOW() - (random() * INTERVAL '2 years') AS created_at
        FROM (
            SELECT random() AS rnd
            FROM generate_series(1, :n_orders) AS s(i)
        ) draws
    ) prepared
) with_ship;

INSERT INTO order_items (order_id, product_id, quantity, unit_price, discount_pct)
SELECT
    ((i - 1) % :n_orders) + 1,
    (random() * (:n_products - 1) + 1)::INT,
    (random() * 9 + 1)::INT,
    ROUND((random() * 999 + 1)::NUMERIC, 2),
    CASE WHEN random() < 0.3 THEN ROUND((random() * 30)::NUMERIC, 2) ELSE 0 END
FROM generate_series(1, :n_order_items) AS s(i);

UPDATE orders o
SET total_amount = s.total
FROM (
    SELECT
        order_id,
        ROUND(SUM(quantity * unit_price * (1 - COALESCE(discount_pct, 0) / 100.0)), 2) AS total
    FROM order_items
    GROUP BY order_id
) s
WHERE o.order_id = s.order_id;

UPDATE orders
SET total_amount = 0
WHERE total_amount IS NULL;

INSERT INTO reviews (product_id, customer_id, rating, body, created_at, is_verified)
SELECT
    (random() * (:n_products - 1) + 1)::INT,
    (random() * (:n_customers - 1) + 1)::INT,
    (random() * 4 + 1)::INT,
    CASE (i % 5)
        WHEN 0 THEN 'Excellent product, highly recommended.'
        WHEN 1 THEN 'Good quality for the price.'
        WHEN 2 THEN 'Decent, but could be better.'
        WHEN 3 THEN 'Not what I expected, somewhat disappointed.'
        ELSE        'Terrible experience, would not buy again.'
    END,
    NOW() - (random() * INTERVAL '2 years'),
    (random() > 0.4)
FROM generate_series(1, :n_reviews) AS s(i);

ANALYZE;
