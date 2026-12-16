"""Start both parts of the Nablus classroom demonstration on the local computer."""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import urlopen
import webbrowser

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app

ENGINE = Path(__file__).resolve().parents[1] / "Engine"
UI = "http://127.0.0.1:8765"

def engine_ready():
    try:
        with urlopen("http://127.0.0.1:8081/v1/models", timeout=1) as response:
            return any(model.get("id") == app.MODEL for model in json.load(response)["data"])
    except (URLError, OSError, ValueError, KeyError):
        return False

def listening(port):
    with socket.socket() as connection:
        connection.settimeout(0.4)
        return connection.connect_ex(("127.0.0.1", port)) == 0

def serve(open_browser):
    with app.ThreadingHTTPServer(("127.0.0.1", 8765), app.Handler) as server:
        engine = None
        try:
            if not engine_ready():
                if listening(8081):
                    raise RuntimeError("Port 8081 is busy. Wait for an existing model to finish loading or close the program using that port.")
                model = ENGINE / "qwen2.5-1.5b-instruct-q4_k_m.gguf"
                executable = Path(os.environ.get("NABLUS_LLAMA_SERVER", ENGINE / "llama-server.exe"))
                if not all(p.is_file() for p in (model, executable, app.DATABASE, app.PLAN_DATABASE, app.SHORTLIST)):
                    raise RuntimeError("The project files are incomplete. Extract the entire ZIP before starting the assistant.")
                print("Loading the local Qwen model. The first start can take a minute.", flush=True)
                engine = subprocess.Popen([str(executable), "-m", str(model), "--alias", app.MODEL,
                                           "--host", "127.0.0.1", "--port", "8081", "--ctx-size", "4096",
                                           "--parallel", "1", "--threads", "4", "--no-ui"],
                                          cwd=executable.parent)
                deadline = time.monotonic() + 180
                while not engine_ready():
                    if engine.poll() is not None:
                        raise RuntimeError("The model engine exited. See its message above for the cause.")
                    if time.monotonic() >= deadline:
                        raise RuntimeError("The model did not finish loading in three minutes.")
                    time.sleep(0.5)
            print("Open " + UI + " in your browser. Keep this window open. Press Ctrl+C here to stop.", flush=True)
            if open_browser:
                webbrowser.open(UI)
            server.serve_forever()
        finally:
            if engine is not None and engine.poll() is None:
                engine.terminate()
                engine.wait(timeout=15)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-browser", action="store_true")
    try:
        serve(not parser.parse_args().no_browser)
    except KeyboardInterrupt:
        print("Stopped the Nablus assistant.")
    except (RuntimeError, OSError) as exc:
        print("Could not start the assistant:", exc, file=sys.stderr)
        sys.exit(1)

