"""Shared wire format for the local relay and the read-only Gateway."""
import math
import time
from datetime import datetime, timezone
from uuid import uuid4

JOINTS = tuple(f'j{i}' for i in range(1, 7))
VERSION = '0.1'
MAX_AGE_NS = 10**9


def ordered_positions(names, positions):
    if len(names) != len(positions) or len(set(names)) != len(names):
        raise ValueError('Malformed JointState')
    by_name = dict(zip(names, positions))
    result = [by_name[name] for name in JOINTS]
    if not all(math.isfinite(value) for value in result):
        raise ValueError('Non-finite joint position')
    return result


class Telemetry:
    def __init__(self):
        self.session = str(uuid4())
        self.sequence = 0
        self.stamp_ns = 0
        self.received_ns = 0
        self.positions = []

    def update(self, packet):
        stamp = packet['stamp_ns']
        values = packet['positions']
        if type(stamp) is not int or not self.stamp_ns < stamp <= time.time_ns():
            return
        if not isinstance(values, list) or len(values) != len(JOINTS):
            return
        if not all(type(v) in (float, int) and math.isfinite(v) for v in values):
            return
        self.stamp_ns = stamp
        self.positions = values
        self.received_ns = time.monotonic_ns()
        self.sequence += 1

    def snapshot(self):
        stale = (not self.stamp_ns
                 or time.time_ns() - self.stamp_ns >= MAX_AGE_NS
                 or time.monotonic_ns() - self.received_ns >= MAX_AGE_NS)
        timestamp = None
        if self.stamp_ns:
            seconds, nanoseconds = divmod(self.stamp_ns, 10**9)
            base = datetime.fromtimestamp(seconds, timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')
            timestamp = f'{base}.{nanoseconds:09d}Z'
        return {
            'schema_version': VERSION,
            'robot_id': 'fr5_primary',
            'session_id': self.session,
            'sequence': self.sequence,
            'timestamp': timestamp,
            'hardware_mode': 'fake',
            'connected': not stale,
            'joint_names': list(JOINTS),
            'joint_positions_rad': self.positions,
            'robot_state': 'unknown',
            'stale': stale,
        }
