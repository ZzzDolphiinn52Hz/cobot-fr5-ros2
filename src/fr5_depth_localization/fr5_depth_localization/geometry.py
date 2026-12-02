"""Robust surface localization in the RGB optical frame (SI units)."""
from dataclasses import dataclass
import cv2
import numpy as np


@dataclass
class Localization:
    position: list | None
    valid: bool
    samples: int
    quality: float
    reason: str


def timestamps_valid(stamps, now, slop=0.04, max_age=0.5):
    stamps = np.asarray(stamps, dtype=float)
    return bool(stamps.size and np.all(np.isfinite(stamps)) and np.all(stamps > 0)
                and np.isfinite(now) and slop >= 0 and max_age > 0
                and np.ptp(stamps) <= slop and stamps.max() <= now and now - stamps.min() <= max_age)


def depth_meters(depth, encoding):
    if encoding == '16UC1' and depth.dtype == np.uint16:
        return depth.astype(np.float32) * 0.001
    if encoding == '32FC1' and depth.dtype == np.float32:
        return depth.copy()
    raise ValueError('Depth must be 16UC1 millimeters or 32FC1 meters')


def deproject(u, v, z, k, distortion_model='plumb_bob', distortion=()):
    k = np.asarray(k, dtype=float).reshape(3, 3)
    d = np.asarray(distortion, dtype=float)
    if not np.isfinite(k).all() or not np.isfinite(d).all() or k[0, 0] <= 0 or k[1, 1] <= 0 or not np.isfinite([u, v, z]).all() or z <= 0:
        raise ValueError('Invalid camera intrinsics or position')
    point = np.array([[[u, v]]], dtype=np.float64)
    if d.size == 0 or not np.any(d):
        xy = [(u-k[0, 2])/k[0, 0], (v-k[1, 2])/k[1, 1]]
    elif distortion_model in ('plumb_bob', 'rational_polynomial'):
        xy = cv2.undistortPoints(point, k, d).reshape(2)
    elif distortion_model == 'equidistant' and len(d) == 4:
        xy = cv2.fisheye.undistortPoints(point, k, d).reshape(2)
    else:
        raise ValueError('Unsupported distortion model')
    return [float(xy[0]*z), float(xy[1]*z), float(z)]


def localize(depth, encoding, mask, camera_k, distortion_model='plumb_bob', distortion=(), min_samples=20, min_depth=0.1, max_depth=3.0, min_fraction=0.35, max_spread=0.05):
    if depth.ndim != 2 or mask.shape != depth.shape or mask.dtype != np.bool_:
        raise ValueError('Depth and boolean segmentation mask dimensions must match')
    if not (min_samples > 0 and 0 < min_depth < max_depth and 0 < min_fraction <= 1 and max_spread > 0):
        raise ValueError('Invalid localization thresholds')
    meters = depth_meters(depth, encoding)
    # Erode the actual object mask to exclude mixed object/background edges.
    interior = cv2.erode(mask.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
    ys, xs = np.where(interior)
    total = len(xs)
    if total < min_samples:
        return Localization(None, False, 0, 0.0, 'insufficient_mask_area')
    z = meters[ys, xs]
    keep = np.isfinite(z) & (z >= min_depth) & (z <= max_depth)
    ys, xs, z = ys[keep], xs[keep], z[keep]
    if z.size < min_samples or z.size / total < min_fraction:
        return Localization(None, False, int(z.size), 0.0, 'invalid_depth')
    median = float(np.median(z))
    mad = float(np.median(np.abs(z - median)))
    # Median assumes >50% of segmented samples lie on the object surface.
    keep = np.abs(z - median) <= min(max_spread, max(3 * 1.4826 * mad, 0.005))
    z, ys, xs = z[keep], ys[keep], xs[keep]
    fraction = z.size / total
    if z.size < min_samples or fraction < min_fraction:
        return Localization(None, False, int(z.size), 0.0, 'depth_outliers')
    spread = float(np.percentile(z, 90) - np.percentile(z, 10))
    if spread > max_spread:
        return Localization(None, False, int(z.size), 0.0, 'ambiguous_surface')
    point = deproject(float(np.median(xs)), float(np.median(ys)), float(np.median(z)), camera_k, distortion_model, distortion)
    quality = float(fraction * max(0.0, 1.0 - spread / max_spread))
    return Localization(point, True, int(z.size), quality, 'surface_sample_only')
