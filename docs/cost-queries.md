# Cost queries

Every model call is logged in the `generations` table ([data model](../README.md#data-model)). These queries show what the calls cost and how often they fail.

```sql
-- Cost and tokens per day
SELECT date_trunc('day', created_at) AS day,
       count(*)                      AS calls,
       sum(input_tokens)             AS input_tokens,
       sum(output_tokens)            AS output_tokens,
       sum(cost_usd)                 AS cost_usd
FROM generations
GROUP BY 1
ORDER BY 1 DESC;

-- Average cost and latency of one generated set (all calls, including retries)
SELECT avg(set_cost) AS avg_cost_usd, avg(set_ms) AS avg_duration_ms
FROM (
  SELECT set_id, sum(cost_usd) AS set_cost, sum(duration_ms) AS set_ms
  FROM generations
  WHERE set_id IS NOT NULL
  GROUP BY set_id
) per_set;

-- Failure rate per model and status
SELECT model, status, count(*),
       round(100.0 * count(*) / sum(count(*)) OVER (PARTITION BY model), 1) AS pct
FROM generations
GROUP BY model, status
ORDER BY model, count(*) DESC;

-- Most popular language pairs
SELECT learn_language, translation_language, count(*)
FROM sets
GROUP BY 1, 2
ORDER BY 3 DESC
LIMIT 10;
```

Run them with `docker compose exec db psql -U polylang`.
