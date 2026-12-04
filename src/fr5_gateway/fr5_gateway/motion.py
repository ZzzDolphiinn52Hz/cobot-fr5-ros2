"""Isolated GenericSystem planning and execution, owned by a single ROS node."""
import json
import math
import os
import socketserver
import threading
import traceback
import time
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import rclpy
from action_msgs.msg import GoalStatus
from action_msgs.srv import CancelGoal
from fr5_motion_bringup.preflight import require_isolated_network
from moveit_msgs.action import ExecuteTrajectory, MoveGroup
from moveit_msgs.msg import Constraints, JointConstraint, MoveItErrorCodes
from rclpy.action import ActionClient
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import JointState

from .telemetry import JOINTS, MAX_AGE_NS, ordered_positions
from fr5_task_planner.manager import TaskError

PLAN_LIFETIME = 60.0
START_TOLERANCE = 0.02
ACTIVE = {'accepted', 'executing', 'cancel_requested', 'unknown'}


class RequestError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def wait_future(future, timeout):
    event = threading.Event()
    future.add_done_callback(lambda _: event.set())
    if not event.wait(timeout):
        raise TimeoutError('ROS action request timed out')
    return future.result()


class Motion(Node):
    def __init__(self):
        super().__init__('fr5_gateway_motion')
        self.lock = threading.RLock()
        self.plan_lock = threading.Lock()
        self.positions = None
        self.stamp = 0
        self.received = 0
        self.session = str(uuid4())
        self.plans = {}
        self.executions = {}
        self.requests = {}
        self.active_id = None
        self.move = ActionClient(self, MoveGroup, '/move_action')
        self.execute = ActionClient(self, ExecuteTrajectory, '/execute_trajectory')
        self.controller_cancel = self.create_client(CancelGoal, '/fairino5_controller/follow_joint_trajectory/_action/cancel_goal')
        from fr5_task_planner.manager import TaskManager
        from fr5_task_planner.moveit_adapter import MoveItAdapter
        from fr5_task_planner.simulated_objects import SimulatedObjects
        from moveit_msgs.srv import GetPositionFK
        self.simulated_objects = SimulatedObjects() if os.environ.get('FR5_SIMULATED_VISION') == '1' else None
        self.sim_scene_ready = False
        self.fk_pending = False
        self.sim_fk = self.create_client(GetPositionFK, '/compute_fk')
        self.tasks = TaskManager(self, MoveItAdapter(self, wait_future))
        self.create_timer(0.1, self.simulated_feedback)
        self.create_subscription(JointState, '/joint_states', self.receive, qos_profile_sensor_data)

    def receive(self, message):
        try:
            values = ordered_positions(message.name, message.position)
        except (KeyError, ValueError):
            return
        stamp = message.header.stamp.sec * 10**9 + message.header.stamp.nanosec
        with self.lock:
            if self.stamp < stamp <= time.time_ns():
                self.positions = values
                self.stamp = stamp
                self.received = time.monotonic_ns()
                if self.simulated_objects and not any(o['state'] == 'attached' for o in self.simulated_objects.objects.values()):
                    self.simulated_objects.heartbeat(stamp)

    def simulated_snapshot(self):
        if self.simulated_objects is None:
            raise RequestError(409, 'Simulated vision is disabled')
        if not self.sim_scene_ready:
            with self.plan_lock:
                with self.lock:
                    if self.active_id:
                        raise RequestError(409, 'Motion busy during simulated scene initialization')
                    self.fresh_positions()
                    self.active_id = 'simulated-scene-initialization'
                try:
                    from moveit_msgs.msg import PlanningScene
                    from fr5_task_planner.moveit_adapter import box
                    from moveit_msgs.srv import ApplyPlanningScene
                    scene = PlanningScene()
                    scene.is_diff = True
                    scene.robot_state.is_diff = True
                    for obj in self.simulated_objects.objects.values():
                        scene.world.collision_objects.append(box(
                            'telekin_task_' + obj['object_id'], 'base_link',
                            obj['position_m'], obj['dimensions_m']))
                    request = ApplyPlanningScene.Request()
                    request.scene = scene
                    if not self.tasks.adapter.service('apply', request).success:
                        raise RuntimeError('Simulated scene initialization failed')
                    self.sim_scene_ready = True
                finally:
                    with self.lock:
                        self.active_id = None
        with self.lock:
            return self.simulated_objects.snapshot()

    def simulated_feedback(self):
        if self.simulated_objects is None:
            return
        with self.lock:
            attached = [o for o in self.simulated_objects.objects.values() if o['state'] == 'attached']
            if not attached or self.fk_pending or not self.sim_fk.service_is_ready():
                return
            try:
                positions = self.fresh_positions()
            except RequestError:
                return
            object_id, revision = attached[0]['object_id'], attached[0]['revision']
            stamp = self.stamp
            self.fk_pending = True
        from moveit_msgs.srv import GetPositionFK
        from fr5_task_planner.moveit_adapter import robot_state, TIP
        request = GetPositionFK.Request()
        request.header.frame_id = 'base_link'
        request.fk_link_names = [TIP]
        request.robot_state = robot_state(positions)
        future = self.sim_fk.call_async(request)

        def completed(result):
            try:
                response = result.result()
                if response.error_code.val == 1 and response.pose_stamped:
                    from fr5_task_planner.moveit_adapter import TCP_OFFSET
                    pose = response.pose_stamped[0].pose
                    q, p = pose.orientation, pose.position
                    xyz = [p.x + TCP_OFFSET * 2*(q.x*q.z+q.y*q.w),
                           p.y + TCP_OFFSET * 2*(q.y*q.z-q.x*q.w),
                           p.z + TCP_OFFSET * (1-2*(q.x*q.x+q.y*q.y))]
                    with self.lock:
                        self.simulated_objects.move_attached(object_id, xyz, [q.x,q.y,q.z,q.w], revision)
                        self.simulated_objects.heartbeat(stamp)
            except Exception as error:
                self.get_logger().warning(f'Simulated object FK unavailable: {error}')
            finally:
                self.fk_pending = False
        future.add_done_callback(completed)

    def fresh_positions(self):
        if (self.positions is None or time.time_ns() - self.stamp >= MAX_AGE_NS
                or time.monotonic_ns() - self.received >= MAX_AGE_NS):
            raise RequestError(409, 'Joint feedback is stale')
        return list(self.positions)

    def plan(self, data):
        values = data.get('joint_positions_rad')
        scale = data.get('velocity_scaling')
        if (not isinstance(values, list) or len(values) != 6
                or not all(type(v) in (float, int) and math.isfinite(v) for v in values)
                or type(scale) not in (float, int) or not math.isfinite(scale)
                or not 0 < scale <= 1):
            raise RequestError(422, 'Expected six finite joint positions and velocity scaling in (0, 1]')
        with self.plan_lock:
            with self.lock:
                if self.active_id:
                    raise RequestError(409, 'Another operation owns motion')
                start = self.fresh_positions()
            goal = MoveGroup.Goal()
            goal.request.group_name = 'fairino5_v6_group'
            goal.request.pipeline_id = 'ompl'
            goal.request.allowed_planning_time = 5.0
            goal.request.num_planning_attempts = 1
            goal.request.max_velocity_scaling_factor = float(scale)
            goal.request.max_acceleration_scaling_factor = float(scale)
            goal.request.goal_constraints = [Constraints(joint_constraints=[
                JointConstraint(joint_name=name, position=float(value),
                                tolerance_above=0.005, tolerance_below=0.005, weight=1.0)
                for name, value in zip(JOINTS, values)
            ])]
            goal.planning_options.plan_only = True
            if not self.move.wait_for_server(timeout_sec=3):
                raise RequestError(503, 'MoveGroup unavailable')
            handle = wait_future(self.move.send_goal_async(goal), 5)
            if not handle.accepted:
                raise RequestError(422, 'Planning goal rejected')
            try:
                result = wait_future(handle.get_result_async(), 15)
            except TimeoutError:
                handle.cancel_goal_async()
                raise
            if result.result.error_code.val != MoveItErrorCodes.SUCCESS:
                raise RequestError(422, f'Planning failed: {result.result.error_code.val}')
            trajectory = result.result.planned_trajectory
            joint = trajectory.joint_trajectory
            if list(joint.joint_names) != list(JOINTS) or not joint.points:
                raise RequestError(503, 'Planner returned an invalid trajectory')
            planned_start = list(joint.points[0].positions)
            if (len(planned_start) != len(JOINTS)
                    or any(not math.isfinite(value) for value in planned_start)
                    or any(abs(a-b) > START_TOLERANCE for a, b in zip(start, planned_start))):
                raise RequestError(409, 'Planner start state does not match fresh feedback')
            plan_id = str(uuid4())
            expires = datetime.now(timezone.utc) + timedelta(seconds=PLAN_LIFETIME)
            with self.lock:
                current = self.fresh_positions()
                if any(abs(a-b) > START_TOLERANCE for a, b in zip(start, current)):
                    raise RequestError(409, 'Joint state changed during planning')
                self.plans[plan_id] = {'trajectory': trajectory, 'start': planned_start,
                                       'deadline': time.monotonic() + PLAN_LIFETIME}
            return {'plan_id': plan_id, 'session_id': self.session, 'status': 'planned',
                    'joint_names': list(JOINTS),
                    'trajectory': [{'time_from_start_sec': p.time_from_start.sec + p.time_from_start.nanosec / 1e9,
                                    'positions_rad': list(p.positions)} for p in joint.points],
                    'expires_at': expires.isoformat().replace('+00:00', 'Z')}

    @staticmethod
    def public(record):
        return {key: record[key] for key in ('execution_id', 'plan_id', 'status', 'error')}

    def start(self, data):
        plan_id, request_id = data.get('plan_id'), data.get('request_id')
        try:
            request_id = str(UUID(request_id))
            plan_id = str(UUID(plan_id))
        except (TypeError, ValueError, AttributeError):
            raise RequestError(422, 'plan_id and request_id must be UUIDs')
        with self.lock:
            if hasattr(self, 'tasks') and request_id in self.tasks.requests:
                raise RequestError(409, 'request_id already used by a task execution')
            if request_id in self.requests:
                old = self.executions[self.requests[request_id]]
                if old['plan_id'] != plan_id:
                    raise RequestError(409, 'request_id already used with another plan')
                return self.public(old)
            if self.active_id:
                raise RequestError(409, 'Another execution is active or has unknown outcome')
            plan = self.plans.get(plan_id)
            if not plan:
                raise RequestError(404, 'Plan not found in this session')
            if time.monotonic() >= plan['deadline']:
                raise RequestError(409, 'Plan expired')
            current = self.fresh_positions()
            if any(abs(a-b) > START_TOLERANCE for a, b in zip(plan['start'], current)):
                raise RequestError(409, 'Start state changed')
            if not self.execute.server_is_ready():
                raise RequestError(503, 'ExecuteTrajectory unavailable')
            execution_id = str(uuid4())
            record = {'execution_id': execution_id, 'plan_id': plan_id,
                      'status': 'accepted', 'error': None, 'handle': None, 'controller_cancelled': False}
            self.executions[execution_id] = record
            self.requests[request_id] = execution_id
            self.active_id = execution_id
            goal = ExecuteTrajectory.Goal(trajectory=plan['trajectory'])
            try:
                future = self.execute.send_goal_async(goal)
                future.add_done_callback(lambda f: self.goal_response(execution_id, f))
                last = plan['trajectory'].joint_trajectory.points[-1].time_from_start
                duration = last.sec + last.nanosec / 1e9
                watchdog = threading.Timer(duration + 20, self.mark_unknown,
                                           args=(execution_id, 'Execution result timed out'))
                watchdog.daemon = True
                watchdog.start()
            except Exception as error:
                record.update(status='unknown', error=str(error))
            return self.public(record)

    def mark_unknown(self, execution_id, reason):
        with self.lock:
            record = self.executions[execution_id]
            if record['status'] in {'accepted', 'executing', 'cancel_requested'}:
                record.update(status='unknown', error=reason)

    def goal_response(self, execution_id, future):
        try:
            handle = future.result()
            with self.lock:
                record = self.executions[execution_id]
                if not handle.accepted:
                    record.update(status='failed', error='Execution goal rejected')
                    self.active_id = None
                    return
                record['handle'] = handle
                cancel_pending = record['status'] == 'cancel_requested'
                if not cancel_pending:
                    record['status'] = 'executing'
                handle.get_result_async().add_done_callback(lambda f: self.execution_result(execution_id, f))
                if cancel_pending:
                    self.send_cancel(record)
        except Exception as error:
            with self.lock:
                self.executions[execution_id].update(status='unknown', error=str(error))

    def execution_result(self, execution_id, future):
        with self.lock:
            record = self.executions[execution_id]
            try:
                result = future.result()
                if result.status == GoalStatus.STATUS_CANCELED or (record['controller_cancelled'] and result.status == GoalStatus.STATUS_ABORTED):
                    record.update(status='cancelled', error=None)
                elif result.status == GoalStatus.STATUS_SUCCEEDED and result.result.error_code.val == MoveItErrorCodes.SUCCESS:
                    record.update(status='succeeded', error=None)
                else:
                    record.update(status='failed', error=f'Action status {result.status}, MoveIt code {result.result.error_code.val}')
                self.active_id = None
            except Exception as error:
                record.update(status='unknown', error=str(error))

    def send_cancel(self, record):
        # The isolated controller is owned exclusively by this executor.
        record['handle'].cancel_goal_async()
        if not self.controller_cancel.service_is_ready():
            record.update(status='unknown', error='Controller cancellation service unavailable')
            return
        future = self.controller_cancel.call_async(CancelGoal.Request())
        future.add_done_callback(lambda f: self.cancel_response(record['execution_id'], f))

    def cancel_response(self, execution_id, future):
        with self.lock:
            record = self.executions[execution_id]
            try:
                if future.result().goals_canceling:
                    record['controller_cancelled'] = True
                elif record['status'] == 'cancel_requested':
                    record.update(status='unknown', error='Controller cancellation not acknowledged')
            except Exception as error:
                record.update(status='unknown', error=str(error))

    def get(self, execution_id):
        with self.lock:
            record = self.executions.get(execution_id)
            if not record:
                raise RequestError(404, 'Execution not found')
            return self.public(record)

    def cancel(self, execution_id):
        with self.lock:
            record = self.executions.get(execution_id)
            if not record:
                raise RequestError(404, 'Execution not found')
            if record['status'] in {'accepted', 'executing'}:
                record['status'] = 'cancel_requested'
                watchdog = threading.Timer(10, self.mark_unknown,
                                           args=(execution_id, 'Cancellation result timed out'))
                watchdog.daemon = True
                watchdog.start()
                if record['handle']:
                    self.send_cancel(record)
            return self.public(record)


