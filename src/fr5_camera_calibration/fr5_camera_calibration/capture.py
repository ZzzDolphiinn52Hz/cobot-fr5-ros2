"""Unattended ChArUco capture: pure logic, no ROS and no robot access.

Records board corner positions in the camera optical frame to a JSON Lines file.
Camera-frame target poses are not robot calibration; robot-base references still
have to be measured independently.
"""
import json
import math
import os
import time
from pathlib import Path

import cv2
import numpy as np

from .charuco import detect_board

SCHEMA = 'fr5_calibration_capture/1'
MIN_COMMON_CORNERS = 4
ENCODINGS = {'bgr8': 3, 'rgb8': 3, 'mono8': 1}


def image_to_bgr(data, encoding, height, width, step):
    """Convert a sensor_msgs/Image payload to uint8 BGR without cv_bridge."""
    channels = ENCODINGS.get(encoding)
    if channels is None:
        raise ValueError(f'Unsupported image encoding: {encoding}')
    if height <= 0 or width <= 0 or step < width * channels or len(data) < step * height:
        raise ValueError('Inconsistent image dimensions')
    rows = np.frombuffer(data, np.uint8, count=step * height).reshape(height, step)
    image = rows[:, :width * channels].reshape(height, width, channels).copy()
    if encoding == 'rgb8':
        return cv2.cvtColor(image, cv2.COLOR_RGB2BGR)
    if encoding == 'mono8':
        return cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    return image


def corner_map(ids, points):
    """Map corner ID to XYZ; None when the corner data is inconsistent."""
    pts = np.asarray(points, dtype=float)
    if pts.ndim != 2 or pts.shape[1:] != (3,) or len(ids) != len(pts) or not np.isfinite(pts).all():
        return None
    if len(set(ids)) != len(ids):
        return None
    return {int(i): p for i, p in zip(ids, pts)}


def max_corner_distance(a, b):
    """Largest distance in metres between shared corners; None below the common minimum."""
    common = a.keys() & b.keys()
    if len(common) < MIN_COMMON_CORNERS:
        return None
    return max(float(np.linalg.norm(a[i] - b[i])) for i in common)


def validate_board(squares_x, squares_y, square_m, marker_m, dictionary_name):
    """Fail early with the same checks the detector applies."""
    detect_board(np.zeros((8, 8, 3), np.uint8), np.eye(3), np.zeros(5),
                 squares_x, squares_y, square_m, marker_m, dictionary_name)


class StablePoseGate:
    """True once per new stable pose: stable_frames agreeing frames not matching the last saved pose."""

    def __init__(self, tolerance_m, stable_frames, max_gap_s):
        if not tolerance_m > 0 or stable_frames < 1 or not max_gap_s > 0:
            raise ValueError('Invalid stable pose gate settings')
        self.tolerance_m, self.stable_frames, self.max_gap_s = tolerance_m, stable_frames, max_gap_s
        self._anchor = self._saved = self._last_t = None
        self._streak = 0

    def update(self, timestamp, corners):
        if self._last_t is not None and timestamp - self._last_t > self.max_gap_s:
            self._anchor = self._saved = None
        self._last_t = timestamp
        distance = None if self._anchor is None else max_corner_distance(self._anchor, corners)
        if distance is None or distance > self.tolerance_m:
            self._anchor, self._streak = corners, 1
        else:
            self._streak += 1
        if self._streak != self.stable_frames:
            return False
        saved = None if self._saved is None else max_corner_distance(self._saved, corners)
        if saved is not None and saved <= self.tolerance_m:
            return False
        self._saved = corners
        return True


