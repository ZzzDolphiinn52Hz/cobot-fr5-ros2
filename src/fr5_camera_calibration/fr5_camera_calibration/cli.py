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
    args = parser.parse_args()
    try:
        if args.command == 'collect':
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
    except (ValueError, KeyError, OSError, TypeError) as error:
        parser.exit(2, f'Calibration rejected: {error}\n')


if __name__ == '__main__':
    main()
