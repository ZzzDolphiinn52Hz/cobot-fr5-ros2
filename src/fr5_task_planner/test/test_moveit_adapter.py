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
                             world=NS(collision_objects=[]),
                             allowed_collision_matrix=NS(entry_names=[], entry_values=[]))

    class Entry(Message):
        pass

    class Goal:
        def __init__(self, **kwargs):
            self.request = NS()
            self.planning_options = NS()
            self.__dict__.update(kwargs)

    class Request:
        def __init__(self):
            self.components = NS(components=0)
            self.header = NS(frame_id='')
            self.ik_request = NS(pose_stamped=NS(header=NS(frame_id=''), pose=None),
                                 timeout=NS(sec=0))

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
           BoundingVolume=Message, CollisionObject=Collision, Constraints=Message, JointConstraint=Message, AllowedCollisionEntry=Entry,
           OrientationConstraint=Position, PlanningScene=Scene,
           PlanningSceneComponents=components, PositionConstraint=Position, RobotState=State)
    module(monkeypatch, 'moveit_msgs.srv', ApplyPlanningScene=service,
           GetCartesianPath=service, GetPlanningScene=service, GetPositionIK=service,
           GetStateValidity=service)
    module(monkeypatch, 'sensor_msgs.msg', JointState=Message)
    module(monkeypatch, 'shape_msgs.msg', SolidPrimitive=type('Primitive', (Message,), {'BOX': 1, 'SPHERE': 2}))
    name = 'fr5_task_planner.moveit_adapter'
    monkeypatch.delitem(sys.modules, name, raising=False)
    adapter = importlib.import_module(name)

    points = [NS(positions=[0.] * 6, time_from_start=NS(sec=0, nanosec=0)),
              NS(positions=[0.1] * 6, time_from_start=NS(sec=1, nanosec=0))]
    native = NS(joint_trajectory=NS(joint_names=adapter.JOINTS, points=points))
    initial = NS(is_diff=False, world=NS(collision_objects=[]),
                 robot_state=State(), allowed_collision_matrix=NS(entry_names=[], entry_values=[]))
    calls = []
    response = NS(solution=native, fraction=1.0, error_code=NS(val=1))
    planned = []  # optional queue of OMPL results; default: always `native`
    def result():
        return NS(result=NS(error_code=NS(val=1), planned_trajectory=planned.pop(0) if planned else native))
    handle = NS(accepted=True, get_result_async=result)
    move = NS(wait_for_server=lambda **_: True,
              send_goal_async=lambda goal: (calls.append(('goal', copy.deepcopy(goal))) or handle))
    ik = NS(error_code=NS(val=1), solution=NS(joint_state=NS(
        name=list(adapter.JOINTS), position=[0.05] * 6)))
    def create_client(_type, path):
        def call(req):
            calls.append((path, copy.deepcopy(req)))
            if path == '/get_planning_scene':
                return NS(scene=copy.deepcopy(initial))
            if path == '/check_state_validity':
                return NS(contacts=[])
            if path == '/apply_planning_scene':
                return NS(success=True)
            if path == '/compute_ik':
                return ik
            return response
        return NS(wait_for_service=lambda **_: True, call_async=call)
    owner = NS(create_client=create_client, move=move)
    instance = adapter.MoveItAdapter(owner, lambda result, timeout: result)
    yield NS(adapter=adapter, instance=instance, calls=calls, response=response, planned=planned,
             ik=ik, native=native)
    sys.modules.pop(name, None)


def test_native_adapter_plans_and_restores_scene_without_execution(ros):
    a = ros.instance
    with a.planning_session():
        scene = a.scene('cube', [0.4, 0.1, 0.2])
        attached = a.attach(scene, 'cube', [0] * 6)
        assert [o.id for o in attached.world.collision_objects] == [ros.adapter.WORKBENCH_ID]  # cube moved to the tool
        assert len(attached.robot_state.attached_collision_objects) == 2
        detached = a.detach(attached, 'cube', [0] * 6, [0.3, 0, 0.2])
        assert len(detached.world.collision_objects) == 2  # workbench and the placed cube
        # Free-space stage: a complete straight line is used, OMPL is not called.
        trajectory, end = a.plan_pose([0] * 6, scene, [0.4, 0.1, 0.2], [1.,0.,0.,0.], False)
        assert end == [0.1] * 6
        assert trajectory.native.joint_trajectory.points[-1].positions == end
        assert not any(name == 'goal' for name, _ in ros.calls)
        a.plan_pose([0] * 6, scene, [0.4, 0.1, 0.2], [1.,0.,0.,0.], True)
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


def trajectory(ros, *waypoints):
    points = [NS(positions=list(p), time_from_start=NS(sec=i, nanosec=0)) for i, p in enumerate(waypoints)]
    return NS(joint_trajectory=NS(joint_names=ros.adapter.JOINTS, points=points))


