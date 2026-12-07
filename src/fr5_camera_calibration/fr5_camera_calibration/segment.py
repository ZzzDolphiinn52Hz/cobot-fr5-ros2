"""Offline segmentation of a capture JSONL file into stable board placements.

Camera-frame statistics only; this is not robot calibration.
"""
import json
import math
from pathlib import Path

import cv2
import numpy as np

from .capture import SCHEMA, corner_map, max_corner_distance


def load_capture(path):
    """Return (header, frames sorted by time). Raises ValueError on malformed input."""
    header, frames = None, []
    with open(path, encoding='utf-8') as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as error:
                if number > 1 and stream.readline() == '':
                    break  # tolerate one truncated last line after SIGINT or power loss
                raise ValueError(f'Line {number} is not valid JSON: {error}') from error
            if item.get('type') == 'header':
                if item.get('schema') != SCHEMA or header is not None:
                    raise ValueError('Unsupported or duplicate capture header')
                header = item
            elif item.get('type') == 'frame':
                corners = corner_map(item.get('corner_ids', []), item.get('camera_points_m', []))
                stamp, rms = item.get('timestamp'), item.get('reprojection_rms_px')
                if corners is None or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in (stamp, rms)):
                    raise ValueError(f'Line {number} has an invalid frame')
                frames.append({'timestamp': float(stamp), 'corners': corners, 'rms': float(rms),
                               'image': item.get('image')})
    if header is None:
        raise ValueError('Capture file has no header')
    frames.sort(key=lambda f: f['timestamp'])
    return header, frames


class _Run:
    def __init__(self, frame):
        self.frames = [frame]
        self.sums = {i: p.copy() for i, p in frame['corners'].items()}
        self.counts = {i: 1 for i in frame['corners']}
        self.gap_s = 0.0

    def mean(self):
        return {i: self.sums[i] / self.counts[i] for i in self.sums}

    def add(self, frame):
        self.frames.append(frame)
        for i, p in frame['corners'].items():
            self.sums[i] = self.sums.get(i, 0.0) + p
            self.counts[i] = self.counts.get(i, 0) + 1

    def merge(self, other):
        """Append a later run of the same pose; the occluded gap does not count as observed time."""
        self.gap_s += other.start - self.end + other.gap_s
        self.frames.extend(other.frames)
        for i, p in other.sums.items():
            self.sums[i] = self.sums.get(i, 0.0) + p
            self.counts[i] = self.counts.get(i, 0) + other.counts[i]

    @property
    def observed_s(self):
        return self.end - self.start - self.gap_s

    @property
    def start(self):
        return self.frames[0]['timestamp']

    @property
    def end(self):
        return self.frames[-1]['timestamp']


def segment(frames, tolerance_m=0.003, min_duration_s=3.0, min_corners=8, max_rms_px=1.5, max_gap_s=1.0):
    """Group frames into stable placements ordered by time; returns a list of dicts."""
    if not tolerance_m > 0 or min_duration_s < 0 or min_corners < 4 or not max_rms_px > 0 or not max_gap_s > 0:
        raise ValueError('Invalid segmentation settings')
    ordered = sorted(frames, key=lambda f: f['timestamp'])
    origin = ordered[0]['timestamp'] if ordered else 0.0
    runs, current = [], None
    for frame in ordered:
        if len(frame['corners']) < min_corners or frame['rms'] > max_rms_px:
            continue
        distance = None
        if current is not None and frame['timestamp'] - current.frames[-1]['timestamp'] <= max_gap_s:
            distance = max_corner_distance(current.mean(), frame['corners'])
        if distance is not None and distance <= tolerance_m:
            current.add(frame)
        else:
            current = _Run(frame)
            runs.append(current)
    # Occlusion longer than max_gap_s splits a run; rejoin neighbours that show the same pose.
    # Only consecutive runs merge, so a different pose in between keeps A, B, A as three placements.
    merged = []
    for run in runs:
        distance = None if not merged else max_corner_distance(merged[-1].mean(), run.mean())
        if distance is not None and distance <= tolerance_m:
            merged[-1].merge(run)
        else:
            merged.append(run)
    placements = []
    for run in merged:
        if run.observed_s < min_duration_s or len(run.frames) < 2:
            continue
        corners = []
        for i in sorted(run.sums):
            samples = np.array([f['corners'][i] for f in run.frames if i in f['corners']])
            std = samples.std(axis=0, ddof=1 if len(samples) > 1 else 0) * 1000.0
            corners.append({'id': int(i), 'mean_m': samples.mean(axis=0).tolist(),
                            'std_mm': std.tolist(), 'frames': int(len(samples))})
        placements.append({'index': len(placements) + 1, 'start_timestamp': run.start,
                           'start_offset_s': run.start - origin,
                           'end_timestamp': run.end, 'duration_s': run.observed_s,
                           'frame_count': len(run.frames), 'corner_count': len(corners),
                           'corners': corners, 'run': run})
    return placements


def annotate(image, camera_matrix, distortion, placement):
    """Draw projected mean corner positions with their IDs on a BGR image copy."""
    out = image.copy()
    ids = [c['id'] for c in placement['corners']]
    points = np.array([c['mean_m'] for c in placement['corners']], dtype=np.float64)
    pixels, _ = cv2.projectPoints(points, np.zeros(3), np.zeros(3), np.asarray(camera_matrix, float),
                                  np.asarray(distortion, float))
    for corner_id, (u, v) in zip(ids, pixels.reshape(-1, 2)):
        if not (math.isfinite(u) and math.isfinite(v)):
            continue
        centre = (int(round(u)), int(round(v)))
        cv2.circle(out, centre, 4, (0, 255, 0), -1, cv2.LINE_AA)
        cv2.putText(out, str(corner_id), (centre[0] + 5, centre[1] - 5), cv2.FONT_HERSHEY_SIMPLEX,
                    0.45, (0, 0, 255), 1, cv2.LINE_AA)
    label = f"placement {placement['index']}: {placement['frame_count']} frames, {placement['duration_s']:.1f} s"
    cv2.putText(out, label, (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 200, 255), 2, cv2.LINE_AA)
    return out


def write_annotated(placements, header, base_dir, out_dir, jpeg_quality=90):
    """Save one annotated JPEG per placement; the directory must not already exist."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=False, exist_ok=False)
    for placement in placements:
        placement['annotated_image'] = None
        for frame in placement['run'].frames:
            if not frame['image']:
                continue
            image = cv2.imread(str(Path(base_dir) / frame['image']))
            if image is None:
                continue
            name = f"placement_{placement['index']:02d}.jpg"
            picture = annotate(image, header['camera_matrix'], header['distortion'], placement)
            if cv2.imwrite(str(out_dir / name), picture, [cv2.IMWRITE_JPEG_QUALITY, int(jpeg_quality)]):
                placement['annotated_image'] = f'{out_dir.name}/{name}'
            break


def to_document(header, placements, settings, source):
    """YAML-safe summary; drops the in-memory run objects."""
    clean = [{k: v for k, v in p.items() if k != 'run'} for p in placements]
    return {'schema': 'fr5_calibration_placements/1', 'source': str(source), 'frame_id': header.get('frame_id', ''),
            'board': header['board'], 'settings': settings, 'placement_count': len(clean),
            'robot_calibration_valid': False, 'placements': clean}
