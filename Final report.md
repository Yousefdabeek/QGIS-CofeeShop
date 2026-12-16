# Intelligent Business Location Finder
## Final report · Student-oriented coffee shops in Nablus, Palestine

### Research question

Which parts of the Nablus locality should a team visit first when searching for premises for a student-oriented coffee shop? The unit of comparison is a 200 m grid cell. Its centre is a repeatable test point. Actual doors, parcels and businesses can vary within one square.

### Data and provenance

| Source | Use |
|---|---|
| OpenStreetMap via Geofabrik, snapshot 4 December 2026, 21:21 UTC | Selected streets for proximity, mapped cafés for competition, mapped university points for student access, and buildings for context. The original context covers the locality and a 1.5 km margin. |
| UNDP GeoSmart Localities_Palestine | Nablus locality polygon, code 11150920, around 41.22 km². The service gives no clear boundary vintage. |
| Supplied master_plan.gpkg | Thematic approved urban master plans, 57,118 source features, Palestine 1923 / Palestine Grid (EPSG:28191). The snapshot records land use, community, plan number, status and approval date where populated. |
| PCBS locality projections | 184,152 projected residents in mid-2026. This figure provides citywide context. |

The GeoMOLG endpoint listed in the file metadata currently presents a login. The analysis uses the user-supplied copy. Source SHA-256 is `0d1a414a60977f918df60aafa092da254ae8d86411b6974d079cacbed120ccce`. [GeoMOLG layer](https://orthophotos.geomolg.ps/adaptor/rest/services/UrbanMasterPlans_Approved_03/MapServer/1) · [OSM attribution](https://www.openstreetmap.org/copyright) · [Geofabrik extract](https://download.geofabrik.de/asia/israel-and-palestine.html) · [PCBS table](https://www.pcbs.gov.ps/Statistics/LoadStatisticsTable?table_id=698&culture=en)

### Spatial method and course alignment

We followed the steps in *SpattialAnalysisProcess(1)*, slides 3–7, and adapted the near/far conditions shown in its Nablus school example on slide 12. The sequential conditions follow the coffee shop's equivalent of the ice-cream shop exercise in *Advanced_PostGIS_Lesson4(2)*, slides 16–20. We projected the study inputs to WGS 84 / UTM 36N (EPSG:32636), used a fixed grid, calculated straight-line distances in metres, and evaluated how classification changed when a threshold changed.

| Baseline filter, in order | Centres remaining |
|---|---:|
| Inside the locality | 1,032 |
| Within 100 m of a selected street | 777 |
| Also within 800 m of a mapped university feature | 114 |
| Also at least 250 m from a mapped café | 65 |

QGIS Processing and PostGIS independently reproduced all 1,032 baseline classifications. At minimum café separations of 150, 250 and 350 m, the corresponding baseline counts are 90, 65 and 43. Excluding the unnamed university point from the original 250 m run leaves 47. These are sensitivity tests on plausible pilot assumptions. They do not estimate sales or predict whether a business will succeed.

### Interpretation and validation

Campus points approximate demand, while surveyed gates and actual walking routes would better represent student access. Existing mapped cafés can be missing or out of date. A café gap can indicate limited supply or weak demand. A grid centre inside a mapped land-use polygon supports an initial planning screen. A municipality must confirm permitted use at the actual address, including any parcel restrictions and commercial licensing. Candidate validation should record storefront availability, crossing conditions, stairs, pedestrian counts and rent on comparable days. Citywide population cannot rank cells. Terrain and network travel times were outside the final numerical model.

### Master-plan overlay and final shortlist

We selected the Nablus-labelled N019 plan (2013) and N001 road amendment (2023). We repaired 12 invalid selected geometries, transformed them to EPSG:32636 and clipped them to the study locality. The overlay retained 2,977 polygons, including 342 with one of 13 explicitly commercial labels. The included plan polygons cover 28.06 km², or 68.07% of the locality. Exact labels and geometry checks are preserved in GIS/final_metrics.json.

A centre qualifies if the three distance conditions pass and its point is covered by a commercial polygon without also being covered by another mapped use. Other uses, overlap and absent coverage are tracked separately. For ordering qualifying cells, we calculate the share of each cell inside the locality that falls in commercial land after subtracting overlapping other uses. We sort by descending share, then shortest campus distance, then cell ID.

| Café minimum | Distance rules only | After master-plan screen |
|---|---:|---:|
| 150 m | 90 | 2 |
| 250 m | 65 | **1** |
| 350 m | 43 | 0 |

At 250 m, 61 of the 65 passing centres fall in other mapped uses and three are outside the plan coverage. The only qualifying cell is **711800_3567400**, centred at **32.224155° N, 35.248626° E**. The point is 10.7 m from a mapped street, 605.7 m from a university point and 293.6 m from a mapped café. Its Arabic designation is **تجاري طولي باحكام خاصة 4**, a linear commercial zone with special provisions. Only **12.0% of the square** is exclusively commercial. A majority-commercial condition would leave zero cells, while using only the named campuses still leaves this same candidate under the 250 m rule. These tests make the commercial strip within that cell the priority for a field check.

### Reproducing the result

Open the final QGIS project and inspect the shortlist, zoning and baseline feature layers. Use the attribute table to see the measurements behind the candidate. GIS/final_analysis.py rebuilds the overlay from the original master_plan.gpkg and baseline nablus.gpkg. GIS/Audit final results.sql checks counts and ranking from the materialized final GeoPackage. GIS/Recompute.sql reproduces the original proximity analysis in PostGIS; GIS/Reproduce.md gives the import instructions. The original master plan remains a separate input. The project embeds the clipped features necessary to inspect the results offline.

### Language-model interface

The assistant uses local Qwen2.5-1.5B-Instruct. It interprets English scenario questions as a minimum café separation, a campus scope or a request to display the published planning shortlist. The application validates those settings and applies them to measured GIS data. Use the GIS sensitivity table for alternative zoning thresholds. The map shows the settings and results together. Road and campus thresholds are fixed at 100 and 800 m. Unusual phrasing can still need rewording, so inspect the settings returned by the model. The QGIS analysis can be repeated directly with the supplied spatial data.

The candidate centre is approximately **2.46 m from the edge** of its containing source polygon (OBJECTID 46538). The datum transformation has a nominal accuracy of 2 m and the source positional error is unknown. A site visit and a parcel-level planning check are necessary before relying on the classification.

