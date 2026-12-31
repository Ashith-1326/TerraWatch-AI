"""Security regression tests: headers, rate limiting, upload hardening,
export-id validation, input bounds. See SECURITY.md."""
import io
import os
import tempfile

import numpy as np
import pytest
from PIL import Image

os.environ.setdefault("TERRAWATCH_DB", os.path.join(tempfile.mkdtemp(), "test.db"))

from fastapi.testclient import TestClient

from app.analysis import load_rgb
from app.main import RateLimiter, _clean_label, app, limiter

client = TestClient(app)


def png_bytes(w=64, h=64, color=(35, 115, 42)):
    buf = io.BytesIO()
    Image.fromarray(np.full((h, w, 3), color, dtype=np.uint8)).save(buf, "PNG")
    return buf.getvalue()


def test_security_headers_and_csp_allows_map_hosts():
    r = client.get("/")
    assert r.status_code == 200
    csp = r.headers["content-security-policy"]
    assert "unpkg.com" not in csp                    # Leaflet vendored locally
    assert "https://server.arcgisonline.com" in csp  # Esri tiles
    script_src = csp.split("script-src")[1].split(";")[0]
    assert "unsafe-inline" not in script_src
    assert "frame-ancestors 'none'" in csp
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "referrer-policy" in r.headers
    assert "permissions-policy" in r.headers
    assert "access-control-allow-origin" not in r.headers  # no CORS wildcard


def test_rate_limiter_unit():
    rl = RateLimiter({"/x": (2, 60)})
    assert rl.check("1.2.3.4", "/x") is None
    assert rl.check("1.2.3.4", "/x") is None
    assert rl.check("1.2.3.4", "/x") is not None
    assert rl.check("5.6.7.8", "/x") is None  # per-IP


def test_rate_limit_429_with_retry_after():
    old = limiter.limits["/api/analyze/sample"]
    limiter.limits["/api/analyze/sample"] = (1, 60)
    try:
        h = {"x-forwarded-for": "203.0.113.99"}
        body = {"region_id": "western-ghats", "before_year": 2018, "after_year": 2026}
        assert client.post("/api/analyze/sample", json=body, headers=h).status_code == 200
        r = client.post("/api/analyze/sample", json=body, headers=h)
        assert r.status_code == 429 and int(r.headers["retry-after"]) >= 1
    finally:
        limiter.limits["/api/analyze/sample"] = old


def test_upload_rejects_non_image_and_wrong_extension():
    good = png_bytes()
    r = client.post("/api/analyze/upload",
                    files={"before": ("b.png", b"not an image", "image/png"),
                           "after": ("a.png", good, "image/png")})
    assert r.status_code == 422 and "Traceback" not in r.text
    r = client.post("/api/analyze/upload",
                    files={"before": ("b.gif", good, "image/gif"),
                           "after": ("a.png", good, "image/png")})
    assert r.status_code == 422


def test_upload_pixel_and_dimension_caps():
    with pytest.raises(ValueError):
        load_rgb(png_bytes(w=8193, h=16))       # side cap
    with pytest.raises(ValueError):
        load_rgb(png_bytes(w=5100, h=5000))     # 25.5 MP decompression cap
    with pytest.raises(ValueError):
        load_rgb(png_bytes(w=4, h=4))           # too small
    assert load_rgb(png_bytes()).shape == (64, 64, 3)


def test_upload_input_bounds():
    good = png_bytes()
    for area in ("inf", "nan", "-5", "1000000000000"):
        r = client.post("/api/analyze/upload",
                        files={"before": ("b.png", good, "image/png"),
                               "after": ("a.png", good, "image/png")},
                        data={"patch_area_ha": area})
        assert r.status_code == 422, area


def test_export_id_traversal_and_injection_404():
    for aid in ("..%2F..%2Fetc%2Fpasswd", "not-an-id", "zzzzzzzzzzzz",
                "%22%3Bfilename%3Devil"):
        assert client.get(f"/api/export/{aid}.csv").status_code == 404, aid
    assert client.get("/api/export/0123456789ab.csv").status_code == 404  # valid shape, absent


def test_history_limit_clamped_and_labels_cleaned():
    r = client.get("/api/history?limit=-1")  # SQLite LIMIT -1 would mean "all"
    assert r.status_code == 200 and len(r.json()["analyses"]) <= 100
    assert _clean_label("  a\x00b\x1fc  ", "Before") == "abc"
    assert _clean_label("", "Before") == "Before"
    assert len(_clean_label("x" * 200, "Before")) == 60
