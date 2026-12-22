-- pg_stat_statements es opcional: CREATE EXTENSION falla si la librería no está
-- en shared_preload_libraries. El bloque captura el error para no abortar el setup.
DO $$
BEGIN
    CREATE EXTENSION IF NOT EXISTS pg_stat_statements;
EXCEPTION
    WHEN OTHERS THEN
        RAISE NOTICE 'pg_stat_statements no disponible (%). El laboratorio continúa sin esa extensión.', SQLERRM;
END
$$;

CREATE TABLE categories (
    category_id   SERIAL PRIMARY KEY,
    name          VARCHAR(100) NOT NULL,
    parent_id     INT REFERENCES categories(category_id),
    created_at    TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE customers (
    customer_id   SERIAL PRIMARY KEY,
    email         VARCHAR(255) NOT NULL,
    full_name     VARCHAR(200) NOT NULL,
    country       CHAR(2)      NOT NULL,
    city          VARCHAR(100),
    created_at    TIMESTAMPTZ  DEFAULT NOW(),
    is_active     BOOLEAN      DEFAULT TRUE
);

CREATE TABLE products (
    product_id    SERIAL PRIMARY KEY,
    category_id   INT           REFERENCES categories(category_id),
    name          VARCHAR(300)  NOT NULL,
    description   TEXT,
    price         NUMERIC(10,2) NOT NULL,
    stock         INT           DEFAULT 0,
    is_active     BOOLEAN       DEFAULT TRUE,
    created_at    TIMESTAMPTZ   DEFAULT NOW()
);

CREATE TABLE orders (
    order_id      SERIAL PRIMARY KEY,
    customer_id   INT           NOT NULL REFERENCES customers(customer_id),
    status        VARCHAR(20)   NOT NULL DEFAULT 'pending',
    total_amount  NUMERIC(12,2),
    created_at    TIMESTAMPTZ   DEFAULT NOW(),
    shipped_at    TIMESTAMPTZ,
    delivered_at  TIMESTAMPTZ
);

-- status values: pending | processing | shipped | delivered | cancelled

CREATE TABLE order_items (
    item_id       SERIAL PRIMARY KEY,
    order_id      INT           NOT NULL REFERENCES orders(order_id),
    product_id    INT           NOT NULL REFERENCES products(product_id),
    quantity      INT           NOT NULL DEFAULT 1,
    unit_price    NUMERIC(10,2) NOT NULL,
    discount_pct  NUMERIC(5,2)  DEFAULT 0
);

CREATE TABLE reviews (
    review_id     SERIAL PRIMARY KEY,
    product_id    INT      NOT NULL REFERENCES products(product_id),
    customer_id   INT      NOT NULL REFERENCES customers(customer_id),
    rating        SMALLINT NOT NULL CHECK (rating BETWEEN 1 AND 5),
    body          TEXT,
    created_at    TIMESTAMPTZ DEFAULT NOW(),
    is_verified   BOOLEAN     DEFAULT FALSE
);