def test_free_stage_falls_back_to_seeded_ompl_and_keeps_shortest_path(ros):
    ros.response.fraction = 0.4  # straight line blocked
    detour = trajectory(ros, [0.] * 6, [1.5] * 6, [0.05] * 6)
    direct = trajectory(ros, [0.] * 6, [0.05] * 6)
    ros.planned.extend([detour, direct] + [detour] * 8)
    with ros.instance.planning_session():
        scene = ros.instance.scene('cube', [0.4, 0.1, 0.2])
        stored, end = ros.instance.plan_pose([0] * 6, scene, [0.4, 0.1, 0.2], [1., 0., 0., 0.], False)
    goals = [req for name, req in ros.calls if name == 'goal']
    assert len(goals) == ros.adapter.OMPL_ATTEMPTS and all(g.planning_options.plan_only for g in goals)
    assert goals[0].request.allowed_planning_time == 5.0
    joints = goals[0].request.goal_constraints[0].joint_constraints  # IK seeded from the start state
    assert [j.joint_name for j in joints] == ros.adapter.JOINTS and [j.position for j in joints] == [0.05] * 6
    ik = next(req for name, req in ros.calls if name == '/compute_ik').ik_request
    assert ik.robot_state.joint_state.position == [0] * 6
    assert stored.native.joint_trajectory.points == direct.joint_trajectory.points and end == [0.05] * 6
    assert ros.adapter.joint_path_length(direct) < ros.adapter.joint_path_length(detour)


def test_free_stage_uses_pose_goal_when_ik_fails(ros):
    ros.response.fraction = 0.0
    ros.ik.error_code.val = -31
    with ros.instance.planning_session():
        scene = ros.instance.scene('cube', [0.4, 0.1, 0.2])
        ros.instance.plan_pose([0] * 6, scene, [0.4, 0.1, 0.2], [1., 0., 0., 0.], False)
    goal = next(req for name, req in ros.calls if name == 'goal')
    assert goal.request.goal_constraints[0].position_constraints


def test_workbench_top_face_size_and_cube_acm(ros, monkeypatch):
    a, mod = ros.instance, ros.adapter
    with a.planning_session():
        scene = a.scene('cube', [0.4, 0.1, 0.2])
        bench = next(o for o in scene.world.collision_objects if o.id == mod.WORKBENCH_ID)
        assert bench.header.frame_id == 'base_link' and bench.primitives[0].dimensions == [2.4, 2.4, 0.10]
        position = bench.primitive_poses[0].position
        assert (position.x, position.y) == (0.0, 0.0)
        assert position.z + 0.05 == pytest.approx(-0.010)  # top face at the default table height
        monkeypatch.setenv('FR5_TABLE_TOP_Z_M', '0.02')
        raised = next(o for o in a.scene('cube', [0.4, 0.1, 0.2]).world.collision_objects if o.id == mod.WORKBENCH_ID)
        assert raised.primitive_poses[0].position.z + 0.05 == pytest.approx(0.02)
        assert len([o for o in scene.world.collision_objects if o.id == mod.WORKBENCH_ID]) == 1
        matrix = a.attach(scene, 'cube', [0] * 6).allowed_collision_matrix
        i, j = (matrix.entry_names.index(n) for n in ('telekin_task_cube', mod.WORKBENCH_ID))
        assert matrix.entry_values[i].enabled[j] and matrix.entry_values[j].enabled[i]
        assert not matrix.entry_values[i].enabled[i]


def test_object_size_comes_from_env_and_defaults_to_the_old_cube(ros, monkeypatch):
    a = ros.instance
    def cube_dimensions():
        with a.planning_session():
            scene = a.scene('cube', [0.4, 0.1, 0.2])
        return next(o for o in scene.world.collision_objects if o.id == 'telekin_task_cube').primitives[0].dimensions
    assert cube_dimensions() == [0.04] * 3
    monkeypatch.setenv('FR5_OBJECT_SIZE_M', '0.015,0.030,0.010')
    assert cube_dimensions() == [0.015, 0.030, 0.010]
    monkeypatch.setenv('FR5_OBJECT_SIZE_M', '0.015,0.030')
    with pytest.raises(ValueError):
        cube_dimensions()


def test_home_stage_plans_a_joint_goal_and_skips_when_already_there(ros):
    home = [1.0631, -1.6889, 1.9839, -1.8239, -1.5018, 0.0]
    with ros.instance.planning_session():
        scene = ros.instance.scene('cube', [0.4, 0.1, 0.2])
        stored, end = ros.instance.plan_joints([0.0] * 6, scene, home)
        assert end == [0.1] * 6 and len(stored) == 2
        goal = next(req for name, req in ros.calls if name == 'goal')
        joints = goal.request.goal_constraints[0].joint_constraints
        assert [j.position for j in joints] == home and goal.planning_options.plan_only
        assert not any(name == '/compute_cartesian_path' for name, _ in ros.calls)
        count = len([1 for name, _ in ros.calls if name == 'goal'])
        stored, end = ros.instance.plan_joints(home, scene, home)
        assert stored == [] and end == home
        assert len([1 for name, _ in ros.calls if name == 'goal']) == count  # no OMPL call at home
