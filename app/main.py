"""TerraWatch AI — deforestation change detection from RGB imagery."""
from __future__ import annotations

import csv
import io
import json
import logging
import math
import os
import re
import sqlite3
import threading
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.base import BaseHTTPMiddleware

log = logging.getLogger("terrawatch")

from .analysis import AnalysisParams, analyze_pair, load_rgb
from .samples import REGION_BY_ID, REGIONS, YEARS, sample_patch

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"
DB_PATH = Path(os.environ.get("TERRAWATCH_DB", ROOT / "terrawatch.db"))

app = FastAPI(title="TerraWatch AI", version="1.0.0",
              description="RGB vegetation change detection: Excess Green + VARI, hotspot ranking, GeoJSON/CSV export. Synthetic samples are labelled synthetic; NDVI is not computed (needs NIR).")

# --- Security posture (see SECURITY.md) -------------------------------------
# Intentionally public demo: no accounts, passwords or API keys exist, so
# there is nothing to authenticate. The expensive surface is analysis, so
# that is rate-limited per client IP and uploads are size/type/pixel capped.
MAX_UPLOAD_BYTES = 8 * 1024 * 1024          # per image
MAX_BODY_BYTES = 2 * MAX_UPLOAD_BYTES + 1024 * 1024  # whole multipart request
ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
ANALYSIS_ID_RE = re.compile(r"^[0-9a-f]{12}$")
RATE_LIMITS = {"/api/analyze/sample": (30, 60),   # 30 requests / 60 s / IP
               "/api/analyze/upload": (15, 60)}   # uploads cost more: 15/min

# CSP hosts verified against static/index.html + app.js:
#   server.arcgisonline.com Esri World Imagery tiles (only external host
#                           the app itself needs; Leaflet 1.9.4 is vendored
#                           under static/vendor/ — no CDN dependency)
#   cdn.jsdelivr.net        Swagger UI assets for the public /docs page
# script-src has NO 'unsafe-inline' (app JS is an external file). style-src
# keeps it because Leaflet positions panes/markers via inline style
# attributes; removing it breaks the map. img-src allows data: for the
# base64 before/after/overlay result images returned by the API.
CSP = ("default-src 'self'; "
       "script-src 'self' https://cdn.jsdelivr.net; "
       "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
       "img-src 'self' data: https://server.arcgisonline.com https://cdn.jsdelivr.net; "
       "connect-src 'self'; font-src 'self' data:; "
       "object-src 'none'; base-uri 'self'; form-action 'self'; "
       "frame-ancestors 'none'")


class RateLimiter:
    """In-memory sliding-window limiter. Per-instance only: correct for the
    single free-tier instance this demo runs on; a multi-instance deploy
    would need a shared store (documented in SECURITY.md)."""

    def __init__(self, limits: dict):
        self.limits = limits
        self.hits: dict = defaultdict(deque)
        self.lock = threading.Lock()

    def check(self, key: str, path: str) -> int | None:
        """Return seconds to wait if limited, else None (and record hit)."""
        limit, window = self.limits[path]
        now = time.monotonic()
        with self.lock:
            if len(self.hits) > 10_000:  # bound memory from IP churn
                self.hits = defaultdict(deque, {
                    k: v for k, v in self.hits.items() if v and now - v[-1] < window})
            q = self.hits[(key, path)]
            while q and now - q[0] >= window:
                q.popleft()
            if len(q) >= limit:
                return max(1, int(window - (now - q[0])) + 1)
            q.append(now)
            return None


limiter = RateLimiter(RATE_LIMITS)


def client_key(request: Request) -> str:
    # Behind Render's proxy every socket peer is the proxy, so the first
    # X-Forwarded-For entry is the usable client identity. It is spoofable
    # by a direct client, which only weakens rate limiting (no auth or
    # trust decision depends on it) — see SECURITY.md.
    xff = request.headers.get("x-forwarded-for", "")
    if xff:
        return xff.split(",")[0].strip()[:64] or "unknown"
    return request.client.host if request.client else "unknown"


class SecurityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.method == "POST":
            length = request.headers.get("content-length")
            if length and length.isdigit() and int(length) > MAX_BODY_BYTES:
                return JSONResponse({"detail": "Request body too large"}, status_code=413)
            if request.url.path in RATE_LIMITS:
                wait = limiter.check(client_key(request), request.url.path)
                if wait is not None:
                    return JSONResponse(
                        {"detail": "Rate limit exceeded — slow down and retry shortly."},
                        status_code=429, headers={"Retry-After": str(wait)})
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = (
            "camera=(), microphone=(), geolocation=(), payment=(), usb=()")
        # HSTS only over HTTPS (Render terminates TLS and sets the proto
        # header); sending it on local http:// would be ignored at best.
        if request.url.scheme == "https" or \
                request.headers.get("x-forwarded-proto") == "https":
            response.headers["Strict-Transport-Security"] = \
                "max-age=31536000; includeSubDomains"
        return response


app.add_middleware(SecurityMiddleware)


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    # Never leak stack traces or internals to clients; log server-side only.
    log.exception("unhandled error on %s", request.url.path)
    return JSONResponse({"detail": "Internal server error"}, status_code=500)


