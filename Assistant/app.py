"""Nablus coffee-shop assistant. Run with Python 3.10+ from any directory."""
import argparse
from contextlib import closing
import csv
import json
import math
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import sqlite3
import struct
from urllib.error import URLError
from urllib.request import Request, urlopen


HERE = Path(__file__).resolve().parent
DATABASE = HERE.parent / "GIS" / "nablus.gpkg"
SHORTLIST = HERE.parent / "GIS" / "shortlist.csv"
PLAN_DATABASE = HERE.parent / "GIS" / "final.gpkg"
MODEL_URL = "http://127.0.0.1:8081"
MODEL = "nablus-qwen"
PROMPT = """You translate an English GIS question to a JSON plan. Return only JSON.
The tool counts qualifying grid cells in Nablus and maps them. It supports one
minimum distance from an existing cafe and either all or only named university features.
The road limit is fixed at 100 m and the university limit is fixed at 800 m.
Set scope to all_campuses for a standard question. Set scope to named_campuses if
the user requests named campuses only or asks to exclude the unnamed university.
For unrelated questions, unavailable data, cell-specific questions, multiple scenarios,
or changes to the fixed road or university limit, use unsupported.
The published final shortlist is a separate fixed GIS result. For a request to
see the final shortlist or ranked commercial-plan candidates, set scope to
planning_shortlist and cafe_spacing_m to 250. Other questions about legal
permits, specific parcels or new zoning scenarios are unsupported.
cafe_spacing_m is the single requested minimum cafe distance in whole metres.
When the question gives no new cafe distance, use 250. Do not invent a distance.
Only cafe spacing within 0 to 1500 metres is supported.
Examples:
Show the final planning shortlist. -> {"scope":"planning_shortlist","cafe_spacing_m":250}
How many grid cells pass the original rules? -> {"scope":"all_campuses","cafe_spacing_m":250}
Require 400 metres from competing coffee shops. -> {"scope":"all_campuses","cafe_spacing_m":400}
Only consider the named university campuses. -> {"scope":"named_campuses","cafe_spacing_m":250}
What if we drop the unnamed campus and use 150 m cafe spacing? -> {"scope":"named_campuses","cafe_spacing_m":150}
How much is rent at the best site? -> {"scope":"unsupported","cafe_spacing_m":250}
"""
SCOPES = ("all_campuses", "named_campuses", "planning_shortlist", "unsupported")


class QuestionError(ValueError):
    """A question or interpreted plan that the GIS tool cannot measure."""


class ModelError(RuntimeError):
    """The model is unavailable or its response cannot be used."""


def check_question(question):
    if not isinstance(question, str) or not 1 <= len(question.strip()) <= 600:
        raise QuestionError("Enter an English question with 1–600 characters.")
    return question.strip()


