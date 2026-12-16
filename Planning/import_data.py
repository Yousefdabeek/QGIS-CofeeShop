"""Convert the downloaded PCBS table and Nablus OSM snapshot into local inputs."""
import argparse
import csv
import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

from shapely import make_valid
from shapely.geometry import Point, Polygon, mapping

BBOX = [35.13, 32.14, 35.37, 32.31]
OVERPASS = "https://overpass.openstreetmap.fr/api/interpreter"
QUERY = '[out:json][timeout:45];nwr["amenity"="school"](32.14,35.13,32.31,35.37);out geom;'
PCBS = "https://www.pcbs.gov.ps/Statistics/LoadStatisticsTable?table_id=698&culture=ar"


def normalize_name(name):
    return re.sub(r"[^\w]+", "", "".join(ch for ch in unicodedata.normalize("NFKD", name.casefold())
                                         if not unicodedata.combining(ch)))


def school_name(item):
    tags = item["tags"]
    return tags.get("name:ar") or tags.get("name") or tags.get("name:en") or ""


def collect_schools(raw):
    areas, points = [], []
    for obj in raw["elements"]:
        label = school_name(obj)
        record = {"osm_id": f"{obj['type']}/{obj['id']}", "name": label or "مدرسة دون اسم"}
        if obj["type"] == "node":
            points.append((Point(obj["lon"], obj["lat"]), label, record))
        elif obj["type"] == "way" and obj.get("geometry"):
            coordinates = [(point["lon"], point["lat"]) for point in obj["geometry"]]
            if len(coordinates) < 4 or coordinates[0] != coordinates[-1]:
                raise ValueError(f"Open school way requires review: {record['osm_id']}")
            repaired = make_valid(Polygon(coordinates))
            if repaired.geom_type not in {"Polygon", "MultiPolygon"} or repaired.area == 0:
                raise ValueError(f"School way requires geometry review: {record['osm_id']}")
            areas.append((repaired, label, record))
        else:
            raise ValueError(f"Unsupported school geometry requires review: {record['osm_id']}")
    keep = list(areas)
    for point, label, record in points:
        for area, area_label, area_record in areas:
            if area.covers(point) and (not label or not area_label or normalize_name(label) == normalize_name(area_label)):
                if label and not area_label and area_record["name"] == "مدرسة دون اسم":
                    area_record["name"] = label
                break
        else:
            keep.append((point, label, record))
    return {"type": "FeatureCollection",
            "source": {"name": "OpenStreetMap contributors", "url": "https://www.openstreetmap.org/copyright",
                       "license": "ODbL", "endpoint": OVERPASS, "query": QUERY, "bbox": BBOX,
                       "snapshot": raw["osm3s"]["timestamp_osm_base"], "raw_objects": len(raw["elements"]),
                       "deduplicated_objects": len(keep)},
            "features": [{"type": "Feature", "geometry": mapping(geometry), "properties": attrs}
                         for geometry, _, attrs in keep]}


def pcbs_rows(raw):
    table = defaultdict(list)
    for cell in raw["TableData"]:
        if cell["id"] != 698:
            raise ValueError("Expected PCBS table 698.")
        table[cell["row"]].append(cell["value"].strip())
    years = [str(year) for year in range(2017, 2027)]
    if table[0][2:] != years:
        raise ValueError("Unexpected PCBS year columns.")
    rows = [row for key, row in sorted(table.items()) if key and row[1]]
    if any(len(row) != 12 or not re.fullmatch(r"\d{6}", row[1]) for row in rows):
        raise ValueError("Unexpected PCBS data row.")
    if len({row[1] for row in rows}) != len(rows):
        raise ValueError("Unexpected duplicate PCBS locality code.")
    return ["name", "code", *years], rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("overpass_json", type=Path)
    parser.add_argument("pcbs_json", type=Path)
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parent / "data")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    schools = collect_schools(json.loads(args.overpass_json.read_text(encoding="utf-8-sig")))
    columns, rows = pcbs_rows(json.loads(args.pcbs_json.read_text(encoding="utf-8-sig")))
    with (args.output / "pcbs_698.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(columns)
        writer.writerows(rows)
    (args.output / "schools.geojson").write_text(json.dumps(schools, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {len(schools['features'])} school geometries and {len(rows)} PCBS localities.")
