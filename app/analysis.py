"""TerraWatch AI analysis engine.

Honest scope: this engine works on ordinary RGB imagery. It computes RGB
vegetation indices (Excess Green and VARI) — it does NOT compute NDVI,
which requires a near-infrared band that RGB photos/screenshots do not have.
Loss/gain is a thresholded change in those indices between two co-registered
patches of the same place. Area and carbon figures are estimates derived
from user-supplied patch area and a stated carbon factor, never measurements.
"""
from __future__ import annotations

import base64
import io
import math
from dataclasses import dataclass

import numpy as np
from PIL import Image

MAX_SIDE = 512
# Upload hardening: reject decompression bombs before decoding pixels.
# 25 MP / 8192 px per side is far above a satellite patch export, far below
# a crafted PNG that expands to gigabytes of RAM.
MAX_IMAGE_PIXELS = 25_000_000
MAX_IMAGE_SIDE = 8192
MIN_IMAGE_SIDE = 8
ALLOWED_IMAGE_FORMATS = {"PNG", "JPEG", "WEBP"}
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
DEFAULT_CARBON_TCO2E_PER_HA = 150.0  # illustrative mid-range tropical forest factor, configurable
CARBON_RANGE = (90.0, 220.0)  # low/high sensitivity band shown alongside every estimate


@dataclass
class AnalysisParams:
    patch_area_ha: float = 12_500.0
    sensitivity: float = 0.5  # 0..1, higher = smaller index drop counts as loss
    carbon_tco2e_per_ha: float = DEFAULT_CARBON_TCO2E_PER_HA
    min_hotspot_px: int = 24


def load_rgb(data: bytes) -> np.ndarray:
    """Decode an uploaded image defensively.

    Format is sniffed from the bytes (never trusted from the filename or
    Content-Type), dimensions are checked from the header before any pixel
    decoding, and only PNG/JPEG/WebP are accepted. Raises ValueError with a
    user-safe message on any problem.
    """
    try:
        probe = Image.open(io.BytesIO(data))
        fmt, (w, h) = probe.format, probe.size
        probe.verify()  # structural check; leaves probe unusable, reopen below
    except Exception:
        raise ValueError("not a readable image file") from None
    if fmt not in ALLOWED_IMAGE_FORMATS:
        raise ValueError("only PNG, JPEG or WebP images are accepted")
    if w < MIN_IMAGE_SIDE or h < MIN_IMAGE_SIDE:
        raise ValueError(f"image is too small (minimum {MIN_IMAGE_SIDE}x{MIN_IMAGE_SIDE} px)")
    if w > MAX_IMAGE_SIDE or h > MAX_IMAGE_SIDE or w * h > MAX_IMAGE_PIXELS:
        raise ValueError(
            f"image is too large (max {MAX_IMAGE_SIDE} px per side, "
            f"{MAX_IMAGE_PIXELS // 1_000_000} megapixels)")
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
        img = img.convert("RGB")
    except Exception:
        raise ValueError("image could not be decoded") from None
    if max(img.size) > MAX_SIDE:
        img.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
    return np.asarray(img).astype(np.float32)


def to_png_data_url(arr: np.ndarray) -> str:
    buf = io.BytesIO()
    Image.fromarray(arr.astype(np.uint8)).save(buf, format="PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def vegetation_indices(rgb: np.ndarray) -> dict[str, np.ndarray]:
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    exg = (2.0 * g - r - b) / 255.0  # Excess Green, roughly [-2, 2]
    denom = g + r - b
    vari = np.where(np.abs(denom) < 1e-6, 0.0, (g - r) / np.maximum(denom, 1e-6))
    vari = np.clip(vari, -1.0, 1.0)
    score = 0.65 * np.clip(exg / 0.45, -1, 1) + 0.35 * vari  # combined, [-1, 1]
    return {"exg": exg, "vari": vari, "score": score}


def vegetation_mask(rgb: np.ndarray, idx: dict[str, np.ndarray]) -> np.ndarray:
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    return (idx["exg"] > 0.07) & (g > r) & (g >= b) & (idx["score"] > 0.12)


def quality_flags(rgb: np.ndarray, veg_frac: float, label: str) -> list[dict]:
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    mx, mn = rgb.max(axis=2), rgb.min(axis=2)
    saturation = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1), 0)
    cloud_frac = float(((mx > 215) & (saturation < 0.12)).mean())
    shadow_frac = float((mx < 45).mean())
    flags = []
    if cloud_frac > 0.08:
        flags.append({"code": "cloud_or_haze", "image": label, "fraction": round(cloud_frac, 4),
                      "message": f"{label} image: {cloud_frac:.0%} bright low-saturation pixels — possible cloud/haze, change detection there is unreliable."})
    if shadow_frac > 0.15:
        flags.append({"code": "deep_shadow", "image": label, "fraction": round(shadow_frac, 4),
                      "message": f"{label} image: {shadow_frac:.0%} very dark pixels — deep shadow can hide vegetation loss."})
    if veg_frac < 0.05:
        flags.append({"code": "low_vegetation", "image": label, "fraction": round(veg_frac, 4),
                      "message": f"{label} image: under 5% vegetation detected — check this is a forest patch and images are co-registered."})
    return flags


