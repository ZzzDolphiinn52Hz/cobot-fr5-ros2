"""Pure task orchestration, with an explicit motion and planning-scene adapter."""
import logging
import math
import os
from copy import deepcopy
from dataclasses import dataclass, field

LOG = logging.getLogger('fr5_task_planner')
STAGES = ('home', 'pre_grasp', 'approach', 'grasp', 'lift', 'transfer', 'place', 'release', 'retreat')


def position(value):
    if (not isinstance(value, (list, tuple)) or len(value) != 3
            or not all(type(v) in (float, int) and math.isfinite(v) for v in value)):
        raise ValueError('Position must contain three finite numbers')
    return tuple(float(v) for v in value)


def env_float(name, default):
    """Finite float from the environment; a bad value fails loudly instead of silently using the default."""
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = float(raw)
    except ValueError:
        value = math.nan
    if not math.isfinite(value):
        raise ValueError(f'{name} must be a finite number of metres, got {raw!r}')
    return value


def table_top_z_m():
    """Top face of the planning-scene workbench in base_link (FR5_TABLE_TOP_Z_M, default -0.010 m)."""
    return env_float('FR5_TABLE_TOP_Z_M', -0.010)


def min_tip_clearance_m():
    value = env_float('FR5_MIN_TIP_CLEARANCE_M', 0.005)
    if value < 0:
        raise ValueError('FR5_MIN_TIP_CLEARANCE_M must not be negative')
    return value


def object_size_m():
    """Planning box of the grasped object, FR5_OBJECT_SIZE_M="x,y,z" in metres (default 0.04 cube)."""
    raw = os.environ.get('FR5_OBJECT_SIZE_M')
    if raw is None or not raw.strip():
        return [0.04, 0.04, 0.04]
    try:
        size = [float(v) for v in raw.replace(',', ' ').split()]
    except ValueError:
        size = []
    if len(size) != 3 or not all(math.isfinite(v) and 0.002 <= v <= 0.2 for v in size):
        raise ValueError(f'FR5_OBJECT_SIZE_M must be three sizes in metres between 0.002 and 0.2, got {raw!r}')
    return size


@dataclass(frozen=True)
class GraspPlanner:
    clearance_m: float = 0.1
    table_top_z_m: float = field(default_factory=table_top_z_m)
    min_tip_clearance_m: float = field(default_factory=min_tip_clearance_m)
    # Tool Z points downward in base_link.
    orientation_xyzw: tuple = (1.0, 0.0, 0.0, 0.0)
    # SRDF named state pos2: elbow bent, tool pointing down, tip near (-0.10, -0.42, 0.20) in base_link.
    home_joints: tuple = (1.0631, -1.6889, 1.9839, -1.8239, -1.5018, 0.0)

    def clamp(self, label, point):
        """Keep the tool tip at least min_tip_clearance_m above the table top."""
        floor = self.table_top_z_m + self.min_tip_clearance_m
        if point[2] >= floor:
            return point
        LOG.warning('%s tip z %.4f m is below table floor %.4f m (table top %.4f + clearance %.4f); clamped',
                    label, point[2], floor, self.table_top_z_m, self.min_tip_clearance_m)
        return (point[0], point[1], floor)

    def poses(self, pick, place):
        px, py, pz = self.clamp('pick', position(pick))
        dx, dy, dz = self.clamp('place', position(place))
        return {
            'pre_grasp': (px, py, pz + self.clearance_m),
            'approach': (px, py, pz),
            'lift': (px, py, pz + self.clearance_m),
            'transfer': (dx, dy, dz + self.clearance_m),
            'place': (dx, dy, dz),
            'retreat': (dx, dy, dz + self.clearance_m),
        }


class TaskPlanner:
    def __init__(self, motion, grasp=None):
        self.motion = motion
        self.grasp = grasp or GraspPlanner()

    def plan(self, object_id, pick, place, initial_state):
        if not isinstance(object_id, str) or not object_id.strip():
            raise ValueError('object_id is required')
        pick, place = position(pick), position(place)
        poses = self.grasp.poses(pick, place)
        state = deepcopy(initial_state)
        scene = self.motion.scene(object_id, pick)
        stages = []
        for name in STAGES:
            if name == 'home':
                try:
                    trajectory, end_state = self.motion.plan_joints(state, scene, list(self.grasp.home_joints))
                except ValueError as error:
                    raise ValueError(f'{name}: {error}') from error
                stages.append({'name': name, 'trajectory': trajectory})
                state = deepcopy(end_state)
            elif name == 'grasp':
                scene = self.motion.attach(scene, object_id, state)
                stages.append({'name': name, 'trajectory': []})
            elif name == 'release':
                scene = self.motion.detach(scene, object_id, state, place)
                stages.append({'name': name, 'trajectory': []})
            else:
                try:
                    trajectory, end_state = self.motion.plan_pose(
                        state, scene, poses[name], self.grasp.orientation_xyzw,
                        cartesian=name in ('approach', 'lift', 'place', 'retreat'))
                except ValueError as error:
                    raise ValueError(f'{name}: {error}') from error
                if not trajectory:
                    raise ValueError(f'No trajectory for {name}')
                stages.append({'name': name, 'trajectory': trajectory})
                state = deepcopy(end_state)
        return {'object_id': object_id, 'pick_position_m': list(pick),
                'place_position_m': list(place), 'start_state': deepcopy(initial_state),
                'end_state': state, 'stages': stages}
