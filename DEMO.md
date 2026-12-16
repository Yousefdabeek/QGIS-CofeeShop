# Nablus school-planning pilot

## Open on Windows

Double-click **Start Planning.cmd**. Keep its terminal open during the demo. If the browser does not open automatically, go to [the local app](http://127.0.0.1:8770/). The portable Windows x64 ZIP includes Python and its libraries. For a Git checkout, run the source setup below once. The launcher then uses the local .venv automatically. The map, projections and indexed references are available offline.

1. Click **٥٠٠ متر**. The orange polygons are portions of planned residential land outside straight-line buffers around mapped schools.
2. Click **٨٠٠ متر والنمو**, or type **غيّر المسافة إلى ٨٠٠ متر ورتّب التجمعات حسب النمو السكاني وكبّر المضلعات**. The wider buffers remove more land from the unserved area. **تكبير النتائج** fits all gap polygons. Open **تكبير أكبر الأجزاء السكنية** to zoom to an individual polygon. **تنزيل GeoJSON** exports the result for QGIS.
3. Scroll the PCBS table. The default ranking is by absolute projected growth from mid-2020 to mid-2026. Nablus ranks first in the included published locality rows, from 164,758 to 184,152, an increase of 19,394 or 11.77%. Governorate totals and the aggregate “Other Localities” row are excluded. The map covers Nablus locality only.
4. Expand **مراجع التخطيط** and **أدوات MCP المستخدمة**. Show the cited general-regulation entries and the tools called. The actual Nablus plan provisions were unavailable.
5. For another example, click a point on the map and ask **ما استعمال الأرض عند هذه النقطة؟**. Or use **رسم نطاق**, drag a rectangle, and ask **ما مساحات استعمالات الأراضي؟**.

| School buffer | Planned residential gap | Polygon fragments |
| --- | ---: | ---: |
| 500 m | 5,201.3 dunams | 515 |
| 800 m | 2,534.1 dunams | 208 |

**What to say in the discussion**

> The browser sends the question and selected map area to a local app. It identifies the operation and calls read-only MCP tools. The GIS tool subtracts 500- or 800-metre school buffers from planned residential polygons. A second tool ranks PCBS projections at their published locality level. A third retrieves planning references and cites their articles. We show the original plan’s zoning geometries and flag that we still need its written provisions.

**Why can’t we call the gap a confirmed need for a new school?** The map estimates straight-line coverage from mapped school grounds or points. It does not measure pedestrian routes, school capacity, enrolment or demand. Mapped facilities may be incomplete. The included plan covers 68.07% of the locality. The gap is calculated only over explicitly residential mapped categories.

## Run from source

From this project folder, use Python 3.12 with the Windows Python launcher.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r Planning\requirements.txt
.\.venv\Scripts\python.exe Planning\web.py --open
```

For an external MCP client, use the same Python as its command and the absolute path to `Planning/mcp_server.py` as its argument. It speaks MCP over stdio. The website uses the same server through a real MCP client session. The default intent router uses explicit Arabic and English patterns so the demonstrated queries work without a model. If the original project's local Qwen server is running at port 8081, set `$env:NABLUS_USE_LOCAL_MODEL = '1'` before launching the website to enable optional retrieval-grounded text synthesis. The cited retrieval results stay visible and the optional model path has a timeout and a fallback.

## Data and scope

- **OpenStreetMap schools.** The supplied Overpass snapshot is dated 16 December 2026 at 19:00 UTC. The query covers 35.13°–35.37° E and 32.14°–32.31° N, outside the pilot boundary as well as inside it. It yielded 271 tagged objects. The import retained 214 geometries after deduplicating points inside matching or unnamed school grounds. Overlapping grounds and spelling differences can still require review. Distance is to the mapped point or grounds geometry. [OpenStreetMap attribution and ODbL](https://www.openstreetmap.org/copyright)
- **GeoMOLG zoning.** The supplied copy includes N019 (2013) and N001 (2023) geometry, zone names and plan references. The analysis includes only explicitly residential labels and uses the union of gap fragments to avoid double-counting overlapped area. Geometry operations use EPSG:32636. [GeoMOLG layer](https://orthophotos.geomolg.ps/adaptor/rest/services/UrbanMasterPlans_Approved_03/MapServer/1)
- **PCBS table 698.** The import retains 62 published locality rows. The Nablus locality is mapped through the explicit correspondence between GeoSmart code `11150920` and PCBS code `150920`. Other PCBS rows are compared in the table without joining them to geometry. A drawn area changes GIS results; the published population remains a locality-level projection. [PCBS published table](https://microdata.pcbs.gov.ps/statisticsIndicatorsTables.aspx?lang=ar&table_id=698) · [GeoSmart locality layer](https://geosmarthosting.undp.org/arcgis/rest/services/Hosted/Administative_boundaries/FeatureServer/0)
- **Planning index.** Indexed summaries are general regulation references, identified by article. They support source retrieval but do not establish a parcel-level permission or replace the missing written provisions for the Nablus plan. [General regulation text](https://mjr.ogb.gov.ps/Decrees/ViewText/23012/)
- **Pilot boundary.** The implemented workflows are school siting, nearby schools, point zoning, land-use area summaries, locality projections and document lookup. Walking networks, other municipalities’ zoning, the other integrated planning scenarios and the missing Nablus plan text remain outside this pilot.

Regenerate the cleaned inputs from the included source snapshots with the Python environment used above.

```powershell
.\.venv\Scripts\python.exe -X utf8 -B Planning\import_data.py Planning\data\osm-overpass-source.json Planning\data\pcbs-698-source.json
.\.venv\Scripts\python.exe -X utf8 -B -m unittest discover -s Planning -v
```

The tests exercise 26 Arabic requests, source and spatial checks, and the real MCP pilot and follow-up. `Planning/verify_qgis.py` separately verifies the results in QGIS 3.44.16. The 500 m area agreed within 0.04 m² and the 800 m area within 0.03 m². To reproduce, run the script using the QGIS installation's `python-qgis-ltr.bat`.
