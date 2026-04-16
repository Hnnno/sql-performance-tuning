# Análisis Baseline — Día 2

> Completar esta plantilla con los resultados reales de tu entorno.

## Configuración del entorno

| Parámetro          |    Valor    |
|--------------------|-------------|
| PostgreSQL versión | _ej. 15.4_  |
| RAM disponible     | _ej. 16 GB_ |
| `shared_buffers`   | _ej. 4GB_   |
| `work_mem`         | _ej. 64MB_  |
| Filas totales (~)  | ~4.35M      |

---

## Hallazgos por query

### Query 1 — Subconsultas correlacionadas

**Tiempo de ejecución:** _ej. 4.2 segundos_

**Extracto del plan relevante:**
```
Seq Scan on orders  (cost=...) (actual time=... rows=... loops=500000)
  Filter: (customer_id = c.customer_id)
  Rows Removed by Filter: ...
```

**Problemas identificados:**
- La subconsulta se ejecuta una vez por cada fila del resultado exterior (Nested Loop)
- Seq Scan en `orders` (~1M filas) repetido N veces
- Sin índice en `orders.customer_id`

---

### Query 2 — LIKE con wildcard inicial

**Tiempo de ejecución:** _ej. 380 ms_

**Extracto del plan relevante:**
```
Seq Scan on products  (cost=...) (actual time=... rows=... loops=1)
  Filter: (name ~~ '%Premium%' OR description ~~ '%highly%')
  Rows Removed by Filter: ...
```

**Problemas identificados:**
- LIKE `'%text%'` nunca usa índice B-Tree (la búsqueda no empieza desde el inicio)
- Se leen todas las filas de `products` (~50k) y se descartan la mayoría

---

### Query 3 — Múltiples subconsultas en FROM

**Tiempo de ejecución:** _ej. 2.8 segundos_

**Extracto del plan relevante:**
```
-- orders aparece en 3 nodos separados del plan
Hash Join  (cost=...)
  → Hash Aggregate (sobre orders, pasada 1)
  → Hash Aggregate (sobre orders, pasada 2)
  → Hash Aggregate (sobre orders, pasada 3)
```

**Problemas identificados:**
- La tabla `orders` (~1M filas) se escanea tres veces
- Cada escaneo tiene el mismo filtro `status = 'delivered'`

---

### Query 4 — NOT IN con subquery

**Tiempo de ejecución:** _ej. 1.5 segundos_

**Extracto del plan relevante:**
```
Hash Anti Join  (cost=...)
  → Seq Scan on products
  → Subplan: Hash on order_items (Seq Scan, ~3M rows)
```

**Problemas identificados:**
- Scan completo de `order_items` (~3M filas)
- Hash Anti Join costoso en memoria
- Riesgo potencial: si `product_id` tiene NULLs en `order_items`, retorna 0 filas (bug silencioso)

---

### Query 5 — Subquery en IN + agregación sin índice

**Tiempo de ejecución:** _ej. 1.1 segundos_

**Extracto del plan relevante:**
```
Seq Scan on reviews  (cost=...) (actual time=... rows=800000 loops=1)
Hash Aggregate  (cost=...)
```

**Problemas identificados:**
- Scan completo de `reviews` (~800k filas)
- Subquery en `IN` resuelta como Nested Loop contra `categories`

---

### Query 6 — Window function sin índice de soporte

**Tiempo de ejecución:** _ej. 2.1 segundos_

**Extracto del plan relevante:**
```
Sort  (cost=...) (actual time=... rows=... loops=1)
  Sort Key: customer_id, total_amount DESC
  Sort Method: external merge  Disk: ... kB   ← ⚠️ Sort en disco
  → WindowAgg
    → Seq Scan on orders
```

**Problemas identificados:**
- Sort en DISCO (excede `work_mem`) → muy costoso
- Scan completo de `orders` sin filtro de índice
- WindowAgg procesa ~900k filas

---

## Conclusiones del baseline

| Query | Tiempo base | Tipo de problema principal |
|---|---|---|
| Q1 | _X ms_ | Nested Loop correlated subquery |
| Q2 | _X ms_ | LIKE sin índice GIN |
| Q3 | _X ms_ | orders escaneada 3 veces |
| Q4 | _X ms_ | NOT IN + Hash Anti Join |
| Q5 | _X ms_ | Seq Scan reviews + subquery in IN |
| Q6 | _X ms_ | Sort en disco + WindowAgg completo |

**Total tiempo acumulado (baseline):** _X segundos_

---

_Próximo paso: Día 3 — Crear índices estratégicos y medir mejoras._
