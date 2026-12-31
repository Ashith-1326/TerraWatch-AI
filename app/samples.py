"""Seeded SYNTHETIC satellite-like sample patches.

These are procedurally generated illustrations, NOT real satellite imagery.
They exist so anyone can run the full pipeline with zero uploads and get a
reproducible result. The UI and README label them synthetic everywhere.
Real analysis happens when a user uploads their own before/after pair
(e.g. Sentinel-2 / Landsat exports they obtained themselves).
"""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

SIZE = 512

REGIONS = [
    {"id": "western-ghats", "name": "Western Ghats — Kodagu, Karnataka", "country": "India",
     "lat": 12.4244, "lon": 75.7382, "zoom": 11, "patch_area_ha": 12500,
     "forest": "Evergreen shola / coffee-estate mosaic", "seed": 101, "loss_rate": 0.16,
     "note": "UNESCO World Heritage biodiversity hotspot; featured home region."},
    {"id": "sundarbans", "name": "Sundarbans Mangrove Delta", "country": "India / Bangladesh",
     "lat": 21.9497, "lon": 89.1833, "zoom": 11, "patch_area_ha": 18000,
     "forest": "Mangrove", "seed": 202, "loss_rate": 0.10,
     "note": "Largest mangrove forest on Earth; cyclone and salinity pressure."},
    {"id": "amazon-rondonia", "name": "Amazon — Rondônia", "country": "Brazil",
     "lat": -9.0, "lon": -62.8, "zoom": 11, "patch_area_ha": 25000,
     "forest": "Tropical rainforest", "seed": 303, "loss_rate": 0.34,
     "note": "Classic fishbone clearing pattern along roads."},
    {"id": "congo-basin", "name": "Congo Basin — Mai-Ndombe", "country": "DR Congo",
     "lat": -2.0, "lon": 18.5, "zoom": 11, "patch_area_ha": 30000,
     "forest": "Congo rainforest", "seed": 404, "loss_rate": 0.14,
     "note": "Second-largest rainforest; smallholder mosaic clearing."},
    {"id": "borneo", "name": "Borneo — Central Kalimantan", "country": "Indonesia",
     "lat": -1.5, "lon": 113.5, "zoom": 11, "patch_area_ha": 20000,
     "forest": "Peat swamp forest", "seed": 505, "loss_rate": 0.28,
     "note": "Peat forest conversion; very high carbon per hectare."},
    {"id": "gran-chaco", "name": "Gran Chaco", "country": "Paraguay",
     "lat": -22.5, "lon": -60.5, "zoom": 11, "patch_area_ha": 22000,
     "forest": "Dry forest", "seed": 606, "loss_rate": 0.30,
     "note": "Rapid cattle-ranch clearing in rectangular blocks."},
]
REGION_BY_ID = {r["id"]: r for r in REGIONS}
YEARS = list(range(2018, 2027))


def _noise(rng: np.random.Generator, cells: int, lo: float, hi: float) -> np.ndarray:
    small = rng.uniform(lo, hi, (cells, cells)).astype(np.float32)
    img = Image.fromarray(((small - lo) / (hi - lo) * 255).astype(np.uint8)).resize((SIZE, SIZE), Image.BICUBIC)
    return lo + np.asarray(img).astype(np.float32) / 255.0 * (hi - lo)


def _base_forest(region: dict) -> np.ndarray:
    rng = np.random.default_rng(region["seed"])
    canopy = _noise(rng, 48, 0, 1) * 0.6 + _noise(rng, 160, 0, 1) * 0.4
    grain = rng.normal(0, 7, (SIZE, SIZE))
    r = 26 + canopy * 34 + grain
    g = 78 + canopy * 72 + grain
    b = 30 + canopy * 30 + grain * 0.6
    img = np.stack([r, g, b], axis=2)
    # river meander
    pil = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(pil)
    pts, x = [], SIZE * (0.2 + 0.1 * rng.random())
    for y in range(0, SIZE + 32, 32):
        x += rng.normal(0, 26)
        pts.append((float(np.clip(x, 20, SIZE - 20)), y))
    d.line(pts, fill=(52, 96, 110), width=13)
    d.line(pts, fill=(74, 128, 140), width=6)
    return np.asarray(pil.filter(ImageFilter.GaussianBlur(0.6))).astype(np.float32)


def _clearings(region: dict, year: int) -> list[tuple[float, float, float, float]]:
    """Deterministic clearing ellipses; each appears in a start year and grows."""
    rng = np.random.default_rng(region["seed"] + 7)
    n = 18
    out = []
    for _ in range(n):
        cx, cy = rng.uniform(40, SIZE - 40, 2)
        start = int(rng.integers(2019, 2027))
        max_r = float(rng.uniform(14, 46)) * (0.45 + region["loss_rate"])
        aspect = float(rng.uniform(0.45, 1.0))
        if year >= start:
            growth = min(1.0, 0.35 + 0.22 * (year - start))
            out.append((float(cx), float(cy), max_r * growth, max_r * growth * aspect))
    return out


def sample_patch(region_id: str, year: int) -> np.ndarray:
    region = REGION_BY_ID[region_id]
    year = int(np.clip(year, YEARS[0], YEARS[-1]))
    img = _base_forest(region)
    pil = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(pil)
    rng = np.random.default_rng(region["seed"] + year)
    for cx, cy, rx, ry in _clearings(region, year):
        # scorched edge, bare-earth core, pale regrowth speckle ring
        d.ellipse([cx - rx * 1.12, cy - ry * 1.12, cx + rx * 1.12, cy + ry * 1.12], fill=(96, 74, 44))
        d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=(168, 128, 82))
        d.ellipse([cx - rx * 0.62, cy - ry * 0.62, cx + rx * 0.62, cy + ry * 0.62], fill=(190, 152, 102))
        for _ in range(int(rx)):
            px, py = cx + rng.normal(0, rx * 0.7), cy + rng.normal(0, ry * 0.7)
            d.ellipse([px - 2, py - 2, px + 2, py + 2], fill=(140, 108, 66))
    arr = np.asarray(pil.filter(ImageFilter.GaussianBlur(0.8))).astype(np.float32)
    arr += rng.normal(0, 4, arr.shape)
    return np.clip(arr, 0, 255)