def check_supported_measurements(question, plan):
    """Catch common mismatches between a small model's plan and the requested metric."""
    lower = question.casefold().replace("é", "e")
    if re.search(r"\b(how many|count(?: the)?|number of)\s+(?:mapped\s+|existing\s+)?(?:cafes?|universit(?:y|ies)|roads?|buildings?|coffee shops?)\b", lower):
        raise QuestionError("This assistant counts eligible grid cells. Ask how many cells meet your rules.")
    if re.search(r"\b(rents?|income|revenues?|profits?|profitability|population|pedestrians?|footfall|traffic|zoning|sales|least expensive)\b", lower):
        raise QuestionError("The pilot has grid distances. It cannot answer that business or demographic question.")
    if re.search(r"\d[.,]\d|[-−]\s*\d|\b(km|kilomet(?:re|er)s?|miles?|feet|yards?)\b", lower):
        raise QuestionError("Write a distance as whole metres, such as 350 m.")
    spelled_numbers = r"(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand)"
    if re.search(r"\b" + spelled_numbers + r"\s*(?:m|metres?|meters?)\b", lower):
        raise QuestionError("Write your desired distance in digits, such as 350 m.")
    if re.search(r"\b(north(?:ern|east|west)?|south(?:ern|east|west)?|east(?:ern)?|west(?:ern)?|central|downtown|neighbou?rhood|district|old city|old town|half)\b", lower):
        raise QuestionError("The count covers the entire Nablus locality. Local-area filters are unavailable in this pilot.")
    if re.search(r"\b(old|new|single|specific|individual)\s+(?:university\s+)?campus\b|\bcampus\s+(?:named|called)\b", lower):
        raise QuestionError("Choose all university features or both named campuses together. Individual campus filters are unavailable.")
    # Excluding the unnamed feature is a supported campus choice. Other
    # negations can reverse a filter that this fixed-direction tool cannot run.
    affirmative = re.sub(r"\b(?:do not|don't|don’t|never)\s+(?:include|use|count|consider)\s+(?:the\s+)?unnamed\s+(?:university|campus|feature)\b", "", lower)
    affirmative = re.sub(r"\b(?:without|except)\s+(?:for\s+)?(?:the\s+)?unnamed (?:university|campus|feature)\b", "", affirmative)
    if re.search(r"\b(not|never|without|except)\b|\b\w+n['’]t\b", affirmative):
        raise QuestionError("Please state each rule positively, such as 'at least 350 m from a café' or 'named campuses only'.")
    if re.search(r"\bonly\s+(?:the\s+)?unnamed|\bunnamed (?:campus|university|feature) only\b", lower):
        raise QuestionError("Choose all university features or both named campuses together.")
    # Distances to roads and universities are fixed in this prototype. A mixed
    # clause that cannot be grounded unambiguously is returned for rephrasing.
    for clause in re.split(r"[,;?!]|\b(?:and|while|but|plus)\b", lower):
        numbers = set(map(int, re.findall(r"\d+", clause)))
        road = re.search(r"\b(road|street)s?\b", clause)
        campus_phrase = re.sub(r"\b(?:un)?named\s+(?:university\s+)?(?:universit(?:y|ies)|campus(?:es)?)\b", "", clause)
        campus = re.search(r"\b(universit(?:y|ies)|campus(?:es)?)\b", campus_phrase)
        if numbers and ((road and numbers != {100}) or (campus and numbers != {800})):
            raise QuestionError("The road limit is fixed at 100 m and the campus limit at 800 m. Give the café spacing in a separate clause.")
        if numbers and re.search(r"\b(cafes?|competitors?|coffee shops?)\b", clause):
            if re.search(r"\b(within|at most|closer than|no more than|less than|under|below|maximum|up to)\b|[<>]", clause):
                raise QuestionError("This pilot supports a minimum café separation. Ask for 'at least' a distance from a café.")
            if numbers != {plan["cafe_spacing_m"]}:
                raise QuestionError("The model's café-spacing value differs from the question. Please enter one spacing, such as 'at least 350 m from a café'.")


