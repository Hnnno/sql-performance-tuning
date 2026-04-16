CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Cubre filtros por customer_id + status (Q1, Q3)
CREATE INDEX CONCURRENTLY idx_orders_customer_status
    ON orders (customer_id, status);

-- Cubre filtros por rango de fecha en orders (Q4)
CREATE INDEX CONCURRENTLY idx_orders_created_at
    ON orders (created_at);

-- Índice parcial para órdenes activas — más pequeño y rápido que uno full
CREATE INDEX CONCURRENTLY idx_orders_active
    ON orders (customer_id, created_at)
    WHERE status IN ('pending', 'processing');

-- FK sin índice en PostgreSQL — los JOINs orders → order_items lo necesitan
CREATE INDEX CONCURRENTLY idx_order_items_order_id
    ON order_items (order_id);

-- Covering index para la agregación de reviews por producto (Q5)
CREATE INDEX CONCURRENTLY idx_reviews_product_rating
    ON reviews (product_id, rating)
    INCLUDE (is_verified, created_at);

-- GIN trigram para búsquedas LIKE '%...%' (Q2)
CREATE INDEX CONCURRENTLY idx_products_name_trgm
    ON products USING GIN (name gin_trgm_ops);

CREATE INDEX CONCURRENTLY idx_products_description_trgm
    ON products USING GIN (description gin_trgm_ops);

-- Filtro inicial de customers por país (Q1)
CREATE INDEX CONCURRENTLY idx_customers_country_active
    ON customers (country, is_active);

-- Soporte para DISTINCT ON en Q6 — parcial porque solo aplica a esos dos estados
CREATE INDEX CONCURRENTLY idx_orders_customer_amount
    ON orders (customer_id, total_amount DESC)
    WHERE status IN ('delivered', 'shipped');

ANALYZE;