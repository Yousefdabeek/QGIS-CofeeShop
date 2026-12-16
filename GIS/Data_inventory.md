# Data inventory · Nablus coffee-shop pilot

Downloaded and processed on 5 December 2026. The unit of comparison is a 200 m square with its center inside the Nablus locality. An OSM feature is one mapped object. Individual streets may contain multiple ways, and two campus features can belong to one institution.

| GeoPackage layer | Geometry used | Source or selection | In the locality¹ | In the analysis context² | Interpretation |
|---|---|---|---:|---:|---|
| boundary | Polygon | UNDP-hosted Localities_Palestine, loccode 11150920 | 1 | 1 | Study extent; area measured after projection is 41.22 km². |
| roads | Multiline | OSM ways with highway in primary, secondary, tertiary, residential, unclassified, pedestrian, living_street | 1,388 | 2,146 | Nearness to a selected street. Footways, tracks, service ways and motorway links excluded. Street proximity does not measure customer access or traffic. |
| buildings | Multipolygon | OSM areas with a building value other than no | 3,810 | 4,845 | Context only. Footprints do not identify occupants or residents. |
| cafes | Point | OSM amenity=cafe nodes and area representative points | 44 | 48 | Potential competition. Seven context objects have no name. Unmapped shops or differently tagged competitors can change the result. |
| universities | Point | OSM amenity=university nodes and area representative points | 3 | 3 | Two mapped An-Najah campuses, one unnamed node. A point inside a campus polygon approximates proximity. An entrance or walking route can be elsewhere. |
| osm_boundaries | Multipolygon | Named administrative polygons with Nablus or نابلس in the main OSM name, within the inspected subset | 0 | 0 | No matching local polygon found by this test. The downloaded UNDP-hosted locality defines the study area. |
| grid | Polygon | Derived in UTM zone 36N, grid origin aligned to 200 m | 1,032 centers | — | Cell ID encodes lower-left easting and northing. Distances from centers are in metres. |

¹ For roads and buildings, a feature counts once if any part intersects the locality. For point layers, the representative point must intersect it. Counts do not measure lengths, household totals or distinct firms.
² The context is the locality plus 1,500 m. Lines and polygons are clipped to it. A wider extraction window allowed features at its edges to be assembled. The three thresholds (100, 800 and 250 m) all fit inside this margin. Distances greater than 1,500 m may overstate the distance to the nearest feature in the full regional dataset. Three eligible multipolygons in the wider extraction window had unreadable rings and were excluded before intersection testing.

## Files and lineage

The 122,186,518-byte regional PBF was retrieved via the Geofabrik latest link. Its published dated-file MD5 matched the downloaded file, **3e7a8ae7dbee1c752041f8b9b1f809bf**. The PBF replication timestamp is **4 December 2026 at 21:21:30 UTC**. A dated extract may age out of the server; the included GeoPackage preserves all pilot inputs needed for the grid analysis. SHA-256 checksums for the PBF and raw locality are in metrics.json. [Regional download page](https://download.geofabrik.de/asia/israel-and-palestine.html) · [Dated PBF](https://download.geofabrik.de/asia/israel-and-palestine/israel-and-palestine-261204.osm.pbf) · [Published checksum](https://download.geofabrik.de/asia/israel-and-palestine/israel-and-palestine-261204.osm.pbf.md5)

© OpenStreetMap contributors. The OSM-derived data are available under the Open Database Licence. The locality came separately from the service documented in Boundary_source.md. [OSM licence and attribution](https://www.openstreetmap.org/copyright) · [Localities service](https://geosmarthosting.undp.org/arcgis/rest/services/Hosted/Administative_boundaries/FeatureServer/0)

## Rebuild the extraction

Use the dated regional PBF linked above and keep the supplied Nablus_locality.geojson. The extraction script was tested on that specific PBF encoding. Other snapshots may require a change to the header timestamp reader. Run the following from the GIS folder in a Python environment with GDAL (OSM and GeoPackage drivers), Shapely 2, pyproj and matplotlib. The output folder may be new. If it already contains nablus.gpkg, the script stops to protect the saved results.

~~~shell
python analyze.py israel-and-palestine-261204.osm.pbf Nablus_locality.geojson rebuilt
~~~

On Windows with QGIS installed, its bin/python-qgis-ltr.bat launcher can replace python. See Reproduce.md for rebuilding the distances from the packaged layers in QGIS or PostGIS.

## What changes when an assumption changes?

With all three university features, 65 centers pass the base screen. Dropping the unnamed university node gives 47. This is a sensitivity test. Validate the identity, location and entrance of that object before drawing conclusions. [Unnamed OSM object](https://www.openstreetmap.org/node/432035707)

The minimum competitor separation also matters. Holding the road and campus tests fixed, 90 cells pass at 150 m, 65 at 250 m, and 43 at 350 m. In the base run, cell 708600_3567600 is about 6.8 m from a selected street, 727.6 m from a university feature and 730.2 m from a mapped café. It serves as a worked example and still requires a site visit.

