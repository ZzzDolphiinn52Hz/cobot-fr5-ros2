import json
from pathlib import Path

import pytest

from fr5_task_planner.executor import SimulatedGripper, TaskExecutor
from fr5_task_planner.planner import STAGES, TaskPlanner


class FakeMotion:
    def __init__(self):
        self.calls = []
        self.attached = False

    def scene(self, object_id, pick):
        return {'object': object_id, 'attached': False}

    def attach(self, scene, object_id, state):
        return {**scene, 'attached': True}

    def detach(self, scene, object_id, state, place):
        return {**scene, 'attached': False}

    def plan_pose(self, state, scene, target, orientation, cartesian):
        self.calls.append((state, scene['attached'], cartesian))
        return [{'time_from_start_sec': 1.0, 'positions_rad': [state + 1]}], state + 1

    def add_object(self, object_id, pick):
        pass

    def attach_object(self, object_id):
        self.attached = True

    def detach_object(self, object_id, place):
        self.attached = False

    def execute_trajectory(self, trajectory):
        return 'succeeded'

    def cancel(self):
        pass


def test_task_plans_all_stages_and_propagates_state():
    motion = FakeMotion()
    data = json.loads((Path(__file__).parent / 'task_fixture.json').read_text())
    plan = TaskPlanner(motion).plan(**{'object_id': data['object_id'],
                                        'pick': data['pick_position_m'],
                                        'place': data['place_position_m']}, initial_state=0)
    assert [s['name'] for s in plan['stages']] == list(STAGES)
    assert [c[0] for c in motion.calls] == list(range(6))
    assert [c[1] for c in motion.calls] == [False, False, True, True, True, False]
    assert [c[2] for c in motion.calls] == [False, True, True, False, True, True]
    assert plan['end_state'] == 6
    gripper = SimulatedGripper()
    status, completed = TaskExecutor(motion, gripper).execute(plan, lambda *_: None)
    assert status == 'succeeded' and completed == list(STAGES)
    assert not gripper.closed and not motion.attached


def test_invalid_position_is_rejected():
    with pytest.raises(ValueError):
        TaskPlanner(FakeMotion()).plan('item', [float('nan'), 0, 0], [0, 0, 0], 0)


def test_planning_failure_returns_no_task_and_never_executes():
    motion = FakeMotion()
    def fail(*args, **kwargs):
        raise ValueError('unreachable')
    motion.plan_pose = fail
    with pytest.raises(ValueError, match='unreachable'):
        TaskPlanner(motion).plan('cube', [.4,0,.2], [.3,0,.2], 0)
    assert not motion.attached


def test_cancel_before_dispatch_sends_no_trajectory():
    motion = FakeMotion()
    plan = TaskPlanner(motion).plan('cube', [.4,0,.2], [.3,0,.2], 0)
    motion.execute_trajectory = lambda _: pytest.fail('trajectory dispatched after cancel')
    runner = TaskExecutor(motion, SimulatedGripper())
    runner.cancel()
    assert runner.execute(plan, lambda *_: None) == ('cancelled', [])
