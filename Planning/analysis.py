"""Read-only spatial and statistical operations for the Nablus planning pilot."""
import csv
import json
import re
import sqlite3
from functools import lru_cache
from pathlib import Path

from pyproj import Transformer
from shapely import from_wkb, transform
from shapely.geometry import Point, mapping, shape
from shapely.ops import unary_union
from shapely.strtree import STRtree

HERE = Path(__file__).resolve().parent
GIS = HERE.parent / "GIS"
DATA = HERE / "data"
TO_METRES = Transformer.from_crs(4326, 32636, always_xy=True).transform
TO_WGS84 = Transformer.from_crs(32636, 4326, always_xy=True).transform
PCBS_URL = "https://microdata.pcbs.gov.ps/statisticsIndicatorsTables.aspx?lang=ar&table_id=698"
PLAN_URL = "https://orthophotos.geomolg.ps/adaptor/rest/services/UrbanMasterPlans_Approved_03/MapServer/1"
BOUNDARY_URL = "https://geosmarthosting.undp.org/arcgis/rest/services/Hosted/Administative_boundaries/FeatureServer/0"
OSM_URL = "https://www.openstreetmap.org/copyright"
NABLUS_PCBS = "150920"
NABLUS_BOUNDARY = "11150920"
RESIDENTIAL = {"سكن أ", "سكن أ باحكام خاصة", "سكن أ باحكام خاصة 2", "سكن ب باحكام خاصة",
               "سكن ب باحكام خاصة 2", "سكن ج"}


def feature(geometry, **properties):
    return {"type": "Feature", "geometry": mapping(transform(geometry, TO_WGS84, interleaved=False)),
            "properties": properties}


def gpkg_layers(filename, queries):
    uri = (GIS / filename).resolve().as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    try:
        return [connection.execute(query).fetchall() for query in queries]
    finally:
        connection.close()


def gpkg_geometry(blob):
    if blob[:2] != b"GP":
        raise ValueError("Invalid GeoPackage geometry header.")
    envelope = (blob[3] >> 1) & 7
    return from_wkb(blob[8 + (0, 32, 48, 48, 64)[envelope]:])


@lru_cache(maxsize=1)
def zoning():
    plans, = gpkg_layers("final.gpkg", [
        "SELECT geom, objectid, zone_ar, ref_molg, year FROM study_plan ORDER BY objectid"])
    geometry = [gpkg_geometry(row[0]) for row in plans]
    return geometry, [row[1:] for row in plans], STRtree(geometry), unary_union(geometry)


@lru_cache(maxsize=1)
def boundary():
    data = json.loads((GIS / "Nablus_locality.geojson").read_text(encoding="utf-8-sig"))
    row, = data["features"]
    if str(row["properties"]["loccode"]) != NABLUS_BOUNDARY:
        raise ValueError("The Nablus locality code did not match.")
    return transform(shape(row["geometry"]), TO_METRES, interleaved=False)


@lru_cache(maxsize=1)
def schools():
    path = DATA / "schools.geojson"
    if not path.is_file():
        raise ValueError("طبقة المدارس غير متاحة. يلزم استيراد بيانات OpenStreetMap أولاً.")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not data["features"]:
        raise ValueError("طبقة المدارس فارغة؛ لا يمكن تقدير التغطية.")
    rows = [(transform(shape(row["geometry"]), TO_METRES, interleaved=False), row["properties"])
            for row in data["features"]]
    return rows, data["source"]


def catalogue():
    return [
        {"layer": "study_plan", "source": PLAN_URL, "coverage": "Nablus locality, partial",
         "version": "N019 (2013) and N001 (2023), supplied GeoMOLG copy",
         "fields": ["objectid", "zone_ar", "ref_molg", "year"], "queries": ["point", "area", "school_gap"]},
        {"layer": "schools", "source": OSM_URL, "coverage": "Nablus and surrounding query rectangle",
         "version": schools()[1]["snapshot"] if (DATA / "schools.geojson").is_file() else "unavailable",
         "fields": ["osm_id", "name"], "queries": ["nearby", "school_gap"]},
        {"layer": "boundary", "source": BOUNDARY_URL, "coverage": "Nablus locality",
         "version": "retrieved 2026-12-05, boundary vintage unspecified",
         "fields": ["loccode", "namear", "nameen"], "queries": ["study_area"]},
        {"layer": "pcbs_698", "source": PCBS_URL, "coverage": "Nablus Governorate localities",
         "version": "2017–2026 mid-year projections", "fields": ["code", "name", "year", "persons"],
         "queries": ["population", "growth"]},
    ]


