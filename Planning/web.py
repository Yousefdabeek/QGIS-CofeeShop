"""Local Arabic interface that calls the read-only MCP tools through stdio."""
import argparse
import asyncio
import json
import os
import re
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

HERE = Path(__file__).resolve().parent
ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def interpret(question, previous):
    """Route supported Arabic and English requests to explicit tool inputs."""
    query = question.translate(ARABIC_DIGITS).casefold()
    schools = any(word in query for word in ("مدرس", "مدارس", "school"))
    metres = re.search(r"(?<![\d+-])([+-]?\d+)\s*(?:متر|م\b|meters?\b|metres?\b|m\b)", query)
    years = [int(year) for year in re.findall(r"\b20\d\d\b", query)]
    if any(word in query for word in ("مشي", "مشياً", "دقيقة", "walking", "walk", "عياد", "clinic",
                                      "قطعة", "parcel", "طريق مخطط", "green space", "مساحة خضراء")):
        raise ValueError("هذا التحليل غير متاح في النسخة التجريبية. تتوفر المسافة المباشرة إلى المدارس.")
    if any(word in query for word in ("الطبقات", "المصادر", "catalog", "layers")):
        return "layers", {}
    if any(word in query for word in ("أحكام", "احكام", "وثيقة", "اشتراط", "provision", "regulation")) and not metres:
        scope = "nablus_plan" if any(word in query for word in ("مخطط نابلس", "nablus plan")) else "general"
        return "documents", {"query": query, "scope": scope}
    if any(word in query for word in ("استعمال", "تصنيف", "land use", "zoning")) and not metres:
        if any(word in query for word in ("نقطة", "هنا", "point", "here")):
            return "point", {}
        return "areas", {}
    if any(word in query for word in ("نمو", "رتب", "رتّب", "ترتيب", "rank", "growth")) and not metres:
        return "growth", {"start": years[0] if len(years) == 2 else 2020,
                          "end": years[1] if len(years) == 2 else 2026,
                          "order": "percent" if "نسبة" in query or "percent" in query else "absolute"}
    if any(word in query for word in ("سكان", "population")) and not metres:
        if not any(word in query for word in ("نابلس", "nablus")):
            raise ValueError("اذكر تجمع نابلس لعرض إسقاطه السكاني.")
        return "population", {"year": years[0] if years else 2026}
    if schools and any(word in query for word in ("أقرب", "القريبة", "بالقرب", "ضمن", "nearby", "within")):
        return "nearby", {"distance_m": int(metres[1]) if metres else 500}
    if schools and any(
            word in query for word in ("أبعد", "ابعد", "تبعد", "خارج", "فجوة", "جديدة", "beyond", "far", "siting", "outside")):
        return "gap", {"distance_m": int(metres[1]) if metres else 500}
    if metres and previous == "gap" and any(word in query for word in ("غي", "عدل", "مسافة", "change", "set")):
        return "gap", {"distance_m": int(metres[1])}
    if any(word in query for word in ("كب", "zoom", "المضلعات")) and previous == "gap":
        return "gap", {}
    raise ValueError("جرّب: أين تقع المناطق السكنية الأبعد من ٥٠٠ متر عن المدارس؟")


