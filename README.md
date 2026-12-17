# Nablus Coffee-Shop Site Selection

## Report and presentation

- [Café site-selection report (PDF)](report/nablus-coffee-shop-report.pdf)
- [Project presentation (PowerPoint)](Nablus%20final%20presentation.pptx)

## Arabic school-planning pilot

Follow the one-time source setup in **DEMO.md**, then open **Start Planning.cmd** to run the Nablus school-planning pilot. See **DEMO.md** for setup, the Arabic 500 m and 800 m prompts, sources, methods, and limitations. The coffee-shop materials below describe the original study.

Spatial analysis for a student-oriented coffee shop in Nablus, Palestine. At the 250 m café separation threshold, 65 cells passed the distance rules and one also passed the commercial master-plan check. The candidate requires a parcel-level review and a site visit.

## Open the QGIS project

Open **GIS/Nablus final site selection.qgz** in QGIS. Keep both GeoPackages beside the project. The shortlist table, maps, and reproducibility files are included.

## Run the optional LLM assistant

The assistant requires Python 3.10 or newer and a local llama.cpp server. Download the [Qwen2.5-1.5B-Instruct Q4_K_M GGUF](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF) and [llama.cpp](https://github.com/ggml-org/llama.cpp/releases). In separate terminals, run the following from the repository root, substituting the actual executable and model paths.

```text
llama-server -m PATH_TO_MODEL.gguf --alias nablus-qwen --host 127.0.0.1 --port 8081 -c 4096
python Assistant/app.py
```

On macOS, use python3 if needed. Open http://127.0.0.1:8765 and ask “Show the final planning shortlist.”

See **Final report.md** for source credits and limitations. OpenStreetMap-derived data are attributed to OpenStreetMap contributors under ODbL. The supplied master-plan source is credited to GeoMOLG.
