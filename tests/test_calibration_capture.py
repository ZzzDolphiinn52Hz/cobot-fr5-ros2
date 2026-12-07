"""Synthetic ChArUco tests for record/segment. They prove the logic, not physical accuracy."""
import json
import sys

import cv2
import numpy as np
import pytest
import yaml

from fr5_camera_calibration import cli
from fr5_camera_calibration.capture import CaptureSession, StablePoseGate, corner_map, image_to_bgr
from fr5_camera_calibration.segment import load_capture, segment

SQUARES_X, SQUARES_Y, SQUARE_M, MARKER_M = 7, 5, 0.035, 0.026
BOARD = {'squares_x': SQUARES_X, 'squares_y': SQUARES_Y, 'square_m': SQUARE_M, 'marker_m': MARKER_M,
         'dictionary_name': 'DICT_4X4_50'}
W, H = 1280, 720
K = np.array([[900., 0, 640.], [0, 900., 360.], [0, 0, 1.]])
D = np.zeros(5)
SQ_PX, MARGIN_PX = 60, 30
RATE = 5.0


def make_board():
    aruco = cv2.aruco
    dictionary = aruco.getPredefinedDictionary(aruco.DICT_4X4_50)
    if hasattr(aruco, 'CharucoBoard_create'):
        board = aruco.CharucoBoard_create(SQUARES_X, SQUARES_Y, SQUARE_M, MARKER_M, dictionary)
        flat = board.draw((SQUARES_X * SQ_PX + 2 * MARGIN_PX, SQUARES_Y * SQ_PX + 2 * MARGIN_PX), marginSize=MARGIN_PX)
        corners = board.chessboardCorners
    else:
        board = aruco.CharucoBoard((SQUARES_X, SQUARES_Y), SQUARE_M, MARKER_M, dictionary)
        flat = board.generateImage((SQUARES_X * SQ_PX + 2 * MARGIN_PX, SQUARES_Y * SQ_PX + 2 * MARGIN_PX), marginSize=MARGIN_PX)
        corners = board.getChessboardCorners()
    return flat, np.asarray(corners, dtype=np.float64)


FLAT, BOARD_CORNERS = make_board()


def pose(tx=-0.12, ty=-0.08, tz=0.55, tilt_deg=15.0):
    rvec = np.array([np.deg2rad(tilt_deg), np.deg2rad(-10.0), 0.0])
    rotation, _ = cv2.Rodrigues(rvec)
    return rotation, np.array([tx, ty, tz])


def render(rotation, t, noise=0.0, seed=0):
    """Warp the flat board through K[R|t]; white background gives the quiet zone."""
    pixel_to_metre = np.array([[SQUARE_M / SQ_PX, 0, -MARGIN_PX * SQUARE_M / SQ_PX],
                               [0, SQUARE_M / SQ_PX, -MARGIN_PX * SQUARE_M / SQ_PX], [0, 0, 1.]])
    homography = K @ np.column_stack([rotation[:, 0], rotation[:, 1], t]) @ pixel_to_metre
    gray = cv2.warpPerspective(FLAT, homography, (W, H), flags=cv2.INTER_LINEAR, borderValue=255)
    if noise:
        gray = np.clip(gray + np.random.default_rng(seed).normal(0, noise, gray.shape), 0, 255).astype(np.uint8)
    return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)


def truth(rotation, t, ids):
    return BOARD_CORNERS[ids] @ rotation.T + t


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def new_session(tmp_path, clock=None, name='run', **kwargs):
    session = CaptureSession(tmp_path / f'{name}.jsonl', tmp_path / f'{name}_images', BOARD, rate_hz=RATE,
                             clock=clock or FakeClock(), **kwargs)
    session.set_camera_info(K.reshape(-1).tolist(), D.tolist(), W, H)
    return session


def feed(session, clock, image, stamp):
    clock.now += 1.0 / RATE
    h, w = image.shape[:2]
    return session.handle_image(image.tobytes(), 'bgr8', h, w, w * 3, stamp, 'camera_color_optical_frame')


def read_lines(path):
    return [json.loads(line) for line in open(path, encoding='utf-8') if line.strip()]


def test_recovered_xyz_matches_known_pose(tmp_path):
    clock, (rotation, t) = FakeClock(), pose()
    session = new_session(tmp_path, clock)
    assert feed(session, clock, render(rotation, t), 10.0) == 'recorded'
    session.close()
    header, frame = read_lines(session.output)
    assert header['type'] == 'header' and header['board']['square_m'] == SQUARE_M and header['robot_calibration_valid'] is False
    ids = np.array(frame['corner_ids'])
    assert len(ids) >= 20 and frame['reprojection_rms_px'] < 0.5
    error = np.linalg.norm(np.array(frame['camera_points_m']) - truth(rotation, t, ids), axis=1)
    assert error.max() < 0.003


