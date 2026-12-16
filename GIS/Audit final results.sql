-- Open final.gpkg in a SQLite client.
-- The spatial overlay writes zone_status and commercial_share before this audit.
SELECT zone_status, count(*) AS baseline_cells
FROM final_grid
WHERE d_road_m <= 100 AND d_uni_m <= 800 AND d_cafe_m >= 250
GROUP BY zone_status
ORDER BY zone_status;

WITH gaps(metres) AS (VALUES (150), (250), (350))
SELECT metres, count(*) AS distance_only,
       sum(CASE WHEN zone_status = 'commercial' THEN 1 ELSE 0 END) AS with_plan
FROM gaps CROSS JOIN final_grid
WHERE d_road_m <= 100 AND d_uni_m <= 800 AND d_cafe_m >= metres
GROUP BY metres ORDER BY metres;

SELECT rank, cell_id, round(commercial_share * 100, 1) AS commercial_pct,
       round(d_road_m, 1) AS street_m, round(d_uni_m, 1) AS campus_m,
       round(d_cafe_m, 1) AS cafe_m
FROM shortlist ORDER BY rank;