def point(lon, lat):
    if not -180 <= lon <= 180 or not -90 <= lat <= 90:
        raise ValueError("إحداثيات غير صالحة.")
    return Point(*TO_METRES(lon, lat))


def study_area(locality="نابلس", bbox=None):
    if locality.strip().casefold() not in {"نابلس", "نابْلُس", "nablus", NABLUS_PCBS, NABLUS_BOUNDARY}:
        raise ValueError("تتوفر طبقة التخطيط لنطاق تجمع نابلس فقط.")
    geometry = boundary()
    if bbox is not None:
        if len(bbox) != 4 or bbox[0] >= bbox[2] or bbox[1] >= bbox[3]:
            raise ValueError("حدد مستطيلاً صالحاً داخل نطاق نابلس.")
        point(bbox[0], bbox[1])
        point(bbox[2], bbox[3])
        from shapely.geometry import box
        geometry = geometry.intersection(transform(box(*bbox), TO_METRES, interleaved=False))
    if geometry.area == 0:
        raise ValueError("النطاق المحدد خارج حدود تجمع نابلس.")
    return geometry


def geometry_parts(geometry):
    if geometry.is_empty:
        return
    if geometry.geom_type == "Polygon":
        yield geometry
    elif geometry.geom_type in {"MultiPolygon", "GeometryCollection"}:
        for part in geometry.geoms:
            yield from geometry_parts(part)


def land_use_at(lon, lat):
    location = point(lon, lat)
    geometry, records, index, _ = zoning()
    if not boundary().covers(location):
        return {"status": "outside_locality", "features": [], "source": PLAN_URL}
    found = []
    for position in sorted(index.query(location, predicate="intersects")):
        objectid, designation, plan, year = records[position]
        found.append(feature(geometry[position], objectid=objectid, designation=designation, plan=plan, year=year))
    return {"status": "covered" if found else "uncovered", "features": found, "source": PLAN_URL}


def land_use_areas(bbox=None):
    area = study_area(bbox=bbox)
    geometry, records, index, coverage = zoning()
    categories = {}
    for position in index.query(area, predicate="intersects"):
        designation = records[position][1]
        categories.setdefault(designation, []).append(geometry[position].intersection(area))
    values = []
    for label, pieces in categories.items():
        total = unary_union(pieces).area
        if total > 0:
            values.append({"designation": label, "area_m2": round(total, 2), "share_pct": round(100 * total / area.area, 2)})
    return {"rows": sorted(values, key=lambda row: -row["area_m2"]), "area_m2": round(area.area, 2),
            "uncovered_m2": round(area.difference(coverage).area, 2), "source": PLAN_URL,
            "note": "قد تتداخل تصنيفات الاستعمال؛ لذا قد يتجاوز مجموع النسب ١٠٠٪."}


def nearby_schools(lon, lat, distance_m=500):
    validate_distance(distance_m)
    location = point(lon, lat)
    if not boundary().covers(location):
        raise ValueError("النقطة خارج نطاق تجمع نابلس.")
    rows, source = schools()
    matches = [(location.distance(geometry), geometry, attrs) for geometry, attrs in rows
               if location.distance(geometry) <= distance_m]
    return {"distance_m": distance_m, "source": source, "features": [
        feature(geometry, **attrs, distance_m=round(distance, 1))
        for distance, geometry, attrs in sorted(matches, key=lambda row: row[0])]}


def validate_distance(distance_m):
    if distance_m not in range(1, 1501):
        raise ValueError("أدخل مسافة صحيحة بين ١ و١٥٠٠ متر.")