def db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=10)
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
        # Bound disk growth on the free tier: keep only the newest 500 rows.
        conn.execute("DELETE FROM analyses WHERE id NOT IN "
                     "(SELECT id FROM analyses ORDER BY created_at DESC LIMIT 500)")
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
    region_id: str = Field("western-ghats", max_length=64)
    before_year: int = Field(2018, ge=2018, le=2026)
    after_year: int = Field(2026, ge=2018, le=2026)
    sensitivity: float = Field(0.5, ge=0, le=1)


@app.post("/api/analyze/sample")
def analyze_sample(req: SampleRequest):
    region = REGION_BY_ID.get(req.region_id)
    if not region:
        raise HTTPException(404, "Unknown region_id")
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


async def _read_upload(upload: UploadFile, field: str) -> bytes:
    """Read an upload with a hard byte cap; never trust name or MIME type
    (the real format is sniffed from bytes in load_rgb). The filename is
    only checked for a sane extension and is never used as a path."""
    ext = Path(upload.filename or "").suffix.lower()
    if ext and ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(422, f"{field} image: only PNG, JPEG or WebP files are accepted")
    chunks, total = [], 0
    while chunk := await upload.read(1024 * 1024):
        total += len(chunk)
        if total > MAX_UPLOAD_BYTES:
            raise HTTPException(413, f"{field} image exceeds the "
                                     f"{MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit")
        chunks.append(chunk)
    if total == 0:
        raise HTTPException(422, f"{field} image is empty")
    return b"".join(chunks)


def _clean_label(label: str, fallback: str) -> str:
    # Labels are stored and shown in history; strip control characters and
    # cap length. (Frontend also HTML-escapes them — defence in depth.)
    cleaned = "".join(c for c in label if c.isprintable()).strip()[:60]
    return cleaned or fallback


@app.post("/api/analyze/upload")
async def analyze_upload(before: UploadFile = File(...), after: UploadFile = File(...),
                         region_id: str = Form("", max_length=64),
                         patch_area_ha: float = Form(12500.0),
                         sensitivity: float = Form(0.5),
                         before_label: str = Form("Before", max_length=120),
                         after_label: str = Form("After", max_length=120)):
    if not math.isfinite(patch_area_ha) or not 0 < patch_area_ha <= 10_000_000:
        raise HTTPException(422, "patch_area_ha must be between 0 and 10,000,000")
    if not math.isfinite(sensitivity):
        raise HTTPException(422, "sensitivity must be a number between 0 and 1")
    try:
        b = load_rgb(await _read_upload(before, "Before"))
        a = load_rgb(await _read_upload(after, "After"))
    except HTTPException:
        raise
    except ValueError as exc:  # messages from load_rgb are user-safe
        raise HTTPException(422, f"Could not use an uploaded image: {exc}") from None
    region = REGION_BY_ID.get(region_id) if region_id else None
    t0 = time.perf_counter()
    result = analyze_pair(b, a, AnalysisParams(patch_area_ha=patch_area_ha,
                                               sensitivity=min(1, max(0, sensitivity))))
    result["runtime_ms"] = round((time.perf_counter() - t0) * 1000)
    store(result, "user_upload", region,
          _clean_label(before_label, "Before"), _clean_label(after_label, "After"))
    return result


@app.get("/api/history")
def history(limit: int = 25):
    with db() as conn:
        rows = conn.execute(
            "SELECT id,created_at,source,region_name,before_label,after_label,loss_ha,gain_ha "
            "FROM analyses ORDER BY created_at DESC LIMIT ?",
            (max(1, min(limit, 100)),)).fetchall()  # LIMIT -1 means "all" in SQLite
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
    # IDs are server-generated 12-hex; anything else (path traversal,
    # header-injection attempts via Content-Disposition, SQL probes) is a
    # plain 404 before it reaches the DB or a filename.
    if not ANALYSIS_ID_RE.match(aid):
        raise HTTPException(404, "Analysis not found (history is ephemeral on free hosting)")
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
        contour = hs.get("contour")
        if contour:
            rings = []
            for one in contour:
                ring = [_geo(result, x, y) for x, y in one]
                if all(ring):
                    rings.append([*ring, ring[0]])
            geometry = {"type": "Polygon", "coordinates": rings} if rings else None
        else:
            # Older stored analyses have no traced contour: fall back to the bounding box.
            bb = hs["bbox"]
            ring = [_geo(result, bb["x_min"], bb["y_min"]), _geo(result, bb["x_max"], bb["y_min"]),
                    _geo(result, bb["x_max"], bb["y_max"]), _geo(result, bb["x_min"], bb["y_max"]),
                    _geo(result, bb["x_min"], bb["y_min"])]
            rings = None
            geometry = {"type": "Polygon", "coordinates": [ring]} if all(ring) else None
        features.append({"type": "Feature", "geometry": geometry,
                         "properties": {k: hs[k] for k in ("id", "kind", "rank", "area_ha", "severity", "severity_label", "mean_index_delta")}})
    body = {"type": "FeatureCollection", "features": features,
            "terrawatch": {"analysis_id": aid, "source": result["source"],
                           "provenance": result["data_provenance"], "assumptions": result["assumptions"],
                           "geometry_note": "Hotspot polygons trace the connected changed pixels and are mapped around the region centre using patch area; approximate, for triage not cadastral use."}}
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