def test_frames_without_board_are_dropped(tmp_path):
    clock = FakeClock()
    session = new_session(tmp_path, clock)
    blank = np.full((H, W, 3), 200, np.uint8)
    assert feed(session, clock, blank, 1.0) == 'no_board'
    assert feed(session, clock, np.random.default_rng(1).integers(0, 255, (H, W, 3), dtype=np.uint8), 1.2) == 'no_board'
    session.close()
    assert [line['type'] for line in read_lines(session.output)] == ['header']
    assert session.counts['recorded'] == 0 and session.counts['no_board'] == 2


def test_rate_limit_and_missing_camera_info(tmp_path):
    clock, (rotation, t) = FakeClock(), pose()
    image = render(rotation, t)
    session = CaptureSession(tmp_path / 'r.jsonl', tmp_path / 'r_images', BOARD, rate_hz=RATE, clock=clock)
    assert feed(session, clock, image, 0.0) == 'no_camera_info'
    session.set_camera_info(K.reshape(-1).tolist(), D.tolist(), W, H)
    statuses = []
    for i in range(20):  # 20 frames at 20 Hz = 1 s of camera data
        clock.now += 0.05
        statuses.append(session.handle_image(image.tobytes(), 'bgr8', H, W, W * 3, i * 0.05))
    session.close()
    assert 4 <= statuses.count('recorded') <= 6 and statuses.count('rate_limited') >= 14


def test_output_is_exclusive_and_failure_leaves_no_directory(tmp_path):
    first = new_session(tmp_path)
    first.close()
    with pytest.raises(FileExistsError):
        CaptureSession(tmp_path / 'run.jsonl', tmp_path / 'run_images', BOARD)
    (tmp_path / 'taken.jsonl').write_text('keep')
    with pytest.raises(FileExistsError):
        CaptureSession(tmp_path / 'taken.jsonl', tmp_path / 'taken_images', BOARD)
    assert not (tmp_path / 'taken_images').exists() and (tmp_path / 'taken.jsonl').read_text() == 'keep'


def test_invalid_settings_and_bad_data_rejected(tmp_path):
    with pytest.raises(ValueError):
        CaptureSession(tmp_path / 'a.jsonl', tmp_path / 'a_images', {**BOARD, 'marker_m': 0.05})
    with pytest.raises(ValueError):
        CaptureSession(tmp_path / 'b.jsonl', tmp_path / 'b_images', BOARD, rate_hz=0)
    with pytest.raises(ValueError):
        image_to_bgr(b'\x00' * 10, 'bgr8', 4, 4, 12)
    with pytest.raises(ValueError):
        image_to_bgr(b'\x00' * 100, '16UC1', 4, 4, 8)
    assert corner_map([1, 1], [[0, 0, 1], [0, 0, 1]]) is None
    assert corner_map([1], [[0, 0, float('nan')]]) is None


def test_stable_pose_gate_saves_once_per_pose():
    gate = StablePoseGate(0.003, 3, 1.0)
    ids = list(range(8))

    def corners(shift):
        return {i: np.array([0.01 * i + shift, 0.0, 0.5]) for i in ids}
    hits = [gate.update(0.2 * n, corners(0.0)) for n in range(10)]
    assert hits.count(True) == 1 and hits[2]
    hits = [gate.update(2.0 + 0.2 * n, corners(0.05)) for n in range(6)]  # board moved 50 mm
    assert hits.count(True) == 1


def record_sequence(tmp_path, placements, seconds=4.0, gap_s=1.4):
    """Record rendered placements at 5 Hz with a no-board gap between them."""
    clock = FakeClock()
    session = new_session(tmp_path, clock, stable_frames=3)
    stamp, truths = 100.0, []
    for number, (rotation, t) in enumerate(placements):
        for n in range(int(seconds * RATE) + 1):
            feed(session, clock, render(rotation, t, noise=2.0, seed=n), stamp)
            stamp += 1.0 / RATE
        truths.append((rotation, t))
        if number < len(placements) - 1:
            for _ in range(int(gap_s * RATE)):
                feed(session, clock, np.full((H, W, 3), 128, np.uint8), stamp)
                stamp += 1.0 / RATE
    session.close()
    return session


