"""Independent PyQGIS area check using the shipped vectors and the same CRS."""
import json
from pathlib import Path

from qgis.core import (QgsApplication, QgsCoordinateReferenceSystem, QgsCoordinateTransform,
                       QgsGeometry, QgsProject, QgsVectorLayer)

ROOT = Path(__file__).resolve().parents[1]
GIS = ROOT / "GIS"
PLAN = ROOT / "Planning" / "data"
EXPECTED = {500: 5201250.3, 800: 2534084.9}
RESIDENTIAL = {"سكن أ", "سكن أ باحكام خاصة", "سكن أ باحكام خاصة 2",
               "سكن ب باحكام خاصة", "سكن ب باحكام خاصة 2", "سكن ج"}


def school_features(path, transform):
    # QGIS exposes a mixed GeoJSON as multiple OGR geometry-type sublayers.
    features = json.loads(path.read_text(encoding="utf-8"))["features"]
    for feature in features:
        geometry = feature["geometry"]
        if geometry["type"] == "Point":
            from qgis.core import QgsPointXY
            result = QgsGeometry.fromPointXY(QgsPointXY(*geometry["coordinates"]))
        elif geometry["type"] == "Polygon":
            from qgis.core import QgsPointXY
            result = QgsGeometry.fromPolygonXY([[QgsPointXY(*point) for point in ring]
                                                for ring in geometry["coordinates"]])
        elif geometry["type"] == "MultiPolygon":
            from qgis.core import QgsPointXY
            result = QgsGeometry.fromMultiPolygonXY([[[QgsPointXY(*point) for point in ring]
                                                      for ring in polygon] for polygon in geometry["coordinates"]])
        else:
            raise ValueError(geometry["type"])
        result.transform(transform)
        yield result


def main():
    application = QgsApplication([], False)
    application.initQgis()
    project = QgsProject.instance()
    if not project.read(str(GIS / "Nablus final site selection.qgz")):
        raise RuntimeError("QGIS could not open the original project.")
    layers = list(project.mapLayers().values())
    if len(layers) != 9 or not all(layer.isValid() for layer in layers):
        raise RuntimeError("Some project layers failed to open.")
    boundary_layer = QgsVectorLayer(str(GIS / "nablus.gpkg") + "|layername=boundary", "boundary", "ogr")
    zoning_layer = QgsVectorLayer(str(GIS / "final.gpkg") + "|layername=study_plan", "zoning", "ogr")
    if not boundary_layer.isValid() or not zoning_layer.isValid():
        raise RuntimeError("Reference layers failed to open.")
    boundary = next(boundary_layer.getFeatures()).geometry()
    residential = QgsGeometry.unaryUnion([row.geometry().intersection(boundary)
                                         for row in zoning_layer.getFeatures() if row["zone_ar"] in RESIDENTIAL])
    to_metres = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:4326"),
                                      QgsCoordinateReferenceSystem("EPSG:32636"), project)
    schools = list(school_features(PLAN / "schools.geojson", to_metres))
    print(f"Opened all {len(layers)} original QGIS layers.")
    # Both engines approximate a quarter circle with 32 line segments.
    for distance, expected in EXPECTED.items():
        nearby = [school.buffer(distance, 32) for school in schools if school.distance(boundary) <= distance]
        result = residential.difference(QgsGeometry.unaryUnion(nearby)).area()
        delta = abs(result - expected)
        print(f"{distance} m: {result:.2f} m²; difference from web result {delta:.2f} m².")
        if delta > 1:
            raise AssertionError(f"Buffer subtraction differs by {delta:.2f} m²")
    project.clear()


if __name__ == "__main__":
    main()
