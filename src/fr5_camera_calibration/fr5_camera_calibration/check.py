"""Live check of a validated calibration against a typed TCP value: offline logic, no robot access.

Averages the camera-frame position of ChArUco corners, maps them to the robot base with the
validated transform (the same transform vision_relay uses for base_position_m) and compares
them with TCP values typed by the operator.
"""
import math

import numpy as np

from .capture import corner_map, image_to_bgr
from .charuco import detect_board
from .core import document_transform


def to_base(doc, camera_xyz_m):
    transform = document_transform(doc)
    return transform[:3, :3] @ np.asarray(camera_xyz_m, dtype=float) + transform[:3, 3]


def parse_tcp_mm(text):
    values = [float(v) for v in text.replace(',', ' ').split()]
    if len(values) != 3 or not all(math.isfinite(v) for v in values):
        raise ValueError('Expected exactly three finite numbers: x y z in millimetres')
    return values


def compare(base_m, tcp_mm):
    """Return (delta_mm as base minus TCP, 3D error in mm)."""
    delta = np.asarray(base_m, dtype=float) * 1000.0 - np.asarray(tcp_mm, dtype=float)
    return delta.tolist(), float(np.linalg.norm(delta))


class CornerAverager:
    """Collect detections until every wanted corner has `frames` accepted samples."""

    def __init__(self, board, corner_ids, frames=15, max_rms_px=1.5):
        if frames < 1 or not max_rms_px > 0 or not corner_ids or len(set(corner_ids)) != len(corner_ids):
            raise ValueError('Invalid check settings')
        detect_board(np.zeros((8, 8, 3), np.uint8), np.eye(3), np.zeros(5), **board)
        limit = (board['squares_x'] - 1) * (board['squares_y'] - 1)
        if any(not 0 <= i < limit for i in corner_ids):
            raise ValueError(f'Corner IDs must be in 0..{limit - 1}')
        self.board, self.corner_ids, self.frames, self.max_rms_px = dict(board), list(corner_ids), frames, max_rms_px
        self.camera = None
        self.samples = {i: [] for i in corner_ids}

    def set_camera_info(self, k, d, width, height):
        if self.camera is not None:
            return
        k_matrix, dist = np.asarray(k, float).reshape(3, 3), np.asarray(d, float).reshape(-1)
        if np.isfinite(k_matrix).all() and np.isfinite(dist).all() and k_matrix[0, 0] > 0 and k_matrix[1, 1] > 0:
            self.camera = (k_matrix, dist)

    @property
    def done(self):
        return all(len(v) >= self.frames for v in self.samples.values())

    def handle_image(self, data, encoding, height, width, step):
        if self.camera is None:
            return 'no_camera_info'
        try:
            bgr = image_to_bgr(data, encoding, height, width, step)
        except ValueError:
            return 'bad_image'
        found = detect_board(bgr, *self.camera, **self.board)
        if not found['valid'] or not math.isfinite(found['reprojection_rms_px']) or found['reprojection_rms_px'] > self.max_rms_px:
            return 'rejected'
        corners = corner_map(found['corner_ids'], found['camera_points_m'])
        if corners is None or any(i not in corners for i in self.corner_ids):
            return 'rejected'
        for i in self.corner_ids:
            if len(self.samples[i]) < self.frames:
                self.samples[i].append(corners[i])
        return 'accepted'

    def results(self):
        """{corner_id: {'camera_m', 'std_mm', 'frames'}} for corners with at least one sample."""
        out = {}
        for i, rows in self.samples.items():
            if rows:
                array = np.array(rows)
                std = array.std(axis=0, ddof=1 if len(array) > 1 else 0) * 1000.0
                out[i] = {'camera_m': array.mean(axis=0).tolist(), 'std_mm': std.tolist(), 'frames': len(array)}
        return out