class IPC(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True

    def __init__(self, path, node):
        self.node = node
        super().__init__(path, Handler)


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(150)
        try:
            data = json.loads(self.rfile.readline(65537))
            method = data['method']
            if method == 'simulated_objects':
                result = self.server.node.simulated_snapshot()
            elif method == 'task_plan':
                if 'pick_position_m' not in data['body']:
                    self.server.node.simulated_snapshot()
                result = self.server.node.tasks.plan(data['body'])
            elif method == 'task_execute':
                result = self.server.node.tasks.start(data['body'])
            elif method == 'task_get':
                result = self.server.node.tasks.get(data['id'])
            elif method == 'task_cancel':
                result = self.server.node.tasks.cancel(data['id'])
            elif method == 'plan':
                result = self.server.node.plan(data['body'])
            elif method == 'execute':
                result = self.server.node.start(data['body'])
            elif method == 'get':
                result = self.server.node.get(data['id'])
            elif method == 'cancel':
                result = self.server.node.cancel(data['id'])
            else:
                raise RequestError(404, 'Unknown operation')
            response = {'status': 200, 'data': result}
        except (RequestError, TaskError) as error:
            response = {'status': error.status, 'error': str(error)}
        except ValueError as error:
            response = {'status': 422, 'error': str(error)}
        except Exception:
            self.server.node.get_logger().error(traceback.format_exc())
            response = {'status': 503, 'error': 'Motion backend unavailable or request timed out'}
        self.wfile.write((json.dumps(response, allow_nan=False) + '\n').encode())


def main():
    require_isolated_network()
    path = os.environ['FR5_MOTION_SOCKET']
    if os.path.lexists(path):
        raise RuntimeError('Motion socket already exists')
    rclpy.init()
    node = Motion()
    executor = MultiThreadedExecutor(num_threads=3)
    executor.add_node(node)
    server = IPC(path, node)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        executor.spin()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        server.server_close()
        os.unlink(path)
        executor.shutdown()
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
