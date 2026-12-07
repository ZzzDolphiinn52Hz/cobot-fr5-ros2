"""Exercise the real adapter with mocked ROS message/action/service boundaries."""
import copy
import importlib
import sys
import types
from types import SimpleNamespace as NS

import pytest


class Message:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


def module(monkeypatch, name, **types_):
    result = types.ModuleType(name)
    result.__dict__.update(types_)
    monkeypatch.setitem(sys.modules, name, result)


@pytest.fixture
def ros(monkeypatch):
    class Pose(Message):
        def __init__(self, **kwargs):
            super().__init__(position=NS(x=0., y=0., z=0.),
                             orientation=NS(x=0., y=0., z=0., w=0.))
            self.__dict__.update(kwargs)

    class Collision(Message):
        ADD, REMOVE = 0, 1
        def __init__(self, **kwargs):
            super().__init__(header=NS(frame_id=''), **kwargs)

    class Position(Message):
        def __init__(self, **kwargs):
            super().__init__(header=NS(frame_id=''), **kwargs)

    class State(Message):
        def __init__(self):
            super().__init__(joint_state=None, attached_collision_objects=[])

    class Scene(Message):
        def __init__(self):
            super().__init__(is_diff=False, robot_state=State(),
                             world=NS(collision_objects=[]))

    class Goal:
        def __init__(self, **kwargs):
            self.request = NS()
            self.planning_options = NS()
            self.__dict__.update(kwargs)

    class Request:
        def __init__(self):
            self.components = NS(components=0)
            self.header = NS(frame_id='')

    service = type('Service', (), {'Request': Request})
    components = type('Components', (), dict(zip(
        ['ROBOT_STATE', 'ROBOT_STATE_ATTACHED_OBJECTS', 'WORLD_OBJECT_GEOMETRY',
         'ALLOWED_COLLISION_MATRIX', 'TRANSFORMS', 'OCTOMAP'], [1, 2, 4, 8, 16, 32])))
    module(monkeypatch, 'action_msgs.msg', GoalStatus=NS(
        STATUS_CANCELED=5, STATUS_SUCCEEDED=4, STATUS_ABORTED=6))
    module(monkeypatch, 'action_msgs.srv', CancelGoal=service)
    module(monkeypatch, 'geometry_msgs.msg', Pose=Pose)
    module(monkeypatch, 'moveit_msgs.action', ExecuteTrajectory=NS(Goal=Goal), MoveGroup=NS(Goal=Goal))
    module(monkeypatch, 'moveit_msgs.msg', AttachedCollisionObject=Message,
           BoundingVolume=Message, CollisionObject=Collision, Constraints=Message,
           OrientationConstraint=Position, PlanningScene=Scene,
           PlanningSceneComponents=components, PositionConstraint=Position, RobotState=State)
    module(monkeypatch, 'moveit_msgs.srv', ApplyPlanningScene=service,
           GetCartesianPath=service, GetPlanningScene=service, GetStateValidity=service)
    module(monkeypatch, 'sensor_msgs.msg', JointState=Message)
    module(monkeypatch, 'shape_msgs.msg', SolidPrimitive=type('Primitive', (Message,), {'BOX': 1, 'SPHERE': 2}))
    name = 'fr5_task_planner.moveit_adapter'
    monkeypatch.delitem(sys.modules, name, raising=False)
    adapter = importlib.import_module(name)

    points = [NS(positions=[0.] * 6, time_from_start=NS(sec=0, nanosec=0)),
              NS(positions=[0.1] * 6, time_from_start=NS(sec=1, nanosec=0))]
    native = NS(joint_trajectory=NS(joint_names=adapter.JOINTS, points=points))
    initial = NS(is_diff=False, world=NS(collision_objects=[]),
                 robot_state=State())
    calls = []
    response = NS(solution=native, fraction=1.0, error_code=NS(val=1))
    handle = NS(accepted=True, get_result_async=lambda: NS(
        result=NS(error_code=NS(val=1), planned_trajectory=native)))
    move = NS(wait_for_server=lambda **_: True,
              send_goal_async=lambda goal: (calls.append(('goal', goal)) or handle))
    def create_client(_type, path):
        def call(req):
            calls.append((path, copy.deepcopy(req)))
            if path == '/get_planning_scene':
                return NS(scene=copy.deepcopy(initial))
            if path == '/check_state_validity':
                return NS(contacts=[])
            if path == '/apply_planning_scene':
                return NS(success=True)
            return response
        return NS(wait_for_service=lambda **_: True, call_async=call)
    owner = NS(create_client=create_client, move=move)
    instance = adapter.MoveItAdapter(owner, lambda result, timeout: result)
    yield NS(adapter=adapter, instance=instance, calls=calls, response=response)
    sys.modules.pop(name, None)


def test_native_adapter_plans_and_restores_scene_without_execution(ros):
    a = ros.instance
    with a.planning_session():
        scene = a.scene('cube', [0.4, 0.1, 0.2])
        attached = a.attach(scene, 'cube', [0] * 6)
        assert not attached.world.collision_objects
        assert len(attached.robot_state.attached_collision_objects) == 2
        detached = a.detach(attached, 'cube', [0] * 6, [0.3, 0, 0.2])
        assert len(detached.world.collision_objects) == 1
        trajectory, end = a.plan_pose([0] * 6, scene, [0.4, 0.1, 0.2], [1.,0.,0.,0.], False)
        assert end == [0.1] * 6
        assert trajectory.native.joint_trajectory.points[-1].positions == end
        a.plan_pose([0] * 6, scene, [0.4, 0.1, 0.2], [1.,0.,0.,0.], True)
    goal = next(req for name, req in ros.calls if name == 'goal')
    assert goal.planning_options.plan_only
    request = next(req for name, req in ros.calls if name == '/compute_cartesian_path')
    assert request.avoid_collisions and request.max_step == .005
    assert request.waypoints[0].position.z == pytest.approx(.2 + ros.adapter.TCP_OFFSET)  # target z plus TCP offset
    assert a.saved_scene is None
    assert ros.calls[-1][1].scene.world.collision_objects == []


def test_partial_cartesian_path_fails_and_scene_is_restored(ros):
    ros.response.fraction = 0.5
    with pytest.raises(ValueError, match='Incomplete'):
        with ros.instance.planning_session():
            scene = ros.instance.scene('cube', [0,0,0])
            ros.instance.plan_pose([0]*6, scene, [0,0,0], [1,0,0,0], True)
    assert ros.instance.saved_scene is None