def test_moved_board_splits_into_two_ordered_placements(tmp_path):
    first, second = pose(), pose(tx=-0.05)  # 70 mm sideways
    session = record_sequence(tmp_path, [first, second])
    assert session.counts['images_saved'] == 2
    header, frames = load_capture(session.output)
    placements = segment(frames, tolerance_m=0.003, min_duration_s=3.0, min_corners=8)
    assert [p['index'] for p in placements] == [1, 2]
    assert placements[0]['end_timestamp'] < placements[1]['start_timestamp']
    for placement, (rotation, t) in zip(placements, [first, second]):
        assert placement['frame_count'] >= 18 and placement['duration_s'] >= 3.0
        ids = np.array([c['id'] for c in placement['corners']])
        mean = np.array([c['mean_m'] for c in placement['corners']])
        assert np.linalg.norm(mean - truth(rotation, t, ids), axis=1).max() < 0.003
        assert max(max(c['std_mm']) for c in placement['corners']) < 1.5
        assert all(c['frames'] <= placement['frame_count'] for c in placement['corners'])


def test_cli_segment_writes_summary_and_annotated_images(tmp_path, monkeypatch):
    session = record_sequence(tmp_path, [pose(), pose(tx=-0.05)])
    out = tmp_path / 'placements.yaml'
    monkeypatch.setattr(sys, 'argv', ['calibrate', 'segment', '--capture', str(session.output), '--output', str(out),
                                      '--parent-frame', 'base_link'])
    cli.main()
    doc = yaml.safe_load(out.read_text())
    assert doc['parent_frame'] == 'base_link' and doc['placement_count'] == 2 and doc['robot_calibration_valid'] is False
    assert doc['board']['square_m'] == SQUARE_M and 'robot_points_m' not in doc
    for placement in doc['placements']:
        picture = cv2.imread(str(tmp_path / placement['annotated_image']))
        assert picture is not None and picture.shape[:2] == (H, W)
        assert len(placement['corners']) == placement['corner_count']
    with pytest.raises(SystemExit):  # exclusive output: second run must not overwrite
        cli.main()


def synthetic_frames(count, start=0.0, step=0.2, shift=0.0, rms=0.3, corner_count=12, drift=0.0):
    ids = list(range(corner_count))
    return [{'timestamp': start + step * n, 'rms': rms, 'image': None,
             'corners': {i: np.array([0.01 * i + shift + drift * n, 0.02, 0.5]) for i in ids}} for n in range(count)]


def test_segment_drops_sparse_and_high_rms_frames():
    good = synthetic_frames(20)
    mixed = good[:10] + synthetic_frames(1, start=2.0, corner_count=5) + synthetic_frames(1, start=2.1, rms=5.0) + good[10:]
    assert len(segment(mixed, min_corners=8, max_rms_px=1.5)) == 1
    only_bad = synthetic_frames(30, corner_count=5) + synthetic_frames(30, start=10.0, rms=4.0)
    assert segment(only_bad, min_corners=8, max_rms_px=1.5) == []


def test_segment_requires_minimum_duration_and_splits_gaps_and_drift():
    assert segment(synthetic_frames(10), min_duration_s=3.0) == []  # 1.8 s only
    long_gap = synthetic_frames(20) + synthetic_frames(20, start=10.0)  # same pose, 6 s without frames: merged
    assert len(segment(long_gap, min_duration_s=3.0, max_gap_s=1.0)) == 1
    moved_after_gap = synthetic_frames(20) + synthetic_frames(20, start=10.0, shift=0.05)
    assert len(segment(moved_after_gap, min_duration_s=3.0, max_gap_s=1.0)) == 2
    drifting = synthetic_frames(40, drift=0.001)  # 1 mm per frame never stays within 3 mm of the mean
    assert segment(drifting, tolerance_m=0.003, min_duration_s=3.0) == []
    with pytest.raises(ValueError):
        segment([], tolerance_m=0)


def test_same_pose_after_occlusion_gap_is_one_placement():
    frames = synthetic_frames(10, start=0.0) + synthetic_frames(10, start=3.8)  # 2 s gap, same pose
    placements = segment(frames, min_duration_s=3.0, max_gap_s=1.0)
    assert len(placements) == 1
    assert placements[0]['frame_count'] == 20 and placements[0]['start_offset_s'] == 0.0
    assert placements[0]['duration_s'] == pytest.approx(1.8 + 1.8)  # the 2 s occlusion is not observed time
    assert segment(synthetic_frames(10) + synthetic_frames(10, start=3.8), min_duration_s=4.0) == []