class CaptureSession:
    """Detect the board per frame and append one JSON line per frame that contains it."""

    def __init__(self, output, image_dir, board, rate_hz=5.0, tolerance_m=0.003, stable_frames=3,
                 max_gap_s=1.0, jpeg_quality=90, clock=time.monotonic):
        if not math.isfinite(rate_hz) or rate_hz <= 0 or not 1 <= jpeg_quality <= 100:
            raise ValueError('Invalid rate or JPEG quality')
        validate_board(**board)
        self.board = dict(board)
        self.min_interval = 1.0 / rate_hz
        self.jpeg_quality, self.clock = int(jpeg_quality), clock
        self.gate = StablePoseGate(tolerance_m, stable_frames, max_gap_s)
        self.output, self.image_dir = Path(output), Path(image_dir)
        self.camera = None
        self.header_written = False
        self.last_processed = None
        self.last_fsync = clock()
        self.counts = {'recorded': 0, 'no_board': 0, 'rate_limited': 0, 'no_camera_info': 0,
                       'bad_image': 0, 'images_saved': 0}
        # Exclusive creation: never overwrite earlier measurements.
        self.image_dir.mkdir(parents=False, exist_ok=False)
        try:
            self.stream = open(self.output, 'x', encoding='utf-8')
        except OSError:
            self.image_dir.rmdir()
            raise

    def set_camera_info(self, k, d, width, height):
        """Freeze intrinsics from the first valid CameraInfo so every line uses the same model."""
        if self.camera is not None:
            return
        k_matrix = np.asarray(k, dtype=float).reshape(3, 3)
        dist = np.asarray(d, dtype=float).reshape(-1)
        if (not np.isfinite(k_matrix).all() or not np.isfinite(dist).all() or k_matrix[0, 0] <= 0
                or k_matrix[1, 1] <= 0 or width <= 0 or height <= 0):
            return
        self.camera = {'camera_matrix': k_matrix.tolist(), 'distortion': dist.tolist(),
                       'width': int(width), 'height': int(height)}

    def _write(self, document):
        self.stream.write(json.dumps(document, separators=(',', ':'), allow_nan=False) + '\n')
        self.stream.flush()
        now = self.clock()
        if now - self.last_fsync >= 1.0:
            os.fsync(self.stream.fileno())
            self.last_fsync = now

    def handle_image(self, data, encoding, height, width, step, stamp_s, frame_id=''):
        """Process one image; returns a status string and never raises for bad camera data."""
        if self.camera is None:
            self.counts['no_camera_info'] += 1
            return 'no_camera_info'
        now = self.clock()
        if self.last_processed is not None and now - self.last_processed < self.min_interval * 0.98:
            self.counts['rate_limited'] += 1
            return 'rate_limited'
        self.last_processed = now
        try:
            bgr = image_to_bgr(data, encoding, height, width, step)
        except ValueError:
            self.counts['bad_image'] += 1
            return 'bad_image'
        if not self.header_written:
            self._write({'type': 'header', 'schema': SCHEMA, 'frame_id': frame_id, 'board': self.board,
                         **self.camera, 'robot_calibration_valid': False})
            self.header_written = True
        found = detect_board(bgr, self.camera['camera_matrix'], self.camera['distortion'], **self.board)
        if not found['valid']:
            self.counts['no_board'] += 1
            return 'no_board'
        corners = corner_map(found['corner_ids'], found['camera_points_m'])
        if corners is None or not math.isfinite(found['reprojection_rms_px']):
            self.counts['no_board'] += 1
            return 'no_board'
        seq = self.counts['recorded']
        line = {'type': 'frame', 'seq': seq, 'timestamp': float(stamp_s),
                'corner_ids': [int(i) for i in found['corner_ids']],
                'camera_points_m': found['camera_points_m'],
                'reprojection_rms_px': found['reprojection_rms_px']}
        if self.gate.update(float(stamp_s), corners):
            name = f'frame_{seq:06d}.jpg'
            if cv2.imwrite(str(self.image_dir / name), bgr, [cv2.IMWRITE_JPEG_QUALITY, self.jpeg_quality]):
                line['image'] = f'{self.image_dir.name}/{name}'
                self.counts['images_saved'] += 1
        self._write(line)
        self.counts['recorded'] += 1
        return 'recorded'

    def close(self):
        if not self.stream.closed:
            self.stream.flush()
            os.fsync(self.stream.fileno())
            self.stream.close()
