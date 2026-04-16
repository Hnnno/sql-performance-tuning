SET client_min_messages TO WARNING;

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
FROM generate_series(1, 200) AS s(i);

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
FROM generate_series(1, 500000) AS s(i);

INSERT INTO products (category_id, name, description, price, stock, is_active, created_at)
SELECT
    (i % 200) + 1,
    'Product ' || i || ' - ' ||
        CASE (i % 6)
            WHEN 0 THEN 'Premium'
            WHEN 1 THEN 'Basic'
            WHEN 2 THEN 'Pro'
            WHEN 3 THEN 'Lite'
            WHEN 4 THEN 'Ultra'
            ELSE        'Standard'
        END,
    'Description for product ' || i || ', category ' || ((i % 200) + 1) || '.',
    ROUND((random() * 999 + 1)::NUMERIC, 2),
    (random() * 1000)::INT,
    (random() > 0.05),
    NOW() - (random() * INTERVAL '2 years')
FROM generate_series(1, 50000) AS s(i);

INSERT INTO orders (customer_id, status, total_amount, created_at, shipped_at, delivered_at)
SELECT
    (random() * 499999 + 1)::INT,
    CASE
        WHEN random() < 0.10 THEN 'pending'
        WHEN random() < 0.20 THEN 'processing'
        WHEN random() < 0.40 THEN 'shipped'
        WHEN random() < 0.85 THEN 'delivered'
        ELSE                      'cancelled'
    END,
    ROUND((random() * 4999 + 10)::NUMERIC, 2),
    NOW() - (random() * INTERVAL '2 years'),
    CASE WHEN random() > 0.3 THEN NOW() - (random() * INTERVAL '20 months') ELSE NULL END,
    CASE WHEN random() > 0.5 THEN NOW() - (random() * INTERVAL '18 months') ELSE NULL END
FROM generate_series(1, 1000000) AS s(i);

INSERT INTO order_items (order_id, product_id, quantity, unit_price, discount_pct)
SELECT
    (random() * 999999 + 1)::INT,
    (random() * 49999  + 1)::INT,
    (random() * 9 + 1)::INT,
    ROUND((random() * 999 + 1)::NUMERIC, 2),
    CASE WHEN random() < 0.3 THEN ROUND((random() * 30)::NUMERIC, 2) ELSE 0 END
FROM generate_series(1, 3000000) AS s(i);

INSERT INTO reviews (product_id, customer_id, rating, body, created_at, is_verified)
SELECT
    (random() * 49999  + 1)::INT,
    (random() * 499999 + 1)::INT,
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
FROM generate_series(1, 800000) AS s(i);

ANALYZE;