def generate_grounded_summary(question, passages):
    """Optionally use the original project's local Qwen server for cited synthesis."""
    if not passages:
        return None
    evidence = "\n".join(f"[{index}] {item['title']}، {item['reference']}: {item['summary']}"
                         for index, item in enumerate(passages, 1))
    system = ("اكتب خلاصة عربية قصيرة استناداً إلى المراجع المرفقة فقط. أرفق رقم المرجع بصيغة [1]"
              " بكل جملة. هذه مراجع عامة؛ لا تنسبها إلى مخطط نابلس ولا تؤكد صلاحية أي موقع للترخيص.")
    payload = {"model": "nablus-qwen", "temperature": 0, "max_tokens": 200,
               "messages": [{"role": "system", "content": system},
                            {"role": "user", "content": f"السؤال: {question}\nالمراجع:\n{evidence}"}]}
    request = Request("http://127.0.0.1:8081/v1/chat/completions",
                      json.dumps(payload).encode(), {"Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=15) as response:
            text = json.load(response)["choices"][0]["message"]["content"].strip()
    except (URLError, TimeoutError, ValueError, KeyError, IndexError, AttributeError):
        return None
    references = {int(item) for item in re.findall(r"\[(\d+)\]", text)}
    if references and references <= set(range(1, len(passages) + 1)):
        return text
    return None


async def answer(body):
    question = body.get("question")
    if not isinstance(question, str) or not 1 <= len(question.strip()) <= 600:
        raise ValueError("اكتب سؤالاً من حرف واحد إلى ٦٠٠ حرف.")
    intent, args = interpret(question, body.get("previous"))
    bbox = body.get("bbox")
    selection = body.get("point")
    if intent in {"point", "nearby"}:
        if not isinstance(selection, list) or len(selection) != 2:
            raise ValueError("حدد نقطة بالنقر على الخريطة أولاً.")
        args.update(lon=selection[0], lat=selection[1])
    if intent in {"gap", "areas"} and bbox is not None:
        args["bbox"] = bbox
    if intent == "gap":
        args.setdefault("distance_m", body.get("distance", 500))
    tool = {
        "gap": "find_residential_school_gaps", "areas": "summarize_land_use", "nearby": "find_nearby_schools",
        "point": "lookup_land_use", "growth": "rank_projected_growth", "population": "get_population_projection",
        "documents": "search_planning_documents", "layers": "list_layers",
    }[intent]
    # Explicit environment propagation also supports the portable demo launcher.
    parameters = StdioServerParameters(command=sys.executable, args=["-B", str(HERE / "mcp_server.py")],
                                       env={key: os.environ[key] for key in ("PYTHONPATH", "SystemRoot", "PATH")
                                            if key in os.environ})
    calls = [tool]
    async with stdio_client(parameters) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            async def call(name, arguments):
                response = await session.call_tool(name, arguments)
                if response.isError:
                    raise ValueError(response.content[0].text.split(": ", 1)[-1])
                if response.structuredContent is not None:
                    return response.structuredContent
                return json.loads(response.content[0].text)

            try:
                result = await call(tool, args)
                packet = {"intent": intent, "result": result, "tools": calls}
                if intent == "gap":
                    for name, key, arguments in [
                        ("rank_projected_growth", "growth", {"order": "percent" if "نسبة" in question else "absolute"}),
                        ("search_planning_documents", "documents",
                         {"query": "المدارس مدرسة تخطيط مباني عامة موافقة", "scope": "general"}),
                    ]:
                        packet[key] = await call(name, arguments)
                        calls.append(name)
                if os.environ.get("NABLUS_USE_LOCAL_MODEL") == "1" and intent in {"gap", "documents"}:
                    documents = packet["documents"] if intent == "gap" else result
                    documents["generated_summary"] = await asyncio.to_thread(
                        generate_grounded_summary, question, documents["passages"])
                return packet
            except ValueError as error:
                return {"error": str(error)}


class Handler(BaseHTTPRequestHandler):
    def reply(self, value, status=200):
        data = json.dumps(value, ensure_ascii=False, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def local(self):
        host = self.headers.get("Host")
        port = self.server.server_port
        return host in {f"127.0.0.1:{port}", f"localhost:{port}"}

    def do_GET(self):
        if not self.local():
            return self.reply({"error": "Local requests only."}, 403)
        if self.path == "/api/boundary":
            import analysis
            return self.reply(analysis.feature(analysis.boundary(), layer="boundary"))
        pages = {"/": ("index.html", "text/html"), "/map.js": ("map.js", "text/javascript")}
        if self.path not in pages:
            return self.reply({"error": "Page not found."}, 404)
        filename, content_type = pages[self.path]
        data = (HERE / filename).read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        if not self.local() or self.headers.get("Origin") not in (None, "http://" + self.headers["Host"]):
            return self.reply({"error": "Local requests only."}, 403)
        if self.path != "/api/ask":
            return self.reply({"error": "Page not found."}, 404)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 1 <= size <= 8000:
                raise ValueError("حجم الطلب غير صالح.")
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise ValueError("صيغة الطلب غير صالحة.")
            response = asyncio.run(asyncio.wait_for(answer(body), 30))
        except (TypeError, ValueError) as error:
            return self.reply({"error": str(error)}, 422)
        except (ExceptionGroup, TimeoutError) as error:
            self.log_error("%s", error)
            return self.reply({"error": "تعذر الاتصال بخادم أدوات التخطيط المحلي."}, 503)
        return self.reply(response, 422 if "error" in response else 200)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8770)
    parser.add_argument("--open", action="store_true", help="Open the browser after starting the local server.")
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"Nablus planning pilot: {url}", flush=True)
        if args.open:
            webbrowser.open(url)
        server.serve_forever()
