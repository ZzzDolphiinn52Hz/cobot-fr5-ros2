"""ROS adapter for the isolated GenericSystem task planner."""
import copy
import math
import threading
import time
from contextlib import contextmanager

from action_msgs.msg import GoalStatus
from action_msgs.srv import CancelGoal
from geometry_msgs.msg import Pose
from moveit_msgs.action import ExecuteTrajectory, MoveGroup
from moveit_msgs.msg import (AllowedCollisionEntry, AttachedCollisionObject, BoundingVolume, CollisionObject,
                             Constraints, JointConstraint, OrientationConstraint, PlanningScene,
                             PlanningSceneComponents, PositionConstraint, RobotState)
from moveit_msgs.srv import (ApplyPlanningScene, GetCartesianPath, GetPlanningScene,
                             GetPositionIK, GetStateValidity)
from sensor_msgs.msg import JointState
from shape_msgs.msg import SolidPrimitive

from .planner import object_size_m, table_top_z_m

JOINTS = [f'j{i}' for i in range(1, 7)]
TIP = 'wrist3_link'
TCP_OFFSET = 0.26  # wrist3_link to real pointer/gripper tip along tool +Z (m)
TOOL_ID = 'telekin_simulated_gripper'
WORKBENCH_ID = 'workbench'
WORKBENCH_SIZE = (2.4, 2.4, 0.10)  # x, y, thickness (m); base_link bottom is at z=0, above the top face
OMPL_ATTEMPTS = 10  # free-space stages: independent RRTConnect plans, shortest joint path kept
HOME_TOLERANCE_RAD = 0.02  # already at the joint goal: nothing to move
OMPL_BUDGET_S = 10.0  # wall-clock bound for all attempts of one stage


class StoredTrajectory(list):
    """JSON preview plus the exact native trajectory retained for execution."""
    def __init__(self, native):
        super().__init__([
            {'time_from_start_sec': p.time_from_start.sec + p.time_from_start.nanosec / 1e9,
             'positions_rad': list(p.positions)} for p in native.joint_trajectory.points
        ])
        self.native = copy.deepcopy(native)


def robot_state(values):
    state = RobotState()
    state.joint_state = JointState(name=JOINTS, position=list(values))
    return state


def joint_path_length(native):
    """Sum of joint-space distances between consecutive trajectory points (rad)."""
    points = [p.positions for p in native.joint_trajectory.points]
    return sum(math.sqrt(sum((b - a) ** 2 for a, b in zip(p, q))) for p, q in zip(points, points[1:]))


def allow_collision(scene, first, second):
    """Allow one pair in the scene's collision matrix, adding rows for unknown names."""
    matrix = scene.allowed_collision_matrix
    for name in (first, second):
        if name not in matrix.entry_names:
            for row in matrix.entry_values:
                row.enabled.append(False)
            matrix.entry_names.append(name)
            matrix.entry_values.append(AllowedCollisionEntry(enabled=[False] * len(matrix.entry_names)))
    a, b = matrix.entry_names.index(first), matrix.entry_names.index(second)
    matrix.entry_values[a].enabled[b] = matrix.entry_values[b].enabled[a] = True


def box(ident, frame, xyz, dimensions):
    obj = CollisionObject(id=ident)
    obj.header.frame_id = frame
    pose = Pose()
    pose.position.x, pose.position.y, pose.position.z = xyz
    pose.orientation.w = 1.0
    obj.primitives = [SolidPrimitive(type=SolidPrimitive.BOX, dimensions=dimensions)]
    obj.primitive_poses = [pose]
    obj.operation = CollisionObject.ADD
    return obj


