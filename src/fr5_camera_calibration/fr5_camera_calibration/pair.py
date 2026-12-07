"""Pair segmented camera placements with independently measured TCP points (offline, no robot access)."""
import math

import numpy as np

# Expected distances between ChArUco inner corners, as multiples of the square side.
def board_distance_m(id_a, id_b, squares_x, square_m):
    per_row = squares_x - 1
    ax, ay, bx, by = id_a % per_row, id_a // per_row, id_b % per_row, id_b // per_row
    return square_m * math.hypot(ax - bx, ay - by)


def pair(placements_doc, tcp_doc, max_geometry_error_m=0.005):
    """Return {'camera_points_m', 'robot_points_m', 'pairs'}; tcp_doc keys are 'placement_N' with corner_ids and tcp_xyz_mm."""
    board = placements_doc['board']
    by_index = {p['index']: {c['id']: c['mean_m'] for c in p['corners']} for p in placements_doc['placements']}
    camera, robot, pairs = [], [], []
    for key, entry in tcp_doc.items():
        if not (isinstance(key, str) and key.startswith('placement_') and key[10:].isdigit()):
            raise ValueError(f'Unexpected TCP key: {key!r}')
        index = int(key[10:])
        if index not in by_index:
            raise ValueError(f'{key}: no such placement')
        ids, tcp = entry['corner_ids'], np.asarray(entry['tcp_xyz_mm'], dtype=float)
        if tcp.ndim != 2 or tcp.shape != (len(ids), 3) or not np.isfinite(tcp).all() or len(set(ids)) != len(ids) or len(ids) < 3:
            raise ValueError(f'{key}: need 3 or more distinct corners, each with finite x y z in mm')
        missing = [i for i in ids if i not in by_index[index]]
        if missing:
            raise ValueError(f'{key}: corner IDs not seen by the camera: {missing}')
        tcp_m = tcp / 1000.0
        for a in range(len(ids)):
            for b in range(a + 1, len(ids)):
                expected = board_distance_m(ids[a], ids[b], board['squares_x'], board['square_m'])
                if abs(np.linalg.norm(tcp_m[a] - tcp_m[b]) - expected) > max_geometry_error_m:
                    raise ValueError(f'{key}: TCP distance {ids[a]}-{ids[b]} differs from the board by more than '
                                     f'{max_geometry_error_m * 1000:.1f} mm (wrong corner order or units?)')
        for i, point in zip(ids, tcp_m):
            camera.append([float(v) for v in by_index[index][i]])
            robot.append([float(v) for v in point])
            pairs.append({'placement': index, 'corner_id': int(i)})
    if not camera:
        raise ValueError('No TCP entries')
    return {'camera_points_m': camera, 'robot_points_m': robot, 'pairs': pairs}