def connected_components(mask: np.ndarray) -> list[np.ndarray]:
    """Two-pass union-find labelling. Returns list of (N,2) y,x arrays."""
    h, w = mask.shape
    labels = np.zeros((h, w), dtype=np.int32)
    parent: list[int] = [0]

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    nxt = 1
    ys, xs = np.nonzero(mask)
    pts = set(zip(ys.tolist(), xs.tolist()))
    for y, x in zip(ys.tolist(), xs.tolist()):
        neigh = []
        if (y - 1, x) in pts and labels[y - 1, x]:
            neigh.append(int(labels[y - 1, x]))
        if (y, x - 1) in pts and labels[y, x - 1]:
            neigh.append(int(labels[y, x - 1]))
        if not neigh:
            labels[y, x] = nxt
            parent.append(nxt)
            nxt += 1
        else:
            m = min(neigh)
            labels[y, x] = m
            for n in neigh:
                union(m, n)
    groups: dict[int, list[tuple[int, int]]] = {}
    for y, x in zip(ys.tolist(), xs.tolist()):
        groups.setdefault(find(int(labels[y, x])), []).append((y, x))
    return [np.array(v) for v in groups.values()]



def _ring_area(ring: list[tuple[float, float]]) -> float:
    return 0.5 * sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]))