class MoveItAdapter:
    def __init__(self, owner, wait):
        self.owner = owner
        self.wait = wait
        self.services = {
            'validity': owner.create_client(GetStateValidity, '/check_state_validity'),
            'scene': owner.create_client(GetPlanningScene, '/get_planning_scene'),
            'apply': owner.create_client(ApplyPlanningScene, '/apply_planning_scene'),
            'cartesian': owner.create_client(GetCartesianPath, '/compute_cartesian_path'),
            'ik': owner.create_client(GetPositionIK, '/compute_ik'),
        }
        self.saved_scene = None
        self.poisoned = False
        self.current_scene = None
        self.object_id = None
        self.cancel_event = threading.Event()
        self.handle = None
        self.handle_lock = threading.Lock()

    def service(self, name, request):
        client = self.services[name]
        if not client.wait_for_service(timeout_sec=3):
            raise RuntimeError(f'MoveIt service unavailable: {name}')
        return self.wait(client.call_async(request), 20)

    def apply(self, scene):
        # MoveIt can retain an object in world and attached state across updates.
        # Remove only this task's geometry before installing the intended snapshot.
        if self.object_id:
            cleanup = PlanningScene()
            cleanup.is_diff = True
            cleanup.robot_state.is_diff = True
            query = GetPlanningScene.Request()
            query.components.components = 4 | 16
            existing = self.service('scene', query).scene
            for obj in existing.world.collision_objects:
                if obj.id in (self.object_id, TOOL_ID):
                    cleanup.world.collision_objects.append(
                        CollisionObject(id=obj.id, operation=CollisionObject.REMOVE))
            for attached in existing.robot_state.attached_collision_objects:
                if attached.object.id in (self.object_id, TOOL_ID):
                    cleanup.robot_state.attached_collision_objects.append(
                        AttachedCollisionObject(link_name=TIP, object=CollisionObject(
                            id=attached.object.id, operation=CollisionObject.REMOVE)))
            if cleanup.world.collision_objects or cleanup.robot_state.attached_collision_objects:
                request = ApplyPlanningScene.Request()
                request.scene = cleanup
                if not self.service('apply', request).success:
                    raise RuntimeError('Planning scene geometry cleanup rejected')
        request = ApplyPlanningScene.Request()
        request.scene = scene
        if not self.service('apply', request).success:
            raise RuntimeError('Planning scene update rejected')
        attached_ids = {a.object.id for a in scene.robot_state.attached_collision_objects}
        if attached_ids:
            query = GetPlanningScene.Request()
            query.components.components = 16
            actual = self.service('scene', query).scene
            remove = PlanningScene()
            remove.is_diff = True
            remove.robot_state.is_diff = True
            remove.world.collision_objects = [
                CollisionObject(id=o.id, operation=CollisionObject.REMOVE)
                for o in actual.world.collision_objects if o.id in attached_ids]
            if remove.world.collision_objects:
                request = ApplyPlanningScene.Request()
                request.scene = remove
                if not self.service('apply', request).success:
                    remaining = self.service('scene', query).scene.world.collision_objects
                    if any(o.id in attached_ids for o in remaining):
                        raise RuntimeError('Attached object remained in world')


    @contextmanager
    def planning_session(self):
        request = GetPlanningScene.Request()
        request.components.components = 1023  # All Humble PlanningSceneComponents flags.
        self.saved_scene = copy.deepcopy(self.service('scene', request).scene)
        try:
            yield
        finally:
            restored = copy.deepcopy(self.saved_scene)
            restored.is_diff = False
            # A full scene message replaces the hypothetical world/attachments.
            try:
                self.apply(restored)
            except Exception:
                self.poisoned = True
                raise
            self.saved_scene = None

    def scene(self, object_id, pick):
        self.object_id = 'telekin_task_' + object_id
        scene = copy.deepcopy(self.saved_scene)
        scene.is_diff = False
        scene.world.collision_objects = [
            obj for obj in scene.world.collision_objects if obj.id not in (self.object_id, WORKBENCH_ID)]
        scene.world.collision_objects.append(box(self.object_id, 'base_link', pick, object_size_m()))
        # Static table: top face at table_top_z_m, so the box centre is half its thickness lower.
        scene.world.collision_objects.append(box(
            WORKBENCH_ID, 'base_link', [0.0, 0.0, table_top_z_m() - WORKBENCH_SIZE[2] / 2], list(WORKBENCH_SIZE)))
        tool = AttachedCollisionObject(link_name=TIP, touch_links=[TIP])
        tool.object = box(TOOL_ID, TIP, [0.0, 0.0, 0.10], [0.06, 0.06, 0.06])
        scene.robot_state.attached_collision_objects = [
            obj for obj in scene.robot_state.attached_collision_objects if obj.object.id != TOOL_ID]
        scene.robot_state.attached_collision_objects.append(tool)
        return scene

    def attach(self, scene, object_id, state):
        result = copy.deepcopy(scene)
        result.world.collision_objects = [
            obj for obj in result.world.collision_objects if obj.id != self.object_id]
        attached = AttachedCollisionObject(link_name=TIP, touch_links=[TIP])
        # Grasp target is the cube centre, at the simulated TCP on tool +Z.
        attached.object = box(self.object_id, TIP, [0.0, 0.0, TCP_OFFSET], object_size_m())
        result.robot_state.attached_collision_objects.append(attached)
        # The grasped cube is centred on the tip, which may sit just above the table top.
        allow_collision(result, self.object_id, WORKBENCH_ID)
        return result

    def detach(self, scene, object_id, state, place):
        result = copy.deepcopy(scene)
        result.robot_state.attached_collision_objects = [
            obj for obj in result.robot_state.attached_collision_objects if obj.object.id != self.object_id]
        result.world.collision_objects.append(box(self.object_id, 'base_link', place, object_size_m()))
        return result

    def log(self, text):
        logger = getattr(self.owner, 'get_logger', None)
        if logger:
            logger().info(text)

    def cartesian_path(self, local, pose):
        request = GetCartesianPath.Request()
        request.header.frame_id = 'base_link'
        request.start_state = copy.deepcopy(local.robot_state)
        request.group_name = 'fairino5_v6_group'
        request.link_name = TIP
        request.waypoints = [pose]
        request.max_step = 0.005
        request.jump_threshold = 1.5
        request.avoid_collisions = True
        if hasattr(request, 'max_velocity_scaling_factor'):
            request.max_velocity_scaling_factor = 0.1
            request.max_acceleration_scaling_factor = 0.1
        return request, self.service('cartesian', request)

    def seeded_ik(self, local, pose):
        """IK seeded with the stage start state, so the goal stays on the same elbow/wrist branch."""
        request = GetPositionIK.Request()
        ik = request.ik_request
        ik.group_name, ik.ik_link_name = 'fairino5_v6_group', TIP
        ik.pose_stamped.header.frame_id = 'base_link'
        ik.pose_stamped.pose = pose
        ik.robot_state = copy.deepcopy(local.robot_state)
        ik.avoid_collisions = True
        ik.timeout.sec = 1
        response = self.service('ik', request)
        if response.error_code.val != 1:
            return None
        named = dict(zip(response.solution.joint_state.name, response.solution.joint_state.position))
        values = [named.get(j) for j in JOINTS]
        if any(v is None or not math.isfinite(v) for v in values):
            return None
        return values

    def ompl_goal(self, local, pose, seed):
        goal = MoveGroup.Goal()
        goal.request.group_name = 'fairino5_v6_group'
        goal.request.pipeline_id = 'ompl'
        goal.request.start_state = copy.deepcopy(local.robot_state)
        goal.request.allowed_planning_time = 5.0
        goal.request.num_planning_attempts = 1
        goal.request.max_velocity_scaling_factor = 0.1
        goal.request.max_acceleration_scaling_factor = 0.1
        if seed is not None:
            goal.request.goal_constraints = [Constraints(joint_constraints=[
                JointConstraint(joint_name=j, position=v, tolerance_above=0.001,
                                tolerance_below=0.001, weight=1.0) for j, v in zip(JOINTS, seed)])]
        else:
            position = PositionConstraint(link_name=TIP, weight=1.0)
            position.header.frame_id = 'base_link'
            position.constraint_region = BoundingVolume(
                primitives=[SolidPrimitive(type=SolidPrimitive.SPHERE, dimensions=[0.002])],
                primitive_poses=[pose])
            rotation = OrientationConstraint(link_name=TIP, orientation=pose.orientation,
                                             absolute_x_axis_tolerance=0.01,
                                             absolute_y_axis_tolerance=0.01,
                                             absolute_z_axis_tolerance=0.01, weight=1.0)
            rotation.header.frame_id = 'base_link'
            goal.request.goal_constraints = [Constraints(
                position_constraints=[position], orientation_constraints=[rotation])]
        goal.planning_options.plan_only = True
        return goal

    def plan_ompl(self, goal):
        if not self.owner.move.wait_for_server(timeout_sec=3):
            raise RuntimeError('MoveGroup unavailable')
        handle = self.wait(self.owner.move.send_goal_async(goal), 5)
        if not handle.accepted:
            raise ValueError('Pose goal rejected')
        try:
            response = self.wait(handle.get_result_async(), 15)
        except TimeoutError:
            handle.cancel_goal_async()
            raise
        if response.result.error_code.val != 1:
            return None
        return response.result.planned_trajectory

    def plan_pose(self, state, scene, target, orientation, cartesian):
        local = copy.deepcopy(scene)
        local.robot_state.joint_state = robot_state(state).joint_state
        self.apply(local)
        pose = Pose()
        # Fixed top-down quaternion rotates tool +Z onto base -Z.
        pose.position.x, pose.position.y, pose.position.z = target
        pose.position.z += TCP_OFFSET
        pose.orientation.x, pose.orientation.y, pose.orientation.z, pose.orientation.w = orientation
        if cartesian:
            request, response = self.cartesian_path(local, pose)
            if response.error_code.val != 1 or response.fraction < 0.999:
                check = GetStateValidity.Request()
                check.robot_state = request.start_state
                check.group_name = request.group_name
                validity = self.service('validity', check)
                contacts = [(c.contact_body_1, c.contact_body_2) for c in validity.contacts]
                raise ValueError(f'Incomplete Cartesian path: {response.fraction}; start contacts: {contacts}')
            native = response.solution
            self.log(f'plan cartesian: joint path {joint_path_length(native):.3f} rad')
        else:
            # Free-space stage: pre_grasp before the object is attached, transfer after.
            stage = 'transfer' if any(a.object.id == self.object_id
                                      for a in local.robot_state.attached_collision_objects) else 'pre_grasp'
            _, response = self.cartesian_path(local, pose)
            if response.error_code.val == 1 and response.fraction >= 0.999:
                native = response.solution
                self.log(f'plan {stage}: straight-line Cartesian path accepted, '
                         f'joint path {joint_path_length(native):.3f} rad')
            else:
                seed = self.seeded_ik(local, pose)
                goal = self.ompl_goal(local, pose, seed)
                native, found, tries = self.best_ompl(goal)
                self.log(f'plan {stage}: Cartesian fraction {response.fraction:.3f}; OMPL goal '
                         f'{"seeded IK joints" if seed is not None else "pose constraint (IK failed)"}; '
                         f'{len(found)}/{tries} attempts ok; joint path first plan {found[0]:.3f} rad '
                         f'-> shortest {min(found):.3f} rad')
        return self.finish(state, native)

    def best_ompl(self, goal):
        """Run OMPL up to OMPL_ATTEMPTS times within OMPL_BUDGET_S and keep the shortest joint path."""
        lengths, native, deadline = [], None, time.monotonic() + OMPL_BUDGET_S
        while len(lengths) < OMPL_ATTEMPTS and time.monotonic() < deadline:
            # The first attempt keeps the old 5 s budget; later ones share what is left.
            goal.request.allowed_planning_time = 5.0 if not lengths else max(
                0.5, min(5.0, deadline - time.monotonic()))
            candidate = self.plan_ompl(goal)
            if candidate is None:
                lengths.append(None)
                continue
            length = joint_path_length(candidate)
            lengths.append(length)
            if native is None or length < joint_path_length(native):
                native = candidate
        if native is None:
            raise ValueError('Pose planning failed')
        return native, [v for v in lengths if v is not None], len(lengths)

    def plan_joints(self, state, scene, joints):
        """Free-space move to a joint goal (the home stage)."""
        if max(abs(a - b) for a, b in zip(state, joints)) < HOME_TOLERANCE_RAD:
            self.log('plan home: already at the home pose, no motion')
            return [], list(state)
        local = copy.deepcopy(scene)
        local.robot_state.joint_state = robot_state(state).joint_state
        self.apply(local)
        goal = self.ompl_goal(local, None, list(joints))
        native, found, tries = self.best_ompl(goal)
        self.log(f'plan home: {len(found)}/{tries} attempts ok; joint path first plan {found[0]:.3f} rad '
                 f'-> shortest {min(found):.3f} rad')
        return self.finish(state, native)

    def finish(self, state, native):
        points = native.joint_trajectory.points
        if (list(native.joint_trajectory.joint_names) != JOINTS or not points
                or any(len(p.positions) != 6 or not all(math.isfinite(v) for v in p.positions)
                       for p in points)):
            raise ValueError('Invalid trajectory joints')
        if any(abs(a-b) > 0.02 for a, b in zip(state, points[0].positions)):
            raise ValueError('Trajectory start differs from stage state')
        # Cartesian service timing must be provided and strictly increasing.
        times = [p.time_from_start.sec + p.time_from_start.nanosec / 1e9 for p in points]
        if len(points) < 2 or times[0] < 0 or any(b <= a for a, b in zip(times, times[1:])):
            raise ValueError('MoveIt returned an untimed trajectory')
        return StoredTrajectory(native), list(points[-1].positions)

    def execution_adapter(self):
        return MoveItAdapter(self.owner, self.wait)

    def add_object(self, object_id, pick):
        with self.planning_session():
            self.current_scene = self.scene(object_id, pick)
        self.apply(self.current_scene)

    def attach_object(self, object_id):
        self.current_scene = self.attach(self.current_scene, object_id, None)
        self.apply(self.current_scene)
        registry = getattr(self.owner, 'simulated_objects', None)
        if registry and object_id in registry.objects:
            with self.owner.lock:
                registry.attach(object_id)

    def detach_object(self, object_id, place):
        self.current_scene = self.detach(self.current_scene, object_id, None, place)
        self.apply(self.current_scene)
        registry = getattr(self.owner, 'simulated_objects', None)
        if registry and object_id in registry.objects:
            with self.owner.lock:
                registry.place(object_id, place)

    def execute_trajectory(self, trajectory):
        if self.cancel_event.is_set():
            return 'cancelled'
        with self.owner.lock:
            current = self.owner.fresh_positions()
        if any(abs(a-b) > 0.02 for a, b in zip(current, trajectory[0]['positions_rad'])):
            raise ValueError('Stage start state changed')
        native = trajectory.native
        if not self.owner.execute.wait_for_server(timeout_sec=3):
            raise RuntimeError('ExecuteTrajectory unavailable')
        handle = self.wait(self.owner.execute.send_goal_async(
            ExecuteTrajectory.Goal(trajectory=native)), 5)
        if not handle.accepted:
            return 'failed'
        with self.handle_lock:
            self.handle = handle
            if self.cancel_event.is_set():
                self._cancel_handle()
        duration = trajectory[-1]['time_from_start_sec']
        result = self.wait(handle.get_result_async(), duration + 20)
        with self.handle_lock:
            self.handle = None
        if result.status == GoalStatus.STATUS_CANCELED:
            return 'cancelled'
        if result.status == GoalStatus.STATUS_SUCCEEDED and result.result.error_code.val == 1:
            return 'succeeded'
        if self.cancel_event.is_set() and result.status == GoalStatus.STATUS_ABORTED:
            return 'cancelled'
        return 'failed'

    def _cancel_handle(self):
        self.handle.cancel_goal_async()
        response = self.wait(self.owner.controller_cancel.call_async(CancelGoal.Request()), 5)
        if not response.goals_canceling:
            raise RuntimeError('Controller cancellation not acknowledged')

    def cancel(self):
        self.cancel_event.set()
        with self.handle_lock:
            if self.handle:
                self._cancel_handle()
