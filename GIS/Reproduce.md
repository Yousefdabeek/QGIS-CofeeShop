# Reproduce the coffee-shop screen

## Explore it in QGIS

1. Keep the contents of the GIS folder together, then open **Nablus coffee pilot.qgz** in QGIS. The project reads the accompanying GeoPackage. A GeoPackage stores several map layers in one file. The layer named `boundary` outlines the study locality.
2. Toggle `grid`, `roads`, `cafes` and `universities` in the Layers panel. Turn on `buildings` to inspect the built fabric. Right-click `grid` → **Open Attribute Table**. Each row describes one 200 m square. Use **Identify Features** to read the three distances and count for a particular square.
3. To display cells satisfying every condition, right-click `grid` → **Filter** and enter `"pass_count" = 3`. Clear the filter to see all cells again. A qualifying cell identifies an area to visit. Its center is the point tested, and the square can contain parcels with very different access.

## Repeat the measurements with QGIS tools

Use the saved input layers in `nablus.gpkg`. They are already in **WGS 84 / UTM zone 36N (EPSG:32636)**. This projected coordinate system uses metres. Retain the features outside the locality that come with the package so centers near the edge can find nearby facilities. Use straight-line distances in this exercise.

1. In **Processing Toolbox → Create grid**, choose rectangle (polygon), horizontal and vertical spacing **200**, overlay **0**, CRS **EPSG:32636**. In the boundary layer’s Properties → Information, find the extent in metres. For grid extent, round the minimum easting and northing **down** to multiples of 200 and the maximum easting and northing **up** to multiples of 200. This anchors the tiling at whole 200 m intervals and matches the SQL grid.
2. Keep the grid ID and run **Centroids**. Use **Extract by location** on the centroids with predicate **are within** and comparison layer `boundary`. Keep the resulting points. This tests cell centers and avoids changing the test point for partly covered squares.
3. Run **Join attributes by nearest** three times. The first input is the retained points; for each subsequent join use the previous output. Join to `roads`, `universities`, then `cafes` in that order. Choose **1** nearest neighbor and leave maximum distance empty. After each join, use **Refactor fields** to rename the new `distance` to `d_road_m`, `d_uni_m` or `d_cafe_m`, keeping the ID and existing distance columns. This measures from each center to the nearest street geometry or facility point.
4. With **Field calculator**, create an integer field named `pass_count` using the expression below. Use full-precision inputs. An empty reference layer makes that criterion unknown. Pause to inspect the input when a distance is NULL.

```text
to_int("d_road_m" <= 100)
+ to_int("d_uni_m" <= 800)
+ to_int("d_cafe_m" >= 250)
```

5. Use **Join attributes by field value** to transfer center results back to the original square polygons on grid ID. Discard non-matching polygons. Apply **Categorized** symbology to `pass_count` using classes 0–3. To compare edge shapes with an output that is clipped for display, clip polygons only after calculating the center results.

## Rebuild in PostGIS

Use PostgreSQL with PostGIS 3.1 or later. In a new empty project database named `nablus_pilot`, execute `CREATE EXTENSION postgis;`. Open a terminal with GDAL and PostgreSQL client tools available (for example, OSGeo4W Shell on Windows for GDAL). Change directory to this GIS folder. Use the database connection settings issued by your instructor. The example uses PostgreSQL’s default local connection settings.

```sh
ogr2ogr -f PostgreSQL "PG:dbname=nablus_pilot" nablus.gpkg boundary roads cafes universities grid -lco GEOMETRY_NAME=geom -lco SCHEMA=public
psql -d nablus_pilot -v ON_ERROR_STOP=1 -f Recompute.sql
```

`Recompute.sql` independently builds grid squares from the boundary. It keeps centers inside the locality, finds nearest features and returns the count of cells passing zero, one, two or three conditions. It also varies the minimum cafe spacing while holding the other two thresholds fixed. The three spatial indexes help PostgreSQL find the nearest geometry. The SQL does not use the supplied grid as an input to the screen; that layer is available for comparison.

## Method references

- [QGIS vector analysis and site-selection exercise](https://docs.qgis.org/3.44/en/docs/training_manual/vector_analysis/basic_analysis.html)
- [PostGIS square-grid origin and index convention](https://postgis.net/docs/ST_SquareGrid.html)
- [PostGIS nearest-geometry distance operator](https://postgis.net/docs/geometry_distance_knn.html)
- [GDAL PostgreSQL import options](https://gdal.org/en/stable/drivers/vector/pg.html)

## Checks completed on 5 December 2026

QGIS 3.44.15 opened the saved project and resolved all six map layers using relative paths. PostgreSQL 18.6 with PostGIS 3.6.2 independently rebuilt 1,032 grid centers from the boundary and compared them to the supplied squares. Every center matched. The largest absolute difference was 0 m for all three measurements, and all 1,032 condition counts agreed. This checks the calculation on the saved inputs. Accuracy of mapped features and the business assumptions still require local checks.

| Check | Observed result |
|---|---:|
| 0 conditions passed | 0 cells |
| 1 condition passed | 302 cells |
| 2 conditions passed | 665 cells |
| 3 conditions passed | 65 cells |
| All three with 150 m cafe spacing | 90 cells |
| All three with 350 m cafe spacing | 43 cells |

The PostGIS run used an isolated local database and imported the actual GeoPackage geometries into it. QGIS Processing also rebuilt the 200 m grid, extracted centers inside the locality and ran all three nearest-feature joins. Its 1,032 counts all agreed. The maximum street-distance difference was below 0.000001 m. The other two distances matched exactly.