def school_gap(distance_m=500, bbox=None):
    validate_distance(distance_m)
    area = study_area(bbox=bbox)
    school_rows, source = schools()
    rectangle = source["bbox"]
    from shapely.geometry import box
    if not transform(box(*rectangle), TO_METRES, interleaved=False).covers(area.buffer(distance_m)):
        raise ValueError("طبقة المدارس لا تغطي كامل الحافة المطلوبة لهذه المسافة.")
    nearby = [(geometry, attrs) for geometry, attrs in school_rows if geometry.distance(area) <= distance_m]
    buffers = unary_union([geometry.buffer(distance_m, quad_segs=32) for geometry, _ in nearby])
    geometry, records, index, coverage = zoning()
    residential = []
    for position in sorted(index.query(area, predicate="intersects")):
        objectid, label, plan, year = records[position]
        if label in RESIDENTIAL:
            clipped = geometry[position].intersection(area)
            if clipped.area > 0:
                residential.append((clipped, objectid, label, plan, year))
    gap_features = []
    gaps = []
    for clipped, objectid, label, plan, year in residential:
        for polygon in geometry_parts(clipped.difference(buffers)):
            gaps.append(polygon)
            gap_features.append(feature(polygon, layer="gap", objectid=objectid, designation=label,
                                        plan=plan, year=year, area_m2=round(polygon.area, 1)))
    return {
        "distance_m": distance_m, "crs": "EPSG:32636", "method": "straight_line_to_mapped_school_geometry",
        "area_m2": round(area.area, 1), "residential_m2": round(unary_union([row[0] for row in residential]).area, 1),
        "gap_m2": round(unary_union(gaps).area, 1), "gap_parts": len(gaps), "schools_used": len(nearby),
        "plan_uncovered_m2": round(area.difference(coverage).area, 1),
        "sources": {"schools": source, "plan": PLAN_URL, "boundary": BOUNDARY_URL},
        "features": [feature(area, layer="boundary"), *gap_features,
                     *(feature(geometry, **attrs, layer="school") for geometry, attrs in nearby)],
    }


@lru_cache(maxsize=1)
def population_rows():
    with (DATA / "pcbs_698.csv").open(encoding="utf-8", newline="") as csv_file:
        return {row["code"]: row for row in csv.DictReader(csv_file)}


def population(code=NABLUS_PCBS, year=2026):
    row = population_rows().get(code)
    if row is None or not row.get(str(year)):
        raise ValueError("قيمة الإسقاط غير متاحة لهذا الرمز والسنة.")
    return {"locality": row["name"], "code": code, "geography": "locality",
            "period": f"mid-{year}", "value": int(row[str(year)]), "unit": "persons",
            "data_type": "population projection", "source": PCBS_URL}


def growth(start=2020, end=2026, order="absolute"):
    if start >= end or start not in range(2017, 2027) or end not in range(2017, 2027):
        raise ValueError("اختر سنتين متتاليتين زمنياً ضمن ٢٠١٧–٢٠٢٦.")
    if order not in {"absolute", "percent"}:
        raise ValueError("اختر ترتيباً حسب العدد أو النسبة.")
    rows = []
    for code, row in population_rows().items():
        if row.get(str(start)) and row.get(str(end)):
            initial, final = int(row[str(start)]), int(row[str(end)])
            if initial > 0:
                rows.append({"code": code, "name": row["name"], "start": initial, "end": final,
                             "growth": final - initial, "growth_pct": 100 * (final - initial) / initial,
                             "mapped_pilot": code == NABLUS_PCBS})
    key = "growth" if order == "absolute" else "growth_pct"
    ranked = sorted(rows, key=lambda row: (-row[key], row["code"]))
    for row in ranked:
        row["growth_pct"] = round(row["growth_pct"], 2)
    return {"start_year": start, "end_year": end, "order": order, "data_type": "population projection",
            "geography": "locality", "unit": "persons", "source": PCBS_URL,
            "rows": ranked}


@lru_cache(maxsize=1)
def document_index():
    return json.loads((DATA / "documents.json").read_text(encoding="utf-8"))


def documents(query, scope="all"):
    if scope not in {"all", "nablus_plan", "general"}:
        raise ValueError("اختر نطاق بحث معروفاً.")
    tokens = set(re.findall(r"\w+", query.casefold()))
    matches = []
    for passage in document_index():
        if scope != "all" and passage["scope"] != scope:
            continue
        score = len(tokens.intersection(passage["keywords"].split()))
        if score:
            matches.append((score, {key: value for key, value in passage.items() if key != "keywords"}))
    matches.sort(key=lambda pair: -pair[0])
    return {"passages": [value for _, value in matches[:4]], "local_plan_text_available": False,
            "note": "نسخة GeoMOLG تحتوي على تصنيفات مكانية. النص التنظيمي الخاص بمخطط نابلس غير متاح في حزمة المشروع."}
