"""ROS-independent detector; pixel orientation is not a verified 3D rotation."""
from abc import ABC, abstractmethod
from dataclasses import dataclass
import cv2
import numpy as np


@dataclass
class Detection:
    class_name: str
    quality: float
    cx: float
    cy: float
    width: float
    height: float
    angle: float
    mask: np.ndarray


class DetectorInterface(ABC):
    @abstractmethod
    def detect(self, bgr):
        """Return detections for an uint8 BGR image; no persistent object identity."""


class OpenCVColorDetector(DetectorInterface):
    def __init__(self, colors, min_area=150.0, roi=None, kernel_size=3):
        if not colors or not np.isfinite(min_area) or min_area <= 0:
            raise ValueError('Colors and positive finite min_area are required')
        if kernel_size < 1 or kernel_size % 2 == 0:
            raise ValueError('Morphology kernel must be positive and odd')
        self.colors = colors
        self.min_area = min_area
        self.roi = roi
        self.kernel = np.ones((kernel_size, kernel_size), np.uint8)
        for color in colors:
            for lower, upper in color['ranges']:
                lo, hi = np.array(lower), np.array(upper)
                if lo.shape != (3,) or hi.shape != (3,) or np.any(lo < 0) or np.any(hi > [179, 255, 255]) or np.any(lo > hi):
                    raise ValueError('Invalid HSV range')

    def detect(self, bgr):
        if not isinstance(bgr, np.ndarray) or bgr.dtype != np.uint8 or bgr.ndim != 3 or bgr.shape[2] != 3 or bgr.size == 0:
            raise ValueError('Expected nonempty uint8 HxWx3 BGR image')
        hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
        h, w = bgr.shape[:2]
        roi_mask = np.ones((h, w), np.uint8) * 255
        if self.roi is not None:
            x, y, rw, rh = self.roi
            if not (0 <= x < w and 0 <= y < h and rw > 0 and rh > 0 and x + rw <= w and y + rh <= h):
                raise ValueError('ROI is outside image')
            roi_mask[:] = 0
            roi_mask[y:y+rh, x:x+rw] = 255
        found = []
        for color in self.colors:
            mask = np.zeros((h, w), np.uint8)
            for lower, upper in color['ranges']:
                mask |= cv2.inRange(hsv, np.array(lower, np.uint8), np.array(upper, np.uint8))
            mask &= roi_mask
            mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, self.kernel)
            contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            for contour in contours:
                area = cv2.contourArea(contour)
                if area < self.min_area:
                    continue
                moments = cv2.moments(contour)
                if moments['m00'] <= 0:
                    continue
                cx, cy = moments['m10'] / moments['m00'], moments['m01'] / moments['m00']
                _, (rw, rh), angle_deg = cv2.minAreaRect(contour)
                angle = np.deg2rad(angle_deg + (90 if rw < rh else 0))
                x, y, bw, bh = cv2.boundingRect(contour)
                object_mask = np.zeros_like(mask)
                cv2.drawContours(object_mask, [contour], -1, 255, cv2.FILLED)
                # Do not fill holes or pixels outside the color segmentation.
                object_mask &= mask
                quality = float(area / max(bw * bh, 1))
                found.append(Detection(color['name'], quality, cx, cy, float(bw), float(bh), float(angle), object_mask))
        return found


DEFAULT_COLORS = [
    {'name': 'red', 'ranges': [[[0, 100, 70], [10, 255, 255]], [[170, 100, 70], [179, 255, 255]]]},
    {'name': 'green', 'ranges': [[[35, 80, 60], [85, 255, 255]]]},
    {'name': 'blue', 'ranges': [[[95, 100, 60], [130, 255, 255]]]},
]