def test_pose_a_then_b_then_a_stays_three_placements():
    frames = (synthetic_frames(20, start=0.0) + synthetic_frames(20, start=10.0, shift=0.05)
              + synthetic_frames(20, start=20.0))
    placements = segment(frames, min_duration_s=3.0, max_gap_s=1.0)
    assert [round(p['start_offset_s']) for p in placements] == [0, 10, 20]
    short_b = synthetic_frames(20, start=0.0) + synthetic_frames(5, start=10.0, shift=0.05) + synthetic_frames(20, start=20.0)
    assert len(segment(short_b, min_duration_s=3.0, max_gap_s=1.0)) == 2  # B is too short, but still separates A from A


def test_fifty_mm_move_still_splits_with_offsets():
    frames = synthetic_frames(20, start=5.0) + synthetic_frames(20, start=9.0, shift=0.05)  # moved 50 mm, no gap
    placements = segment(frames, min_duration_s=3.0, max_gap_s=1.0)
    assert len(placements) == 2
    assert [p['start_offset_s'] for p in placements] == pytest.approx([0.0, 4.0])


def test_segment_orders_by_time_and_reports_std_in_mm():
    frames = synthetic_frames(20, start=50.0, shift=0.1) + synthetic_frames(20, start=0.0)
    for n, frame in enumerate(frames[:20]):
        frame['corners'][0] = frame['corners'][0] + np.array([0.0005 * (-1) ** n, 0, 0])
    placements = segment(frames, min_duration_s=3.0)
    assert [round(p['start_timestamp']) for p in placements] == [0, 50]
    assert placements[0]['corners'][0]['std_mm'][0] == pytest.approx(0.0, abs=1e-9)  # t=0 group is unperturbed
    assert placements[1]['corners'][0]['std_mm'][0] == pytest.approx(0.5 * np.sqrt(20 / 19), rel=0.05)  # +-0.5 mm alternating


def test_load_capture_tolerates_truncated_last_line_only(tmp_path):
    session = record_sequence(tmp_path, [pose()], seconds=1.0)
    complete = len(load_capture(session.output)[1])
    with open(session.output, 'a', encoding='utf-8') as stream:
        stream.write('{"type":"frame","seq":99,"timest')
    assert len(load_capture(session.output)[1]) == complete
    broken = tmp_path / 'broken.jsonl'
    lines = session.output.read_text().splitlines()
    broken.write_text('\n'.join([lines[0], '{oops', lines[1]]) + '\n')
    with pytest.raises(ValueError):
        load_capture(broken)
    (tmp_path / 'nohdr.jsonl').write_text(lines[1] + '\n')
    with pytest.raises(ValueError):
        load_capture(tmp_path / 'nohdr.jsonl')


def _placements_doc():
    ids = [0, 5, 23, 18]
    xy = {0: (0, 0), 5: (0.175, 0), 23: (0.175, 0.105), 18: (0, 0.105)}
    corners = [{'id': i, 'mean_m': [x, y, 0.5]} for i, (x, y) in xy.items()]
    return ids, xy, {'board': {'squares_x': 7, 'square_m': 0.035}, 'placements': [{'index': 2, 'corners': corners}]}


def test_pair_converts_mm_and_rejects_bad_input(tmp_path, monkeypatch):
    from fr5_camera_calibration.pair import pair
    ids, xy, doc = _placements_doc()
    tcp = {'placement_2': {'corner_ids': ids, 'tcp_xyz_mm': [[-300 + 1000 * x, -200 + 1000 * y, 10.0] for x, y in xy.values()]}}
    out = pair(doc, tcp)
    assert out['robot_points_m'][1] == pytest.approx([-0.125, -0.2, 0.01]) and len(out['camera_points_m']) == 4
    swapped = {'placement_2': {'corner_ids': ids, 'tcp_xyz_mm': [tcp['placement_2']['tcp_xyz_mm'][i] for i in (0, 2, 1, 3)]}}
    with pytest.raises(ValueError):
        pair(doc, swapped)
    with pytest.raises(ValueError):
        pair(doc, {'placement_2': {**tcp['placement_2'], 'corner_ids': [0, 5, 23, 99]}})
    with pytest.raises(ValueError):
        pair(doc, {'placement_9': tcp['placement_2']})
    with pytest.raises(ValueError):  # metres typed instead of millimetres
        pair(doc, {'placement_2': {**tcp['placement_2'], 'tcp_xyz_mm': [[v / 1000 for v in p] for p in tcp['placement_2']['tcp_xyz_mm']]}})
    placements, tcp_file, result = tmp_path / 'p.yaml', tmp_path / 't.yaml', tmp_path / 'o.yaml'
    placements.write_text(yaml.safe_dump(doc))
    tcp_file.write_text(yaml.safe_dump(tcp))
    monkeypatch.setattr(sys, 'argv', ['calibrate', 'pair', '--placements', str(placements), '--tcp', str(tcp_file), '--output', str(result)])
    cli.main()
    assert len(yaml.safe_load(result.read_text())['pairs']) == 4
    with pytest.raises(SystemExit):
        cli.main()


