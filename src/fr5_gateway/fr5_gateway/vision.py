"""Validation and freshness for the latest vision snapshot."""
import copy
import math
import time

MAX_AGE = 1.0


def point(value):
    return (isinstance(value, list) and len(value) == 3 and
            all(type(v) in (float, int) and math.isfinite(v) for v in value))


class VisionRegistry:
    def __init__(self):
        self.data = None
        self.received = 0.0
        self.sequence = 0

    def update(self, payload):
        if not isinstance(payload, dict) or payload.get('source') not in ('mock', 'fr5_vision/opencv'):
            raise ValueError('Invalid source')
        stamp = payload.get('timestamp')
        if type(stamp) not in (int, float) or not math.isfinite(stamp) or stamp <= 0:
            raise ValueError('Invalid timestamp')
        if payload.get('timestamp_clock') != 'ros' or not isinstance(payload.get('frame_id'), str) or not payload['frame_id']:
            raise ValueError('Invalid frame or clock')
        if not isinstance(payload.get('objects'), list):
            raise ValueError('Invalid objects')
        objects = []
        calibration_id = payload.get('calibration_id')
        valid_calibration = payload.get('calibration_valid') is True and isinstance(calibration_id, str) and bool(calibration_id) and payload['source'] != 'mock'
        for item in payload['objects']:
            if not isinstance(item, dict) or not isinstance(item.get('object_id'), str) or not isinstance(item.get('class_name'), str):
                raise ValueError('Invalid object')
            depth_valid = item.get('depth_valid') is True
            position = item.get('position_m')
            if depth_valid and not point(position):
                raise ValueError('Invalid position')
            base = item.get('base_position_m')
            objects.append({
                'object_id': item['object_id'], 'class_name': item['class_name'],
                'position_m': position if depth_valid else None,
                'position_semantics': 'visible_surface_sample',
                'base_position_m': base if valid_calibration and depth_valid and point(base) else None,
                'depth_valid': depth_valid, 'grasp_candidate_valid': False,
            })
        if self.data and stamp <= self.data['timestamp']:
            return
        self.sequence += 1
        self.received = time.monotonic()
        self.data = {
            'schema_version': '0.3', 'source': payload['source'], 'sequence': self.sequence,
            'timestamp': stamp, 'timestamp_clock': 'ros', 'frame_id': payload['frame_id'],
            'stale': False, 'calibration_valid': valid_calibration,
            'calibration_id': calibration_id if valid_calibration else None, 'objects': objects,
        }

    def snapshot(self):
        if self.data is None:
            return {'schema_version': '0.3', 'source': None, 'sequence': 0, 'timestamp': None,
                    'timestamp_clock': 'ros', 'frame_id': None, 'stale': True,
                    'calibration_valid': False, 'calibration_id': None, 'objects': []}
        data = copy.deepcopy(self.data)
        data['stale'] = time.monotonic() - self.received >= MAX_AGE
        if data['stale']:
            for item in data['objects']:
                item['base_position_m'] = None
        return data
