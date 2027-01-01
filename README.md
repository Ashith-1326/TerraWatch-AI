# TerraWatch AI

![TerraWatch AI cover](docs/cover.svg)

[![Tests](https://github.com/Ashith-1326/TerraWatch-AI/actions/workflows/tests.yml/badge.svg)](https://github.com/Ashith-1326/TerraWatch-AI/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/python-3.12-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-0.170-009688)
![License](https://img.shields.io/badge/license-MIT-green)

![TerraWatch AI observatory — Western Ghats sample analysis](docs/screenshot.png)

**Live demo:** https://terrawatch-ai-gzrf.onrender.com (free tier — first load may take ~30s to wake)

**Two satellite patches in. Ranked forest-loss hotspots out.**

TerraWatch AI detects vegetation change between a before/after pair of RGB
images, groups the loss into severity-ranked hotspots, and exports the
evidence as GeoJSON, CSV and JSON — in a full-screen satellite observatory
featuring the **Western Ghats, Karnataka** alongside the Amazon, Congo Basin,
Borneo, Sundarbans and Gran Chaco.

> ⭐ If this helps you build a project that actually measures something,
> star the repo — and contributions are welcome (see [CONTRIBUTING](CONTRIBUTING.md)).

## The honesty contract (read this first)

Most student "deforestation detection" demos quietly fake the hard parts.
TerraWatch states its limits in the UI, the API and every export:

| Claim | Reality |
|---|---|
| Vegetation index | **Excess Green + VARI from RGB only.** NDVI is *not* computed — it needs a near-infrared band RGB images don't have. |
| Built-in samples | **Synthetic, seeded, reproducible patches**, labelled synthetic everywhere. They prove the pipeline; they are not satellite imagery. |
| Background map | Real **Esri World Imagery** tiles via Leaflet. |
| Hectares | Pixel fraction × patch area **you supply**. Wrong area ⇒ linearly wrong hectares. |
| Carbon | Loss ha × 150 tCO₂e/ha with a 90–220 sensitivity band. An estimate, never a measurement or credit. |
| Accuracy | No invented %. A known-loss synthetic test asserts detected loss within 8% of ground truth (`tests/`). Real-world accuracy depends on your imagery, season and co-registration. |

## What it does

- 🗺️ **Observatory UI** — full-screen satellite map, 6 region presets, IST clock, topographic deep-forest identity
- 🎚️ **Before/after slider** with loss (red) / gain (green) / stable-forest overlay and a scan-line analysis animation
- 🕰️ **Timeline scrubber** 2018–2026 over the synthetic samples, plus sensitivity control
- 📤 **Upload your own pair** — Sentinel-2 / Landsat RGB exports, same footprint, with your true patch area
- 🚨 **Alerts + hotspot table** — connected-component hotspots ranked by severity (log area + index-drop strength), clickable to fly the map there
- ⚠️ **Quality flags** — cloud/haze, deep-shadow, low-vegetation and size-mismatch heuristics warn instead of silently lying
- 📦 **Exports** — GeoJSON polygons, CSV hotspot list, full JSON report with assumptions and provenance
- 🧾 **History + stats** — SQLite (ephemeral on Render free tier, and it says so)

### Example run (synthetic Western Ghats sample, 2018 → 2026)

Vegetation 97.43% → 91.93% · **687.98 ha flagged loss** on a 12,500 ha patch ·
16 hotspots · carbon estimate with 90–220 tCO₂e/ha band shown in-app.
*Synthetic illustration of the pipeline — not a measurement of Kodagu.*

## How it works

![Architecture](docs/architecture.svg)

1. **Indices** — `ExG = 2G − R − B`, `VARI = (G − R)/(G + R − B)`, combined into a per-pixel vegetation score.
2. **Change mask** — loss = vegetation before ∧ not vegetation after ∧ score drop past the sensitivity threshold (gain is the mirror).
3. **Hotspots** — two-pass union-find connected-component labelling; severity blends log-area and mean index delta.
4. **Estimates** — hectares from supplied patch area; carbon from a stated factor with a sensitivity band.
5. **Exports** — hotspot boxes mapped approximately around the region centre for triage (not cadastral use).

## API

| Endpoint | Purpose |
|---|---|
| `GET /api/health` | Health check |
| `GET /api/regions` | Region presets + sample years |
| `POST /api/analyze/sample` | `{region_id, before_year, after_year, sensitivity}` |
| `POST /api/analyze/upload` | Multipart `before`, `after`, `patch_area_ha`, `region_id`, `sensitivity` |
| `GET /api/history` · `GET /api/stats` | Past analyses / totals |
| `GET /api/export/{id}.geojson` · `.csv` · `.json` | Evidence exports |

Interactive docs at `/docs` when running.

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload   # http://127.0.0.1:8000
pytest -q                       # 17 tests
```

## Deploy (Render free tier)

`render.yaml` is included: create a Blueprint from this repo, or a free Web
Service with build `pip install -r requirements.txt` and start
`uvicorn app.main:app --host 0.0.0.0 --port $PORT`, health check `/api/health`.
No secrets or API keys required. SQLite history resets on restart — by design
on free hosting, and disclosed in the API.

## Roadmap

- [ ] Optional NIR band upload → true NDVI alongside RGB indices
- [ ] Verified open-licence Sentinel-2 sample pairs with source links
- [ ] Cloud-mask model + seasonal-pair guidance
- [ ] Alert subscriptions per region (email/webhook)
- [ ] PostGIS history + multi-year trend charts

## Tech

FastAPI · NumPy · Pillow · SQLite · Leaflet + Esri World Imagery · vanilla JS
(no build step) · pytest. Light enough for free-tier hosting and typical
Indian broadband.

## License

MIT © Ashith Shetty. Map tiles © Esri and its data providers.
