"""TerraWatch AI — deforestation change detection from RGB imagery."""
from __future__ import annotations

import csv
import io
import json
import math
import os
import sqlite3
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .analysis import AnalysisParams, analyze_pair, load_rgb
from .samples import REGION_BY_ID, REGIONS, YEARS, sample_patch

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"
DB_PATH = Path(os.environ.get("TERRAWATCH_DB", ROOT / "terrawatch.db"))

app = FastAPI(title="TerraWatch AI", version="1.0.0",
              description="RGB vegetation change detection: Excess Green + VARI, hotspot ranking, GeoJSON/CSV export. Synthetic samples are labelled synthetic; NDVI is not computed (needs NIR).")


def db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""CREATE TABLE IF NOT EXISTS analyses(
        id TEXT PRIMARY KEY, created_at TEXT, source TEXT, region_id TEXT,
        region_name TEXT, before_label TEXT, after_label TEXT,
        loss_ha REAL, gain_ha REAL, result_json TEXT)""")
    return conn


def store(result: dict, source: str, region: dict | None, before_label: str, after_label: str) -> str:
    aid = uuid.uuid4().hex[:12]
    result["analysis_id"] = aid
    result["source"] = source
    result["region"] = ({k: region[k] for k in ("id", "name", "country", "lat", "lon", "patch_area_ha", "forest")}
                        if region else None)
    result["before_label"], result["after_label"] = before_label, after_label
    result["created_at_utc"] = datetime.now(timezone.utc).isoformat()
    result["data_provenance"] = (
        "SYNTHETIC sample patches generated in-code (seeded, reproducible) — not real satellite imagery."
        if source == "synthetic_sample" else
        "User-uploaded image pair, analysed as supplied. TerraWatch does not verify capture date, sensor, or co-registration.")
    slim = {k: v for k, v in result.items() if k != "images"}
    with db() as conn:
        conn.execute("INSERT INTO analyses VALUES (?,?,?,?,?,?,?,?,?,?)",
                     (aid, result["created_at_utc"], source,
                      region["id"] if region else None, region["name"] if region else None,
                      before_label, after_label, result["loss_ha"], result["gain_ha"],
                      json.dumps(slim)))
    return aid


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "TerraWatch AI", "version": "1.0.0",
            "time_utc": datetime.now(timezone.utc).isoformat()}


@app.get("/api/regions")
def regions():
    return {"regions": REGIONS, "sample_years": YEARS,
            "sample_data": "synthetic", "sample_note": "Sample patches are procedurally generated and labelled synthetic. Map tiles are real Esri World Imagery."}


class SampleRequest(BaseModel):
    region_id: str = "western-ghats"
    before_year: int = Field(2018, ge=2018, le=2026)
    after_year: int = Field(2026, ge=2018, le=2026)
    sensitivity: float = Field(0.5, ge=0, le=1)


@app.post("/api/analyze/sample")
def analyze_sample(req: SampleRequest):
    region = REGION_BY_ID.get(req.region_id)
    if not region:
        raise HTTPException(404, f"Unknown region_id '{req.region_id}'")
    if req.after_year < req.before_year:
        raise HTTPException(422, "after_year must be >= before_year")
    t0 = time.perf_counter()
    before = sample_patch(req.region_id, req.before_year)
    after = sample_patch(req.region_id, req.after_year)
    result = analyze_pair(before, after, AnalysisParams(
        patch_area_ha=float(region["patch_area_ha"]), sensitivity=req.sensitivity))
    result["runtime_ms"] = round((time.perf_counter() - t0) * 1000)
    store(result, "synthetic_sample", region, str(req.before_year), str(req.after_year))
    return result


@app.post("/api/analyze/upload")
async def analyze_upload(before: UploadFile = File(...), after: UploadFile = File(...),
                         region_id: str = Form(""), patch_area_ha: float = Form(12500.0),
                         sensitivity: float = Form(0.5),
                         before_label: str = Form("Before"), after_label: str = Form("After")):
    if patch_area_ha <= 0:
        raise HTTPException(422, "patch_area_ha must be positive")
    try:
        b = load_rgb(await before.read())
        a = load_rgb(await after.read())
    except Exception as exc:
        raise HTTPException(422, f"Could not decode an uploaded image: {exc}") from exc
    region = REGION_BY_ID.get(region_id) if region_id else None
    t0 = time.perf_counter()
    result = analyze_pair(b, a, AnalysisParams(patch_area_ha=patch_area_ha,
                                               sensitivity=min(1, max(0, sensitivity))))
    result["runtime_ms"] = round((time.perf_counter() - t0) * 1000)
    store(result, "user_upload", region, before_label[:60], after_label[:60])
    return result


@app.get("/api/history")
def history(limit: int = 25):
    with db() as conn:
        rows = conn.execute(
            "SELECT id,created_at,source,region_name,before_label,after_label,loss_ha,gain_ha "
            "FROM analyses ORDER BY created_at DESC LIMIT ?", (min(limit, 100),)).fetchall()
    keys = ["analysis_id", "created_at_utc", "source", "region_name", "before_label", "after_label", "loss_ha", "gain_ha"]
    return {"analyses": [dict(zip(keys, r)) for r in rows],
            "storage_note": "SQLite on local disk — ephemeral on Render free tier, resets on redeploy/restart."}


@app.get("/api/stats")
def stats():
    with db() as conn:
        total, loss, gain = conn.execute(
            "SELECT COUNT(*), COALESCE(SUM(loss_ha),0), COALESCE(SUM(gain_ha),0) FROM analyses").fetchone()
    return {"analyses_run": total, "total_loss_ha_flagged": round(loss, 2),
            "total_gain_ha_flagged": round(gain, 2), "regions": len(REGIONS)}


def _load(aid: str) -> dict:
    with db() as conn:
        row = conn.execute("SELECT result_json FROM analyses WHERE id=?", (aid,)).fetchone()
    if not row:
        raise HTTPException(404, "Analysis not found (history is ephemeral on free hosting)")
    return json.loads(row[0])


def _geo(result: dict, x: float, y: float):
    region = result.get("region")
    if not region:
        return None
    side_km = math.sqrt(result["assumptions"]["patch_area_ha"] / 100.0)
    dlat = side_km / 111.32
    dlon = side_km / (111.32 * max(0.2, math.cos(math.radians(region["lat"]))))
    return [round(region["lon"] + (x - 0.5) * dlon, 6), round(region["lat"] + (0.5 - y) * dlat, 6)]


@app.get("/api/export/{aid}.geojson")
def export_geojson(aid: str):
    result = _load(aid)
    features = []
    for hs in result["hotspots"] + result.get("gain_hotspots", []):
        bb = hs["bbox"]
        ring = [_geo(result, bb["x_min"], bb["y_min"]), _geo(result, bb["x_max"], bb["y_min"]),
                _geo(result, bb["x_max"], bb["y_max"]), _geo(result, bb["x_min"], bb["y_max"]),
                _geo(result, bb["x_min"], bb["y_min"])]
        geometry = {"type": "Polygon", "coordinates": [ring]} if all(ring) else None
        features.append({"type": "Feature", "geometry": geometry,
                         "properties": {k: hs[k] for k in ("id", "kind", "rank", "area_ha", "severity", "severity_label", "mean_index_delta")}})
    body = {"type": "FeatureCollection", "features": features,
            "terrawatch": {"analysis_id": aid, "source": result["source"],
                           "provenance": result["data_provenance"], "assumptions": result["assumptions"],
                           "geometry_note": "Hotspot boxes are mapped around the region centre using patch area; approximate, for triage not cadastral use."}}
    return JSONResponse(body, headers={"Content-Disposition": f'attachment; filename="terrawatch-{aid}.geojson"'})


@app.get("/api/export/{aid}.csv")
def export_csv(aid: str):
    result = _load(aid)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["hotspot_id", "kind", "rank", "area_ha", "severity", "severity_label",
                "centroid_x", "centroid_y", "lon", "lat", "mean_index_delta"])
    for hs in result["hotspots"] + result.get("gain_hotspots", []):
        geo = _geo(result, hs["centroid"]["x"], hs["centroid"]["y"]) or ["", ""]
        w.writerow([hs["id"], hs["kind"], hs["rank"], hs["area_ha"], hs["severity"], hs["severity_label"],
                    hs["centroid"]["x"], hs["centroid"]["y"], geo[0], geo[1], hs["mean_index_delta"]])
    return PlainTextResponse(buf.getvalue(), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="terrawatch-{aid}.csv"'})


@app.get("/api/export/{aid}.json")
def export_json(aid: str):
    return JSONResponse(_load(aid),
                        headers={"Content-Disposition": f'attachment; filename="terrawatch-{aid}.json"'})


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")
