SELECT
    s.relname                                   AS table_name,
    s.n_live_tup                                AS estimated_rows,
    pg_size_pretty(pg_total_relation_size(c.oid)) AS total_size
FROM pg_stat_user_tables s
JOIN pg_class c ON c.oid = s.relid
WHERE c.relkind = 'r'
ORDER BY s.n_live_tup DESC;

SELECT status, COUNT(*) AS total
FROM orders
GROUP BY status
ORDER BY total DESC;
