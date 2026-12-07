import time
import threading
from types import SimpleNamespace
from uuid import uuid4

import pytest

from fr5_task_planner.manager import TaskError, TaskManager


class MockAdapter:
    def __init__(self):
        self.release = threading.Event()
        self.goal_count = 0

    def scene(self, object_id, pick):
        return {'attached': False}

    def attach(self, scene, object_id, state):
        return {'attached': True}

    def detach(self, scene, object_id, state, place):
        return {'attached': False}

    def plan_joints(self, state, scene, joints):
        next_state = [v + 0.01 for v in state]
        return [{'time_from_start_sec': 1.0, 'positions_rad': next_state}], next_state

    def plan_pose(self, state, scene, target, orientation, cartesian):
        next_state = [v + 0.01 for v in state]
        return [{'time_from_start_sec': 1.0, 'positions_rad': next_state}], next_state

    def execution_adapter(self):
        return self

    def add_object(self, object_id, pick):
        pass

    def attach_object(self, object_id):
        pass

    def detach_object(self, object_id, place):
        pass

    def execute_trajectory(self, trajectory):
        self.goal_count += 1
        self.release.wait(2)
        return 'succeeded'

    def cancel(self):
        self.release.set()


def test_exclusive_ownership_and_duplicate_request():
    owner = SimpleNamespace(lock=threading.RLock(), plan_lock=threading.Lock(),
                            active_id=None, session=str(uuid4()), requests={},
                            fresh_positions=lambda: [0.0] * 6)
    adapter = MockAdapter()
    manager = TaskManager(owner, adapter)
    plan = manager.plan({'object_id': 'cube', 'pick_position_m': [0.4, 0, 0.2],
                         'place_position_m': [0.3, 0.1, 0.2]})
    rid = str(uuid4())
    body = {'task_plan_id': plan['task_plan_id'], 'request_id': rid}
    first = manager.start(body)
    assert manager.start(body)['execution_id'] == first['execution_id']
    with pytest.raises(TaskError) as error:
        manager.start({**body, 'request_id': str(uuid4())})
    assert error.value.status == 409
    adapter.release.set()
    for _ in range(100):
        if manager.get(first['execution_id'])['status'] == 'succeeded':
            break
        time.sleep(0.01)
    assert manager.get(first['execution_id'])['status'] == 'succeeded'
    assert adapter.goal_count == 7  # home plus six motion stages


@pytest.mark.parametrize('condition', ['expired', 'changed', 'stale', 'request_conflict'])
def test_rejects_bad_execution_preconditions(condition):
    owner = SimpleNamespace(lock=threading.RLock(), plan_lock=threading.Lock(),
                            active_id=None, session=str(uuid4()), requests={},
                            fresh_positions=lambda: [0.0] * 6)
    manager = TaskManager(owner, MockAdapter())
    plan = manager.plan({'object_id': 'cube', 'pick_position_m': [0.4,0,0.2],
                         'place_position_m': [0.3,0,0.2]})
    rid = str(uuid4())
    if condition == 'expired':
        manager.plans[plan['task_plan_id']]['deadline'] = time.monotonic() - 1
    elif condition == 'changed':
        owner.fresh_positions = lambda: [0.2] * 6
    elif condition == 'stale':
        def stale():
            raise TaskError(409, 'Joint feedback is stale')
        owner.fresh_positions = stale
    else:
        owner.requests[rid] = 'motion'
    with pytest.raises(TaskError) as error:
        manager.start({'task_plan_id': plan['task_plan_id'], 'request_id': rid})
    assert error.value.status == 409
    assert manager.adapter.goal_count == 0
