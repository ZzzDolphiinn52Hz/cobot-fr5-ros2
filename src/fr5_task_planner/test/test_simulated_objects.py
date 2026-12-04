import time
from types import SimpleNamespace
import threading
import pytest

from fr5_task_planner.manager import TaskError, TaskManager
from fr5_task_planner.simulated_objects import SimulatedObjects
from test_manager import MockAdapter


def registry():
    r = SimulatedObjects()
    r.heartbeat(time.time_ns())
    return r


def test_simulation_has_stable_identity_and_no_calibration():
    r = registry()
    first = r.snapshot()
    assert first['source'] == 'simulated' and first['frame_id'] == 'base_link'
    assert not first['calibration_valid'] and first['calibration_id'] is None
    r.attach('sim_red_01')
    rev = r.objects['sim_red_01']['revision']
    r.move_attached('sim_red_01', [.2,.1,.4], [0,0,0,1], rev)
    assert r.snapshot()['objects'][0]['position_m'] == [.2,.1,.4]
    r.place('sim_red_01', [.35,-.2,.2])
    r.move_attached('sim_red_01', [9,9,9], [0,0,0,1], rev)
    assert r.resolve('sim_red_01')['position_m'] == [.35,-.2,.2]
    assert r.snapshot()['objects'][0]['object_id'] == first['objects'][0]['object_id']


@pytest.mark.parametrize('bad', ['stale', 'missing', 'invalid', 'attached'])
def test_resolve_rejects_bad_object(bad):
    r = registry()
    ident = 'sim_red_01'
    if bad == 'stale':
        r.received -= 2
    elif bad == 'missing':
        ident = 'missing'
    elif bad == 'invalid':
        r.objects[ident]['position_m'] = [float('nan'),0,0]
    else:
        r.attach(ident)
    with pytest.raises(TaskError):
        r.resolve(ident)


def test_manager_resolves_pick_and_checks_revision():
    r = registry()
    owner = SimpleNamespace(lock=threading.RLock(), plan_lock=threading.Lock(),
                            active_id=None, session='session', requests={},
                            simulated_objects=r, fresh_positions=lambda: [0.0]*6)
    manager = TaskManager(owner, MockAdapter())
    plan = manager.plan({'object_id':'sim_red_01', 'place_position_m':[.35,-.2,.2]})
    stored = manager.plans[plan['task_plan_id']]['task']
    assert stored['pick_position_m'] == [.4,.1,.2]
    assert r.objects['sim_red_01']['state'] == 'available'
    r.place('sim_red_01', [.5,.1,.2])
    from uuid import uuid4
    with pytest.raises(TaskError, match='changed'):
        manager.start({'task_plan_id':plan['task_plan_id'], 'request_id':str(uuid4())})
