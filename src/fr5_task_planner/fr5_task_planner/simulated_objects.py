"""Authoritative simulated object registry, clocked by GenericSystem feedback."""
import copy
import math
import time

from .manager import TaskError


class SimulatedObjects:
    def __init__(self):
        self.objects = {
            'sim_red_01': {'object_id': 'sim_red_01', 'class_name': 'red', 'color': 'red',
                           'dimensions_m': [0.04]*3, 'position_m': [0.4, 0.1, 0.2],
                           'orientation_xyzw': [0., 0., 0., 1.], 'state': 'available',
                           'revision': 1}
        }
        self.sequence = 0
        self.stamp = 0
        self.received = 0

    def heartbeat(self, stamp_ns):
        if stamp_ns > self.stamp:
            self.stamp = stamp_ns
            self.received = time.monotonic()
            self.sequence += 1

    def stale(self):
        return (not self.stamp or time.monotonic() - self.received >= 1
                or not 0 <= time.time_ns() - self.stamp < 10**9)

    def resolve(self, object_id):
        if self.stale():
            raise TaskError(409, 'Simulated object source is stale')
        obj = self.objects.get(object_id)
        if obj is None:
            raise TaskError(404, 'Simulated object not found')
        if obj['state'] != 'available':
            raise TaskError(409, 'Simulated object is not available')
        xyz = obj['position_m']
        if len(xyz) != 3 or not all(math.isfinite(v) for v in xyz):
            raise TaskError(409, 'Invalid simulated object pose')
        dims, orientation = obj['dimensions_m'], obj['orientation_xyzw']
        if (len(dims) != 3 or not all(math.isfinite(v) and v > 0 for v in dims)
                or len(orientation) != 4 or not all(math.isfinite(v) for v in orientation)
                or abs(sum(v*v for v in orientation) - 1) > 1e-5):
            raise TaskError(409, 'Invalid simulated object geometry')
        return copy.deepcopy(obj)

    def attach(self, object_id):
        obj = self.objects[object_id]
        obj['state'] = 'attached'
        obj['revision'] += 1
        self.sequence += 1

    def move_attached(self, object_id, xyz, quaternion, revision):
        obj = self.objects[object_id]
        if obj['state'] == 'attached' and obj['revision'] == revision:
            obj['position_m'] = list(xyz)
            obj['orientation_xyzw'] = list(quaternion)
            self.sequence += 1

    def place(self, object_id, xyz):
        obj = self.objects[object_id]
        obj.update(state='available', position_m=list(xyz), orientation_xyzw=[0.,0.,0.,1.])
        obj['revision'] += 1
        self.sequence += 1

    def snapshot(self):
        stale = self.stale()
        objects = []
        for obj in self.objects.values():
            item = copy.deepcopy(obj)
            item.update(base_position_m=None if stale else list(obj['position_m']),
                        position_semantics='simulated_object_center',
                        depth_valid=False, grasp_candidate_valid=False)
            objects.append(item)
        return {'schema_version': '0.5', 'source': 'simulated', 'sequence': self.sequence,
                'timestamp': self.stamp / 1e9 if self.stamp else None,
                'timestamp_clock': 'ros', 'frame_id': 'base_link', 'stale': stale,
                'calibration_valid': False, 'calibration_id': None, 'objects': objects}
