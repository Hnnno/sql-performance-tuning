# Lecciones aprendidas — Día 7

> Documento técnico para portfolio. Resumir con tus propias observaciones.

## Resumen ejecutivo

Este proyecto optimizó 6 queries sobre una base de datos PostgreSQL simulada de e-commerce
con ~4.35 millones de filas distribuidas en 6 tablas.

**Resultados obtenidos:**

| Métrica | Valor |
|---|---|
| Mejora promedio | _ej. 94%_ |
| Query con mayor mejora | _ej. Q1: de 4.2s a 210ms (-95%)_ |
| Índices creados | 8 (`02_create_indexes.sql`) |
| Técnicas aplicadas | EXPLAIN ANALYZE, B-Tree, GIN, índices parciales, JOIN refactor, CTE, DISTINCT ON |

---

## Técnica 1: Lectura de planes de ejecución con EXPLAIN ANALYZE

### Cómo leer un plan

Un plan de ejecución se lee de **adentro hacia afuera** (del nodo más indentado al menos).

```
Limit  (cost=18432.50..18432.75 rows=100 width=54) (actual time=4215.223..4215.298 rows=100 loops=1)
  → Sort  (cost=18432.50..18432.75 ...) (actual time=4215.220..4215.250 rows=100 loops=1)
       Sort Key: (SubPlan 2) DESC NULLS LAST
    → Seq Scan on customers  (... rows=100000 loops=1)
         Filter: ((country = 'AR') AND (is_active = TRUE))
         Rows Removed by Filter: 400000
         SubPlan 2   ← ⚠️ ESTE ES EL PROBLEMA
           → Aggregate (... loops=100000)   ← ¡se ejecuta 100k veces!
                → Seq Scan on orders (... loops=100000)
```

**Señales de alarma a buscar:**
- `loops=N` alto en un nodo interno → se ejecuta N veces (Nested Loop)
- `Seq Scan` en tablas grandes → candidato a índice
- `Sort Method: external merge Disk` → sort en disco (aumentar `work_mem`)
- `Rows Removed by Filter` muy alto → el índice podría evitar esto
- `cost` muy diferente entre estimado y real → estadísticas desactualizadas (correr `ANALYZE`)

---

## Técnica 2: Índices estratégicos

### Tipos usados y cuándo aplicarlos

| Tipo | Cuándo usarlo | Ejemplo |
|---|---|---|
| B-Tree estándar | Igualdad, rangos, ORDER BY | `WHERE created_at >= '2024-01-01'` |
| B-Tree compuesto | Múltiples columnas en WHERE | `WHERE customer_id = X AND status = 'delivered'` |
| Parcial | Solo un subconjunto se consulta | `WHERE status IN ('delivered', 'shipped')` |
| GIN + pg_trgm | LIKE `'%texto%'` | `WHERE name LIKE '%Premium%'` |
| Covering (INCLUDE) | Evitar heap read del todo | `INCLUDE (is_verified)` |

### Regla práctica: ¿Cuándo NO crear un índice?

- Cuando la columna tiene baja cardinalidad y la selectividad es pobre (ej: `is_active` solo con 2 valores)
- Cuando la tabla es pequeña (<10k filas) → Seq Scan puede ser más rápido
- Cuando la tabla recibe muchos INSERTs/UPDATEs → el índice tiene overhead de escritura

---

## Técnica 3: Refactorización de subconsultas

### Patrón 1: Correlated Subquery → JOIN

```sql
-- ❌ ANTES: se ejecuta una vez por fila del outer query
SELECT c.id, (SELECT COUNT(*) FROM orders o WHERE o.customer_id = c.id) AS cnt
FROM customers c;

-- ✅ DESPUÉS: una sola pasada
SELECT c.id, COALESCE(agg.cnt, 0) AS cnt
FROM customers c
LEFT JOIN (SELECT customer_id, COUNT(*) AS cnt FROM orders GROUP BY customer_id) agg
    ON agg.customer_id = c.id;
```

### Patrón 2: NOT IN → LEFT JOIN IS NULL

```sql
-- ❌ ANTES: problemático con NULLs, plan costoso
WHERE id NOT IN (SELECT foreign_id FROM otra_tabla)

-- ✅ DESPUÉS: seguro y predecible
LEFT JOIN otra_tabla ot ON ot.foreign_id = t.id
WHERE ot.foreign_id IS NULL
```

### Patrón 3: RANK() → DISTINCT ON

```sql
-- ❌ ANTES: WindowAgg + Sort sobre toda la tabla
SELECT * FROM (SELECT *, RANK() OVER (PARTITION BY x ORDER BY y DESC) rk FROM t) sub WHERE rk = 1

-- ✅ DESPUÉS: PostgreSQL-native, puede usar índice compuesto.
-- DISTINCT ON elige una fila por grupo; el SELECT externo recupera el top N global.
SELECT *
FROM (
    SELECT DISTINCT ON (x) * FROM t ORDER BY x, y DESC, id
) best_per_group
ORDER BY y DESC, id
LIMIT 200
```

---

## Técnica 4: Tablas temporales y CTEs

**Cuándo usar tabla temporal:**
- La misma data filtrada se necesita en 3+ pasos diferentes
- Querés crear índices sobre el subconjunto filtrado
- El dataset filtrado es significativamente más pequeño que la tabla original

**Cuándo usar CTE estándar:**
- Mejorar legibilidad de queries complejas
- Una pasada única sobre datos intermedios

**Cuándo usar `WITH ... AS MATERIALIZED`:**
- El CTE se referencia 2+ veces en la misma query
- Querés forzar que el resultado se calcule una sola vez

---

## Reflexión personal

_[Completar con tus propias observaciones del proceso]_

- ¿Qué fue lo más sorprendente al leer los planes de ejecución?
- ¿Qué índice tuvo el mayor impacto inesperado?
- ¿Qué harías diferente si empezaras el schema desde cero?

---

## Próximos pasos sugeridos

- [ ] Explorar particionamiento de tablas (`PARTITION BY RANGE`) para `orders`
- [ ] Investigar `VACUUM ANALYZE` y autovacuum en tablas de alta escritura
- [ ] Probar `pg_partman` para gestión de particiones
- [ ] Explorar Materialized Views para reportes que no necesitan datos en tiempo real
- [ ] Estudiar `connection pooling` con PgBouncer para producción

---

_Proyecto completado como parte del portfolio de Gabriela Trinidad — Cybersecurity & IT Support_
