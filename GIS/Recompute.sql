-- Import the projected layers into public in a fresh project database.
-- Input details and import commands are in Reproduce.md.
BEGIN;
CREATE INDEX IF NOT EXISTS pilot_roads_geom_idx ON public.roads USING gist (geom);
CREATE INDEX IF NOT EXISTS pilot_cafes_geom_idx ON public.cafes USING gist (geom);
CREATE INDEX IF NOT EXISTS pilot_universities_geom_idx ON public.universities USING gist (geom);
ANALYZE public.roads;
ANALYZE public.cafes;
ANALYZE public.universities;

CREATE OR REPLACE VIEW public.coffee_screen AS
WITH study AS (
    SELECT ST_UnaryUnion(ST_Collect(geom)) AS geom FROM public.boundary
), centers AS (
    SELECT tile.i, tile.j, tile.geom AS square, ST_Centroid(tile.geom) AS center_geom
    FROM study CROSS JOIN LATERAL ST_SquareGrid(200, study.geom) AS tile
    WHERE ST_Contains(study.geom, ST_Centroid(tile.geom))
), measured AS (
    SELECT c.*,
        (SELECT ST_Distance(c.center_geom, r.geom) FROM public.roads r
         ORDER BY r.geom <-> c.center_geom LIMIT 1) AS d_road_m,
        (SELECT ST_Distance(c.center_geom, u.geom) FROM public.universities u
         ORDER BY u.geom <-> c.center_geom LIMIT 1) AS d_uni_m,
        (SELECT ST_Distance(c.center_geom, p.geom) FROM public.cafes p
         ORDER BY p.geom <-> c.center_geom LIMIT 1) AS d_cafe_m
    FROM centers c
)
SELECT *, (d_road_m <= 100)::int + (d_uni_m <= 800)::int
          + (d_cafe_m >= 250)::int AS pass_count
FROM measured;
COMMIT;

SELECT pass_count, count(*) AS cells
FROM public.coffee_screen GROUP BY pass_count ORDER BY pass_count;

-- Change only the cafe spacing threshold to see how much the result depends on it.
SELECT scenarios.spacing_m,
       count(*) FILTER (WHERE d_road_m <= 100 AND d_uni_m <= 800
                        AND d_cafe_m >= scenarios.spacing_m) AS passing_cells
FROM public.coffee_screen CROSS JOIN (VALUES (150), (250), (350)) AS scenarios(spacing_m)
GROUP BY scenarios.spacing_m ORDER BY scenarios.spacing_m;

-- Compare independently recomputed measurements with every supplied pilot square.
-- The geometric join also checks that each new center falls inside the expected square.
SELECT count(*) AS matching_centers,
       max(abs(s.d_road_m - g.d_road_m)) AS max_street_difference_m,
       max(abs(s.d_uni_m - g.d_uni_m)) AS max_university_difference_m,
       max(abs(s.d_cafe_m - g.d_cafe_m)) AS max_cafe_difference_m,
       count(*) FILTER (WHERE s.pass_count IS DISTINCT FROM g.pass_count) AS score_disagreements
FROM public.coffee_screen s JOIN public.grid g ON ST_Contains(g.geom, s.center_geom);
