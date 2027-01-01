import io
import os
import tempfile

import numpy as np
import pytest
from PIL import Image

os.environ.setdefault("TERRAWATCH_DB", os.path.join(tempfile.mkdtemp(), "test.db"))

from app.analysis import AnalysisParams, analyze_pair, vegetation_indices, vegetation_mask
from app.samples import REGIONS, sample_patch


def forest(size=200):
    img = np.zeros((size, size, 3), dtype=np.float32)
    img[:] = (35, 115, 42)
    return img


def test_known_loss_detected_within_tolerance():
    before = forest()
    after = forest()
    after[50:110, 60:140] = (175, 132, 84)  # bare earth: 60x80 = 4800 of 40000 px = 12%
    res = analyze_pair(before, after, AnalysisParams(patch_area_ha=1000))
    assert res["loss_ha"] == pytest.approx(120, rel=0.08)
    assert res["gain_ha"] == pytest.approx(0, abs=1)
    assert res["hotspots"] and res["hotspots"][0]["area_ha"] == pytest.approx(120, rel=0.08)


def test_identical_images_zero_change_and_flagged():
    img = forest()
    res = analyze_pair(img, img.copy())
    assert res["loss_ha"] == 0 and res["gain_ha"] == 0
    assert any(f["code"] == "identical_images" for f in res["quality_flags"])


def test_gain_detected():
    before = forest(); before[20:80, 20:80] = (175, 132, 84)
    res = analyze_pair(before, forest(), AnalysisParams(patch_area_ha=1000))
    assert res["gain_ha"] > 50 and res["loss_ha"] == pytest.approx(0, abs=1)


def test_indices_separate_forest_from_bare_earth():
    f, b = forest(50), np.full((50, 50, 3), (175, 132, 84), dtype=np.float32)
    assert vegetation_mask(f, vegetation_indices(f)).mean() > 0.95
    assert vegetation_mask(b, vegetation_indices(b)).mean() < 0.05


def test_cloud_flag():
    before = forest(); after = forest(); after[:80, :] = (240, 242, 245)
    res = analyze_pair(before, after)
    assert any(f["code"] == "cloud_or_haze" for f in res["quality_flags"])


def test_carbon_range_brackets_estimate():
    before, after = forest(), forest(); after[0:100, 0:100] = (175, 132, 84)
    res = analyze_pair(before, after, AnalysisParams(patch_area_ha=1000))
    lo, hi = res["carbon_range_tco2e"]
    assert lo < res["carbon_estimate_tco2e"] < hi


def test_sample_is_deterministic_and_loses_forest_over_time():
    a1, a2 = sample_patch("western-ghats", 2018), sample_patch("western-ghats", 2018)
    assert np.array_equal(a1, a2)
    res = analyze_pair(sample_patch("amazon-rondonia", 2018),
                       sample_patch("amazon-rondonia", 2026),
                       AnalysisParams(patch_area_ha=25000))
    assert res["loss_ha"] > 0 and res["vegetation_after_pct"] < res["vegetation_before_pct"]


def test_all_regions_generate():
    for r in REGIONS:
        assert sample_patch(r["id"], 2024).shape == (512, 512, 3)


def test_api_end_to_end():
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    assert c.get("/api/health").json()["status"] == "ok"
    assert len(c.get("/api/regions").json()["regions"]) == 6
    r = c.post("/api/analyze/sample", json={"region_id": "western-ghats",
                                            "before_year": 2018, "after_year": 2026})
    assert r.status_code == 200
    body = r.json()
    assert body["source"] == "synthetic_sample" and "SYNTHETIC" in body["data_provenance"]
    aid = body["analysis_id"]
    geo = c.get(f"/api/export/{aid}.geojson"); assert geo.status_code == 200
    fc = geo.json()
    assert fc["type"] == "FeatureCollection"
    traced = [f for f in fc["features"] if f["geometry"]]
    assert traced and any(len(f["geometry"]["coordinates"][0]) > 5 for f in traced)
    ring0 = traced[0]["geometry"]["coordinates"][0]
    assert ring0[0] == ring0[-1]  # GeoJSON linear rings are closed
    assert "trace the connected changed pixels" in fc["terrawatch"]["geometry_note"]
    assert "hotspot_id" in c.get(f"/api/export/{aid}.csv").text
    assert c.get(f"/api/export/{aid}.json").json()["analysis_id"] == aid
    assert c.get("/api/history").json()["analyses"]
    assert c.get("/api/stats").json()["analyses_run"] >= 1
    # upload path
    def png(arr):
        buf = io.BytesIO(); Image.fromarray(arr.astype(np.uint8)).save(buf, "PNG"); return buf.getvalue()
    after = forest(); after[10:90, 10:90] = (175, 132, 84)
    up = c.post("/api/analyze/upload",
                files={"before": ("b.png", png(forest()), "image/png"),
                       "after": ("a.png", png(after), "image/png")},
                data={"patch_area_ha": "1000", "region_id": "western-ghats"})
    assert up.status_code == 200 and up.json()["loss_ha"] > 0
    assert c.post("/api/analyze/sample", json={"region_id": "nope"}).status_code == 404


def _ring_area(ring):
    return 0.5 * sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]))


def test_hotspot_contour_traces_the_changed_pixels():
    before, after = forest(), forest()
    after[100:160, 120:180] = (175, 132, 84)  # an L-shaped loss area: block plus arm
    after[160:190, 120:150] = (175, 132, 84)
    res = analyze_pair(before, after, AnalysisParams(patch_area_ha=1000))
    hs = res["hotspots"][0]
    assert hs["pixels"] >= 24
    rings = hs["contour"]
    assert len(rings) == 1
    assert len(rings[0]) >= 6, rings[0]  # the outline has the L corner, it is not a box
    net = sum(_ring_area(r) for r in rings)
    expected = hs["pixels"] / (before.shape[0] * before.shape[1])
    assert abs(net - expected) < 0.001, (net, expected)
    for ring in rings:
        assert all(0.0 <= x <= 1.0 and 0.0 <= y <= 1.0 for x, y in ring)