def model_request(path, payload=None, timeout=90):
    data = json.dumps(payload).encode() if payload is not None else None
    request = Request(MODEL_URL + path, data=data, headers={"Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except (URLError, TimeoutError, OSError, ValueError) as exc:
        raise ModelError("The local model is unavailable. Start the model server on port 8081 and retry.") from exc


def interpret(question):
    # Restrict possible numbers to explicit whole numbers plus the study default.
    numbers = {int(n) for n in re.findall(r"(?<![\w.])\d{1,8}(?![\w.])", question)}
    # Also accept customary spellings such as 350m without a space.
    numbers.update(int(n) for n in re.findall(r"(?<![\w.])(\d{1,8})m\b", question, re.I))
    choices = sorted({250, *numbers})
    schema = {
        "type": "object",
        "properties": {
            "scope": {"type": "string", "enum": list(SCOPES)},
            "cafe_spacing_m": {"type": "integer", "enum": choices},
        },
        "required": ["scope", "cafe_spacing_m"],
        "additionalProperties": False,
    }
    result = model_request("/v1/chat/completions", {
        "model": MODEL, "temperature": 0, "seed": 42, "max_tokens": 96,
        "messages": [{"role": "system", "content": PROMPT}, {"role": "user", "content": question}],
        "response_format": {"type": "json_object", "schema": schema},
    })
    try:
        plan = json.loads(result["choices"][0]["message"]["content"])
    except (KeyError, IndexError, ValueError, TypeError) as exc:
        raise ModelError("The model did not return a readable plan. Please rephrase your question.") from exc
    if not isinstance(plan, dict) or set(plan) != {"scope", "cafe_spacing_m"}:
        raise ModelError("The model returned an unexpected plan. Please rephrase your question.")
    if plan["scope"] not in SCOPES or type(plan["cafe_spacing_m"]) is not int:
        raise ModelError("The model returned an invalid setting. Please rephrase your question.")
    if plan["scope"] == "unsupported":
        raise QuestionError("Ask for the final planning shortlist, or one cell-count scenario with a minimum café spacing and a choice of campuses.")
    final_question = re.search(r"\b(shortlist|ranked|commercial|planning|zoning)\b", question, re.I)
    if plan["scope"] == "planning_shortlist":
        if not final_question or numbers or plan["cafe_spacing_m"] != 250 or re.search(
            r"\b(legal|permit|licensed|current|today|rent|parcel|named|unnamed|only|income|profit|change|except|without|not|eastern|western|northern|southern)\b",
            question, re.I):
            raise QuestionError("The final shortlist uses the published GIS and plan rules. Ask 'Show the final planning shortlist' to see the full set.")
    elif final_question:
        raise QuestionError("Planning results use a fixed published screen. Ask 'Show the final planning shortlist'.")
    if plan["cafe_spacing_m"] not in choices or not 0 <= plan["cafe_spacing_m"] <= 1500:
        raise QuestionError("Choose a café spacing between 0 and 1,500 metres, written as digits without a comma.")
    if plan["scope"] != "planning_shortlist":
        check_supported_measurements(question, plan)
    if any(n not in (100, 800, plan["cafe_spacing_m"]) for n in numbers):
        raise QuestionError("I could not match every number to this single scenario. Ask for one café spacing in metres; the road and university limits are fixed.")
    return plan, result.get("model", MODEL)


def named_campus_xy(blob):
    """Read a GeoPackage WGS84 / UTM 36N point, following its endian and envelope flags."""
    if blob[:2] != b"GP" or blob[2] != 0:
        raise ValueError("Invalid campus geometry.")
    flags = blob[3]
    order = "<" if flags & 1 else ">"
    if struct.unpack_from(order + "i", blob, 4)[0] != 32636:
        raise ValueError("Campus coordinates must use EPSG:32636.")
    envelope = (flags >> 1) & 7
    sizes = (0, 32, 48, 48, 64)
    if envelope >= len(sizes):
        raise ValueError("Unsupported GeoPackage envelope.")
    start = 8 + sizes[envelope]
    order = "<" if blob[start] else ">"
    if struct.unpack_from(order + "I", blob, start + 1)[0] != 1:
        raise ValueError("Expected a 2D university point.")
    return struct.unpack_from(order + "dd", blob, start + 5)


def measure(plan, db_path=DATABASE, shortlist_path=SHORTLIST, plan_db_path=PLAN_DATABASE):
    with closing(sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        campuses = [named_campus_xy(row[0]) for row in db.execute(
            "SELECT geom FROM universities WHERE trim(coalesce(name,'')) <> ''")]
        grid = db.execute("SELECT cell_id, d_road_m, d_uni_m, d_cafe_m, pass_count FROM grid ORDER BY cell_id").fetchall()
    if not grid or (plan["scope"] == "named_campuses" and not campuses):
        raise ValueError("The required study layers are empty.")
    with closing(sqlite3.connect(plan_db_path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        zones = dict(db.execute("SELECT cell_id, zone_status FROM final_grid"))
    if zones.keys() != {row[0] for row in grid}:
        raise ValueError("The planning layer and distance grid have different cell IDs.")
    final = plan["scope"] == "planning_shortlist"
    ranked = []
    if final:
        with shortlist_path.open(encoding="utf-8-sig", newline="") as handle:
            ranked = sorted(csv.DictReader(handle), key=lambda row: int(row["rank"]))
    finalists = {row["cell_id"] for row in ranked}
    samples, cells = [], []
    baseline = passing = commercial_passing = 0
    for cell_id, road, university, cafe, original_pass_count in grid:
        x, y = map(int, cell_id.split("_"))
        if plan["scope"] == "named_campuses":
            university = min(math.hypot(x + 100 - cx, y + 100 - cy) for cx, cy in campuses)
        qualifies = (cell_id in finalists if final else
                     road <= 100 and university <= 800 and cafe >= plan["cafe_spacing_m"])
        baseline += original_pass_count == 3
        passing += qualifies
        commercial_passing += qualifies and zones[cell_id] == "commercial"
        cells.append([x, y, int(qualifies)])
        if qualifies and len(samples) < 3:
            samples.append({"cell_id": cell_id, "road_m": round(road, 1),
                            "campus_m": round(university, 1), "cafe_m": round(cafe, 1)})
    if final:
        if passing != len(ranked) or any(row["cell_id"] not in {cell[0] for cell in grid if cell[4] == 3} for row in ranked):
            raise ValueError("The shortlist and baseline grid do not match.")
        samples = [{"rank": int(row["rank"]), "cell_id": row["cell_id"], "road_m": round(float(row["d_road_m"]), 1),
                    "campus_m": round(float(row["d_uni_m"]), 1), "cafe_m": round(float(row["d_cafe_m"]), 1),
                    "commercial_pct": round(100*float(row["commercial_share"]), 1)}
                   for row in ranked]
    return {"total": len(grid), "passing": passing, "baseline": baseline, "commercial_passing": commercial_passing, "samples": samples,
            "cells": cells, "cell_size_m": 200, "road_max_m": 100, "campus_max_m": 800,
            "source": "GIS/shortlist.csv, nablus.gpkg and final.gpkg · published planning shortlist" if final else
                      "GIS/nablus.gpkg (grid and universities), GIS/final.gpkg (plan categories) · EPSG:32636"}


class Handler(BaseHTTPRequestHandler):
    def send(self, status, obj):
        data = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def local_host(self):
        return self.headers.get("Host") in {f"127.0.0.1:{self.server.server_port}",
                                            f"localhost:{self.server.server_port}"}

    def do_GET(self):
        if not self.local_host():
            return self.send(403, {"error": "Open the local app address."})
        if self.path == "/":
            data = (HERE / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        elif self.path == "/api/status":
            try:
                models = model_request("/v1/models", timeout=3)["data"]
                ready = any(m["id"] == MODEL for m in models)
            except (ModelError, KeyError, TypeError):
                ready = False
            data_ready = all(p.is_file() for p in (DATABASE, PLAN_DATABASE, SHORTLIST))
            self.send(200, {"ready": ready and data_ready, "model": MODEL,
                            "database": data_ready, "model_ready": ready})
        else:
            self.send(404, {"error": "Unknown page."})

    def do_POST(self):
        if self.path != "/api/ask":
            return self.send(404, {"error": "Unknown action."})
        origin = self.headers.get("Origin")
        if not self.local_host() or (origin and origin != "http://" + self.headers.get("Host", "")):
            return self.send(403, {"error": "Open the local app address."})
        if self.headers.get_content_type() != "application/json":
            return self.send(415, {"error": "Send a JSON question."})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 1 <= length <= 8192:
                return self.send(413, {"error": "Question payload is too large or empty."})
            body = json.loads(self.rfile.read(length))
            question = check_question(body.get("question") if isinstance(body, dict) else None)
            plan, model = interpret(question)
        except (QuestionError, ModelError, ValueError) as exc:
            return self.send(503 if isinstance(exc, ModelError) else 422, {"error": str(exc)})
        try:
            evidence = measure(plan)
        except (sqlite3.Error, ValueError, OSError, IndexError, struct.error):
            return self.send(500, {"error": "The Nablus GIS layers could not be read. Keep the LLM and GIS folders together."})
        self.send(200, {"model": model, "plan": plan, "evidence": evidence})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        print(f"Nablus coffee-shop assistant: http://127.0.0.1:{args.port}/", flush=True)
        server.serve_forever()