# ---- check: live comparison of base position with typed TCP values ----
from pathlib import Path

from fr5_camera_calibration.check import CornerAverager, compare, parse_tcp_mm, to_base
from fr5_camera_calibration.core import document_transform, load_validated, matrix_to_quaternion

VALIDATED = Path(__file__).resolve().parents[1] / 'calibration_results' / '2026-12-07' / 'validated.yaml'


def synthetic_doc():
    rotation, _ = cv2.Rodrigues(np.array([0.1, 3.0, -0.2]))
    return {'rotation_xyzw': matrix_to_quaternion(rotation), 'translation_m': [-0.3, 0.07, 0.7]}


def test_check_error_matches_known_pose_and_parse_tcp():
    doc, (rotation, t) = synthetic_doc(), pose()
    averager = CornerAverager(BOARD, [0, 5], frames=3)
    assert averager.handle_image(b'', 'bgr8', H, W, W * 3) == 'no_camera_info'
    averager.set_camera_info(K.reshape(-1).tolist(), D.tolist(), W, H)
    image = render(rotation, t)
    statuses = [averager.handle_image(image.tobytes(), 'bgr8', H, W, W * 3) for _ in range(3)]
    assert statuses == ['accepted'] * 3 and averager.done
    result = averager.results()
    ids = np.array([0, 5])
    expected = np.array([to_base(doc, p) for p in truth(rotation, t, ids)])
    for row, corner in zip(expected, [0, 5]):
        base = to_base(doc, result[corner]['camera_m'])
        assert np.linalg.norm(base - row) < 0.003 and max(result[corner]['std_mm']) < 0.5
        delta, error = compare(base, row * 1000.0 + np.array([3.0, 4.0, 0.0]))  # typed TCP 5 mm away
        assert error == pytest.approx(5.0, abs=3.0) and len(delta) == 3
    assert compare([0.1, 0.2, 0.3], [100.0, 200.0, 303.0])[1] == pytest.approx(3.0)
    assert parse_tcp_mm('-433.3, -354.7 -7.9') == [-433.3, -354.7, -7.9]
    for bad in ['1 2', '1 2 3 4', '1 2 nan', 'a b c']:
        with pytest.raises(ValueError):
            parse_tcp_mm(bad)
    with pytest.raises(ValueError):
        CornerAverager(BOARD, [24])  # a 7x5 board has corner IDs 0..23
    with pytest.raises(ValueError):
        CornerAverager(BOARD, [0, 0])


def test_check_rejects_frames_without_the_wanted_corner():
    averager = CornerAverager(BOARD, [0], frames=2)
    averager.set_camera_info(K.reshape(-1).tolist(), D.tolist(), W, H)
    blank = np.full((H, W, 3), 128, np.uint8)
    assert averager.handle_image(blank.tobytes(), 'bgr8', H, W, W * 3) == 'rejected' and not averager.done


@pytest.mark.skipif(not VALIDATED.exists(), reason='validated.yaml not in this checkout')
def test_committed_validated_calibration_loads_unchanged_and_tf_composes():
    doc = load_validated(str(VALIDATED), '348522075049')
    assert doc['calibration_id'] == '590e56d2bda06f59' and doc['parent_frame'] == 'base_link'
    with pytest.raises(ValueError):
        load_validated(str(VALIDATED), '000000000000')
    # publish_calibration publishes base_link -> camera_link = T_base_optical @ inv(T_link_optical);
    # vision_relay later sees base -> optical = that transform @ T_link_optical and requires allclose to the file.
    from fr5_camera_calibration.core import quaternion_to_matrix
    t_link_optical = np.eye(4)
    t_link_optical[:3, :3] = quaternion_to_matrix([-0.5, 0.5, -0.5, 0.5])  # RealSense link -> colour optical
    t_link_optical[:3, 3] = [0.0, -0.0147, 0.0]
    t_base_link = document_transform(doc) @ np.linalg.inv(t_link_optical)
    assert np.allclose(t_base_link @ t_link_optical, document_transform(doc), atol=1e-5, rtol=0)
    assert np.allclose(t_base_link[:3, :3] @ t_base_link[:3, :3].T, np.eye(3), atol=1e-9)
