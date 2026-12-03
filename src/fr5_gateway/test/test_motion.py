import threading
import time
from types import SimpleNamespace
from uuid import uuid4

import pytest

from fr5_gateway.motion import Motion, RequestError


class FakeExecute:
    def __init__(self):
        self.sent = 0

    def server_is_ready(self):
        return True

    def send_goal_async(self, _goal):
        self.sent += 1
        return SimpleNamespace(add_done_callback=lambda callback: None)


def backend():
    node = SimpleNamespace(
        lock=threading.RLock(), requests={}, executions={}, plans={}, active_id=None,
        execute=FakeExecute(), positions=[0.0] * 6,
        stamp=time.time_ns(), received=time.monotonic_ns(),
    )
    node.public = Motion.public
    node.fresh_positions = lambda: Motion.fresh_positions(node)
    return node


def test_execution_idempotency_and_conflict():
    node = backend()
    plan_id, request_id = str(uuid4()), str(uuid4())
    node.plans[plan_id] = {'start': [0.0] * 6, 'deadline': time.monotonic() + 60,
                           'trajectory': __import__('moveit_msgs.msg', fromlist=['RobotTrajectory']).RobotTrajectory()}
    body = {'plan_id': plan_id, 'request_id': request_id}
    first = Motion.start(node, body)
    assert Motion.start(node, body) == first
    assert node.execute.sent == 1
    with pytest.raises(RequestError) as error:
        Motion.start(node, {'plan_id': plan_id, 'request_id': str(uuid4())})
    assert error.value.status == 409


@pytest.mark.parametrize('condition', ['stale', 'expired', 'changed'])
def test_execution_rejects_invalid_preconditions(condition):
    node = backend()
    plan_id = str(uuid4())
    node.plans[plan_id] = {'start': [0.0] * 6, 'deadline': time.monotonic() + 60}
    if condition == 'stale':
        node.received -= 2_000_000_000
    elif condition == 'expired':
        node.plans[plan_id]['deadline'] = time.monotonic() - 1
    else:
        node.positions[0] = 0.1
    with pytest.raises(RequestError) as error:
        Motion.start(node, {'plan_id': plan_id, 'request_id': str(uuid4())})
    assert error.value.status == 409
    assert node.execute.sent == 0