def _simplify_ring(ring: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Drop points that lie on a straight line between their neighbours."""
    out: list[tuple[int, int]] = []
    n = len(ring)
    for i, p in enumerate(ring):
        a, b = ring[i - 1], ring[(i + 1) % n]
        cross = (p[0] - a[0]) * (b[1] - p[1]) - (p[1] - a[1]) * (b[0] - p[0])
        same_dir = (p[0] - a[0]) * (b[0] - p[0]) + (p[1] - a[1]) * (b[1] - p[1]) >= 0
        if cross == 0 and same_dir:
            continue
        out.append(p)
    return out


def trace_contour(comp: np.ndarray) -> list[list[tuple[int, int]]]:
    """Trace the pixel-edge outline of one connected component.

    Returns closed rings in pixel-corner coordinates (x, y), with the outer
    boundary first (clockwise on screen) and any holes after it. The pixels
    between the edges are exactly the component, so the ring area equals the
    component pixel count.
    """
    pts = {(int(y), int(x)) for y, x in comp}
    edges: dict[tuple[int, int], list[tuple[int, int]]] = {}

    def add(a: tuple[int, int], b: tuple[int, int]) -> None:
        edges.setdefault(a, []).append(b)

    for y, x in pts:
        if (y - 1, x) not in pts:
            add((x, y), (x + 1, y))
        if (y, x + 1) not in pts:
            add((x + 1, y), (x + 1, y + 1))
        if (y + 1, x) not in pts:
            add((x + 1, y + 1), (x, y + 1))
        if (y, x - 1) not in pts:
            add((x, y + 1), (x, y))
    rings: list[list[tuple[int, int]]] = []
    while edges:
        start = next(iter(edges))
        ring = [start]
        cur = start
        while True:
            outs = edges.get(cur)
            if not outs:
                break
            nxt = outs.pop()
            if not outs:
                del edges[cur]
            if nxt == start:
                break
            ring.append(nxt)
            cur = nxt
        ring = _simplify_ring(ring)
        if len(ring) >= 3:
            rings.append(ring)
    rings.sort(key=lambda r: -_ring_area(r))
    return rings


def _hotspots(mask: np.ndarray, delta: np.ndarray, params: AnalysisParams,
              total_px: int, kind: str) -> list[dict]:
    ha_per_px = params.patch_area_ha / total_px
    out = []
    for comp in connected_components(mask):
        if len(comp) < params.min_hotspot_px:
            continue
        ys, xs = comp[:, 0], comp[:, 1]
        h, w = mask.shape
        area_ha = len(comp) * ha_per_px
        mean_delta = float(delta[ys, xs].mean())
        # severity: area share (log-scaled) + strength of index change
        area_term = min(1.0, math.log10(1 + area_ha) / 3.0)
        delta_term = min(1.0, abs(mean_delta) / 0.8)
        severity = round(100 * (0.6 * area_term + 0.4 * delta_term), 1)
        contour = [[[round(x / w, 4), round(y / h, 4)] for x, y in ring] for ring in trace_contour(comp)]
        out.append({
            "kind": kind,
            "pixels": int(len(comp)),
            "contour": contour,
            "area_ha": round(area_ha, 2),
            "centroid": {"x": round(float(xs.mean() / w), 4), "y": round(float(ys.mean() / h), 4)},
            "bbox": {"x_min": round(float(xs.min() / w), 4), "y_min": round(float(ys.min() / h), 4),
                     "x_max": round(float(xs.max() / w), 4), "y_max": round(float(ys.max() / h), 4)},
            "mean_index_delta": round(mean_delta, 4),
            "severity": severity,
            "severity_label": "critical" if severity >= 70 else "high" if severity >= 50 else "moderate" if severity >= 30 else "low",
        })
    out.sort(key=lambda d: d["severity"], reverse=True)
    for i, hs in enumerate(out, 1):
        hs["rank"] = i
        hs["id"] = f"{kind}-{i}"
    return out


def analyze_pair(before: np.ndarray, after: np.ndarray,
                 params: AnalysisParams | None = None) -> dict:
    params = params or AnalysisParams()
    flags: list[dict] = []
    if before.shape != after.shape:
        h = min(before.shape[0], after.shape[0]); w = min(before.shape[1], after.shape[1])
        flags.append({"code": "size_mismatch", "message":
                      f"Image sizes differed ({before.shape[1]}x{before.shape[0]} vs {after.shape[1]}x{after.shape[0]}); both centre-cropped to {w}x{h}. Co-registration is assumed, not verified."})
        def crop(a):
            y0 = (a.shape[0] - h) // 2; x0 = (a.shape[1] - w) // 2
            return a[y0:y0 + h, x0:x0 + w]
        before, after = crop(before), crop(after)
    if np.array_equal(before, after):
        flags.append({"code": "identical_images", "message": "Before and after images are pixel-identical — zero change is expected."})

    bi, ai = vegetation_indices(before), vegetation_indices(after)
    bveg, aveg = vegetation_mask(before, bi), vegetation_mask(after, ai)
    delta = ai["score"] - bi["score"]
    drop_threshold = 0.55 - 0.4 * float(np.clip(params.sensitivity, 0, 1))  # 0.55 .. 0.15
    loss = bveg & ~aveg & (delta < -drop_threshold)
    gain = ~bveg & aveg & (delta > drop_threshold)
    stable_veg = bveg & aveg

    total = before.shape[0] * before.shape[1]
    ha_per_px = params.patch_area_ha / total
    loss_ha = float(loss.sum()) * ha_per_px
    gain_ha = float(gain.sum()) * ha_per_px
    bveg_ha = float(bveg.sum()) * ha_per_px

    flags += quality_flags(before, float(bveg.mean()), "Before")
    flags += quality_flags(after, float(aveg.mean()), "After")

    hotspots = _hotspots(loss, delta, params, total, "loss")
    gain_spots = _hotspots(gain, delta, params, total, "gain")

    # Overlay: loss = red, gain = green, stable vegetation = soft green wash
    overlay = np.zeros((*before.shape[:2], 4), dtype=np.uint8)
    overlay[stable_veg] = (46, 160, 90, 70)
    overlay[gain] = (64, 220, 120, 235)
    overlay[loss] = (235, 55, 40, 245)

    carbon = loss_ha * params.carbon_tco2e_per_ha
    result = {
        "image_size": {"width": int(before.shape[1]), "height": int(before.shape[0])},
        "vegetation_before_pct": round(100 * float(bveg.mean()), 2),
        "vegetation_after_pct": round(100 * float(aveg.mean()), 2),
        "vegetation_before_ha": round(bveg_ha, 2),
        "loss_ha": round(loss_ha, 2),
        "gain_ha": round(gain_ha, 2),
        "net_change_ha": round(gain_ha - loss_ha, 2),
        "loss_pct_of_original_forest": round(100 * loss_ha / bveg_ha, 2) if bveg_ha else 0.0,
        "carbon_estimate_tco2e": round(carbon, 1),
        "carbon_range_tco2e": [round(loss_ha * CARBON_RANGE[0], 1), round(loss_ha * CARBON_RANGE[1], 1)],
        "mean_exg_before": round(float(bi["exg"].mean()), 4),
        "mean_exg_after": round(float(ai["exg"].mean()), 4),
        "mean_vari_before": round(float(bi["vari"].mean()), 4),
        "mean_vari_after": round(float(ai["vari"].mean()), 4),
        "hotspots": hotspots,
        "gain_hotspots": gain_spots[:10],
        "quality_flags": flags,
        "assumptions": {
            "patch_area_ha": params.patch_area_ha,
            "area_basis": "Hectares = pixel fraction x supplied patch area. Wrong patch area scales every hectare figure linearly.",
            "carbon_factor_tco2e_per_ha": params.carbon_tco2e_per_ha,
            "carbon_basis": "Illustrative factor x loss hectares, with a 90-220 tCO2e/ha sensitivity band. Not a carbon measurement or credit calculation.",
            "indices": "Excess Green (2G-R-B) and VARI ((G-R)/(G+R-B)) from RGB only. NDVI is not computed — it needs near-infrared.",
            "drop_threshold": round(drop_threshold, 3),
            "sensitivity": params.sensitivity,
        },
        "images": {
            "before": to_png_data_url(before),
            "after": to_png_data_url(after),
            "overlay": to_png_data_url(overlay),
        },
    }
    return result
