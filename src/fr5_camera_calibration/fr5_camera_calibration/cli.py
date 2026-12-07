"""Manual measured-point calibration CLI; never talks to the robot."""
import argparse
from pathlib import Path
import yaml
from .core import candidate, validate_heldout


def load(path):
    with open(path, encoding='utf-8') as stream:
        return yaml.safe_load(stream)


def write_new(path, document):
    # Exclusive creation protects measured data from accidental overwrites.
    with open(path, 'x', encoding='utf-8') as stream:
        yaml.safe_dump(document, stream, sort_keys=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    collect = commands.add_parser('collect', help='Enter pairs measured independently, all in meters')
    collect.add_argument('--output', required=True)
    fit = commands.add_parser('solve')
    fit.add_argument('--points', required=True)
    fit.add_argument('--output', required=True)
    fit.add_argument('--parent-frame', required=True)
    fit.add_argument('--optical-frame', required=True)
    fit.add_argument('--camera-serial', default='')
    fit.add_argument('--physical-measurements', action='store_true', help='Only for real independently measured data')
    validate = commands.add_parser('validate')
    validate.add_argument('--candidate', required=True)
    validate.add_argument('--heldout-points', required=True)
    validate.add_argument('--output', required=True)
    validate.add_argument('--max-rms-m', type=float, required=True)
    validate.add_argument('--max-error-m', type=float, required=True)
    record = commands.add_parser('record', help='Unattended ChArUco capture to JSONL; subscribes only, no robot contact')
    record.add_argument('--output', required=True, help='New .jsonl file (exclusive create)')
    record.add_argument('--image-dir', help='New directory for stable-pose JPEGs (default: OUTPUT without .jsonl + _images)')
    record.add_argument('--image-topic', default='/camera/camera/color/image_raw')
    record.add_argument('--camera-info-topic', default='/camera/camera/color/camera_info')
    record.add_argument('--squares-x', type=int, default=7)
    record.add_argument('--squares-y', type=int, default=5)
    record.add_argument('--square-m', type=float, required=True, help='Measured square side in metres')
    record.add_argument('--marker-m', type=float, required=True, help='Measured marker side in metres')
    record.add_argument('--dictionary', default='DICT_4X4_50')
    record.add_argument('--rate-hz', type=float, default=5.0)
    record.add_argument('--stable-tolerance-m', type=float, default=0.003)
    record.add_argument('--stable-frames', type=int, default=3)
    record.add_argument('--jpeg-quality', type=int, default=90)
    seg = commands.add_parser('segment', help='Offline: group a capture into stable board placements')
    seg.add_argument('--capture', required=True)
    seg.add_argument('--output', required=True, help='New YAML summary (exclusive create)')
    seg.add_argument('--annotated-dir', help='New directory for annotated JPEGs (default: OUTPUT without extension + _annotated)')
    seg.add_argument('--parent-frame', required=True, help='Robot base frame these placements will later be paired with, e.g. base_link')
    seg.add_argument('--tolerance-m', type=float, default=0.003)
    seg.add_argument('--min-duration-s', type=float, default=3.0)
    seg.add_argument('--min-corners', type=int, default=8)
    seg.add_argument('--max-rms-px', type=float, default=1.5)
    seg.add_argument('--max-gap-s', type=float, default=1.0)
    pr = commands.add_parser('pair', help='Offline: pair placements with measured TCP points into a points file')
    pr.add_argument('--placements', required=True)
    pr.add_argument('--tcp', required=True, help='YAML: placement_N: {corner_ids: [...], tcp_xyz_mm: [[x, y, z], ...]}')
    pr.add_argument('--output', required=True, help='New points YAML for solve or validate (exclusive create)')
    pr.add_argument('--max-geometry-error-m', type=float, default=0.005)
    chk = commands.add_parser('check', help='Live: print base position of ChArUco corners next to typed TCP values; no robot contact')
    chk.add_argument('--calibration', required=True, help='validated.yaml')
    chk.add_argument('--camera-serial', required=True, help='Must equal the serial inside the calibration')
    chk.add_argument('--corner-id', type=int, nargs='+', required=True)
    chk.add_argument('--tcp-mm', type=float, nargs=3, metavar=('X', 'Y', 'Z'), help='TCP value for a single corner; otherwise typed at the prompt')
    chk.add_argument('--frames', type=int, default=15)
    chk.add_argument('--timeout-s', type=float, default=30.0)
    chk.add_argument('--image-topic', default='/camera/camera/color/image_raw')
    chk.add_argument('--camera-info-topic', default='/camera/camera/color/camera_info')
    chk.add_argument('--squares-x', type=int, default=7)
    chk.add_argument('--squares-y', type=int, default=5)
    chk.add_argument('--square-m', type=float, required=True)
    chk.add_argument('--marker-m', type=float, required=True)
    chk.add_argument('--dictionary', default='DICT_4X4_50')
    chk.add_argument('--max-rms-px', type=float, default=1.5)
    args = parser.parse_args()
    try:
        if args.command == 'record':
            from .capture import CaptureSession
            from .record_node import run
            out = Path(args.output)
            board = {'squares_x': args.squares_x, 'squares_y': args.squares_y, 'square_m': args.square_m,
                     'marker_m': args.marker_m, 'dictionary_name': args.dictionary}
            session = CaptureSession(out, args.image_dir or out.with_name(out.stem + '_images'), board,
                                     rate_hz=args.rate_hz, tolerance_m=args.stable_tolerance_m,
                                     stable_frames=args.stable_frames, jpeg_quality=args.jpeg_quality)
            run(session, args.image_topic, args.camera_info_topic)
        elif args.command == 'segment':
            from .segment import load_capture, segment, write_annotated, to_document
            source = Path(args.capture)
            header, frames = load_capture(source)
            settings = {'tolerance_m': args.tolerance_m, 'min_duration_s': args.min_duration_s,
                        'min_corners': args.min_corners, 'max_rms_px': args.max_rms_px, 'max_gap_s': args.max_gap_s}
            placements = segment(frames, **settings)
            out = Path(args.output)
            if out.exists():
                raise FileExistsError(f'{out} already exists')
            write_annotated(placements, header, source.parent, args.annotated_dir or out.with_name(out.stem + '_annotated'))
            doc = to_document(header, placements, settings, source)
            doc['parent_frame'] = args.parent_frame
            write_new(out, doc)
            print(f'{"#":>3} {"start_offset_s":>14} {"duration_s":>10} {"frames":>7} {"corners":>8}')
            for p in placements:
                print(f"{p['index']:>3} {p['start_offset_s']:>14.1f} {p['duration_s']:>10.1f} {p['frame_count']:>7} {p['corner_count']:>8}")
            print(f'{len(frames)} frames -> {len(placements)} placements; no robot reference included, calibration not valid')
        elif args.command == 'check':
            from .check import CornerAverager, compare, parse_tcp_mm, to_base
            from .check_node import run as run_check
            from .core import load_validated
            import numpy as np
            doc = load_validated(args.calibration, args.camera_serial)
            if args.tcp_mm is not None and len(args.corner_id) != 1:
                raise ValueError('--tcp-mm needs exactly one --corner-id')
            board = {'squares_x': args.squares_x, 'squares_y': args.squares_y, 'square_m': args.square_m,
                     'marker_m': args.marker_m, 'dictionary_name': args.dictionary}
            averager = CornerAverager(board, args.corner_id, args.frames, args.max_rms_px)
            print(f"calibration_id {doc['calibration_id']}  {doc['parent_frame']} <- {doc['optical_frame']}  serial {doc['camera_serial']}")
            print('Keep the board still while measuring. No robot commands are sent.')
            if not run_check(averager, args.image_topic, args.camera_info_topic, args.timeout_s):
                raise ValueError(f'Not enough clean frames within {args.timeout_s:.0f} s: '
                                 f'{ {i: len(v) for i, v in averager.samples.items()} } of {args.frames}')
            rows = []
            for corner_id, result in averager.results().items():
                base = to_base(doc, result['camera_m'])
                tcp = args.tcp_mm if args.tcp_mm is not None else parse_tcp_mm(
                    input(f'TCP x y z in mm for corner {corner_id} (base_position_m = '
                          f'{base[0] * 1000:.1f} {base[1] * 1000:.1f} {base[2] * 1000:.1f} mm): '))
                delta, error = compare(base, tcp)
                rows.append((corner_id, base, tcp, delta, error, max(result['std_mm'])))
            print(f"{'corner':>6} {'base_position_m x y z (mm)':>34} {'tcp x y z (mm)':>30} {'delta x y z (mm)':>24} {'error_mm':>9} {'std_mm':>7}")
            for corner_id, base, tcp, delta, error, std in rows:
                print(f"{corner_id:>6} {base[0] * 1000:>10.1f} {base[1] * 1000:>10.1f} {base[2] * 1000:>10.1f} "
                      f"{tcp[0]:>10.1f} {tcp[1]:>9.1f} {tcp[2]:>9.1f} {delta[0]:>8.1f} {delta[1]:>7.1f} {delta[2]:>7.1f} {error:>9.2f} {std:>7.2f}")
            if len(rows) > 1:
                print(f'RMS error {float(np.sqrt(np.mean([r[4] ** 2 for r in rows]))):.2f} mm over {len(rows)} corners')
            if any(r[5] > 1.0 for r in rows):
                print('WARNING: std above 1 mm; the board moved during measurement, repeat before trusting these numbers')
            print('Reference only: compare with the tolerance chosen by the project owner; no pass/fail is decided here')
        elif args.command == 'pair':
            from .pair import pair
            doc = pair(load(args.placements), load(args.tcp), args.max_geometry_error_m)
            write_new(args.output, doc)
            print(f"{len(doc['camera_points_m'])} point pairs written; geometry check passed, calibration not solved")
        elif args.command == 'collect':
            camera, robot = [], []
            print('Enter camera x y z then robot-base x y z in meters. Empty line ends. No robot commands are sent.')
            while True:
                line = input('Six measured coordinates: ').strip()
                if not line:
                    break
                values = [float(x) for x in line.split()]
                if len(values) != 6:
                    print('Expected exactly six coordinates')
                    continue
                camera.append(values[:3])
                robot.append(values[3:])
            from .core import points
            points(camera)
            points(robot)
            write_new(args.output, {'camera_points_m': camera, 'robot_points_m': robot})
        elif args.command == 'solve':
            data = load(args.points)
            doc = candidate(data['camera_points_m'], data['robot_points_m'], args.parent_frame,
                            args.optical_frame, args.camera_serial, args.physical_measurements)
            write_new(args.output, doc)
            print('Candidate saved as invalid until independent held-out validation')
        else:
            data = load(args.heldout_points)
            doc = validate_heldout(load(args.candidate), data['camera_points_m'], data['robot_points_m'], args.max_rms_m, args.max_error_m)
            write_new(args.output, doc)
            print(f"Validation passed={doc['validation']['passed']}; physical valid={doc['valid']}")
    except (ValueError, KeyError, OSError, TypeError, EOFError) as error:
        parser.exit(2, f'Calibration rejected: {error}\n')


if __name__ == '__main__':
    main()
