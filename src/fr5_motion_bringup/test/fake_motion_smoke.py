"""Live integration checks. Run only inside the same isolated R2 namespace."""
import argparse
import json
import statistics
import time

import rclpy
from action_msgs.msg import GoalStatus
from control_msgs.action import FollowJointTrajectory
from controller_manager_msgs.srv import (ListControllers, ListHardwareComponents,
                                         SwitchController)
from geometry_msgs.msg import Pose
from moveit_msgs.action import ExecuteTrajectory, MoveGroup
from moveit_msgs.msg import CollisionObject, Constraints, JointConstraint, MoveItErrorCodes
from moveit_msgs.srv import (ApplyPlanningScene, GetPositionFK, GetPositionIK,
                             GetStateValidity)
from rcl_interfaces.srv import GetParameters
from rclpy.action import ActionClient
from sensor_msgs.msg import JointState
from shape_msgs.msg import SolidPrimitive
from trajectory_msgs.msg import JointTrajectoryPoint

from fr5_motion_bringup.preflight import JOINTS, require_isolated_network, validate_description

GROUP = 'fairino5_v6_group'
TIP = 'wrist3_link'


class Smoke:
    def __init__(self, node):
        self.node = node
        self.joints = None
        self.stamps = []
        self.feedback = 0
        self.planning_ms = []
        self.sub = node.create_subscription(JointState, '/joint_states', self.receive, 10)
        self.move = ActionClient(node, MoveGroup, '/move_action')
        self.execute = ActionClient(node, ExecuteTrajectory, '/execute_trajectory')
        self.follow = ActionClient(node, FollowJointTrajectory,
                                   '/fairino5_controller/follow_joint_trajectory')

    def receive(self, message):
        self.joints = message
        self.stamps.append(message.header.stamp.sec * 10**9 + message.header.stamp.nanosec)

    def await_future(self, future, timeout=15):
        rclpy.spin_until_future_complete(self.node, future, timeout_sec=timeout)
        assert future.done(), 'ROS request timed out'
        return future.result()

    def service(self, service_type, name, request):
        client = self.node.create_client(service_type, name)
        try:
            assert client.wait_for_service(timeout_sec=15), name
            return self.await_future(client.call_async(request))
        finally:
            self.node.destroy_client(client)

    def goal(self, client, goal, feedback_callback=None):
        assert client.wait_for_server(timeout_sec=20), 'ROS action server unavailable'
        return self.await_future(client.send_goal_async(goal, feedback_callback=feedback_callback))

    def result(self, handle):
        assert handle.accepted, 'Expected accepted goal'
        return self.await_future(handle.get_result_async())

    def spin_for(self, seconds):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            rclpy.spin_once(self.node, timeout_sec=0.05)

    def positions(self):
        return dict(zip(self.joints.name, self.joints.position))

    def controller_checks(self):
        required = ('joint_state_broadcaster', 'fairino5_controller')
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            controllers = self.service(ListControllers, '/controller_manager/list_controllers',
                                       ListControllers.Request()).controller
            items = {controller.name: controller for controller in controllers}
            if all(name in items and items[name].state == 'active' for name in required):
                break
            self.spin_for(0.25)
        else:
            raise AssertionError(f'Controllers failed to activate: {list(items)}')
        jtc = items['fairino5_controller']
        assert jtc.state == 'active'
        assert set(jtc.claimed_interfaces) == {f'{joint}/position' for joint in JOINTS}
        hardware = self.service(ListHardwareComponents, '/controller_manager/list_hardware_components',
                                ListHardwareComponents.Request()).component
        assert len(hardware) == 1
        assert hardware[0].name == 'FakeSystem' and hardware[0].state.label == 'active'
        model = self.service(GetParameters, '/robot_state_publisher/get_parameters',
                             GetParameters.Request(names=['robot_description']))
        validate_description(model.values[0].string_value)
        self.spin_for(1)
        assert set(self.joints.name) == set(JOINTS)
        print('Controllers active, 6 position claims, GenericSystem, joint feedback:', self.positions())

    def fk_and_ik(self, j1_offset=0.0):
        request = GetPositionFK.Request()
        request.header.frame_id = 'base_link'
        request.fk_link_names = [TIP]
        request.robot_state.joint_state = JointState(
            name=list(JOINTS),
            position=[self.positions()[joint] + (j1_offset if joint == 'j1' else 0.0)
                      for joint in JOINTS],
        )
        fk = self.service(GetPositionFK, '/compute_fk', request)
        assert fk.error_code.val == MoveItErrorCodes.SUCCESS
        ik_request = GetPositionIK.Request()
        ik = ik_request.ik_request
        ik.group_name, ik.ik_link_name = GROUP, TIP
        ik.pose_stamped = fk.pose_stamped[0]
        ik.robot_state.joint_state = self.joints
        ik.timeout.sec = 1
        solution = self.service(GetPositionIK, '/compute_ik', ik_request)
        assert solution.error_code.val == MoveItErrorCodes.SUCCESS
        request.robot_state = solution.solution
        recovered = self.service(GetPositionFK, '/compute_fk', request)
        assert recovered.error_code.val == MoveItErrorCodes.SUCCESS
        p = fk.pose_stamped[0].pose.position
        q = recovered.pose_stamped[0].pose.position
        assert max(abs(p.x - q.x), abs(p.y - q.y), abs(p.z - q.z)) < 0.003
        print('FK/IK round trip within 3 mm')
        return fk.pose_stamped[0]

    def move_goal(self, constraints):
        goal = MoveGroup.Goal()
        goal.request.group_name = GROUP
        goal.request.pipeline_id = 'ompl'
        goal.request.allowed_planning_time = 3.0
        goal.request.num_planning_attempts = 1
        goal.request.max_velocity_scaling_factor = 0.4
        goal.request.max_acceleration_scaling_factor = 0.4
        goal.request.goal_constraints = [constraints]
        goal.planning_options.plan_only = True
        return goal

    def plan(self, constraints):
        started = time.monotonic()
        result = self.result(self.goal(self.move, self.move_goal(constraints))).result
        self.planning_ms.append((time.monotonic() - started) * 1000)
        return result

    def follow_goal(self, names, positions, seconds):
        goal = FollowJointTrajectory.Goal()
        goal.trajectory.joint_names = names
        point = JointTrajectoryPoint(positions=positions)
        point.time_from_start.sec = seconds
        goal.trajectory.points = [point]
        return goal

    def collision_check(self, tip):
        request = GetStateValidity.Request()
        request.group_name = GROUP
        request.robot_state.joint_state = self.joints
        assert self.service(GetStateValidity, '/check_state_validity', request).valid

        obj = CollisionObject(id='r2_smoke_box', header=tip.header)
        obj.primitives = [SolidPrimitive(type=SolidPrimitive.BOX, dimensions=[0.35] * 3)]
        obj.primitive_poses = [tip.pose]
        apply = ApplyPlanningScene.Request()
        apply.scene.is_diff = True
        apply.scene.world.collision_objects = [obj]
        assert self.service(ApplyPlanningScene, '/apply_planning_scene', apply).success
        try:
            collision = self.service(GetStateValidity, '/check_state_validity', request)
            assert not collision.valid and collision.contacts
            print('Collision check: injected obstacle invalidates state')
        finally:
            obj.operation = CollisionObject.REMOVE
            assert self.service(ApplyPlanningScene, '/apply_planning_scene', apply).success

    def check_stale_feedback(self, constraints):
        request = SwitchController.Request()
        request.deactivate_controllers = ['joint_state_broadcaster']
        request.strictness = SwitchController.Request.STRICT
        assert self.service(SwitchController, '/controller_manager/switch_controller', request).ok
        try:
            self.spin_for(1.2)
            age = self.node.get_clock().now().nanoseconds - self.stamps[-1]
            assert age > 10**9
            result = self.result(self.goal(self.move, self.move_goal(constraints))).result
            print(f'Stale feedback age {age / 1e9:.2f} s, MoveIt plan-only code: '
                  f'{result.error_code.val}')
        finally:
            request.deactivate_controllers = []
            request.activate_controllers = ['joint_state_broadcaster']
            assert self.service(SwitchController, '/controller_manager/switch_controller', request).ok
        self.spin_for(0.5)
        assert self.node.get_clock().now().nanoseconds - self.stamps[-1] < 500_000_000

    def run(self, repeats):
        from moveit_msgs.msg import BoundingVolume, OrientationConstraint, PositionConstraint

        self.controller_checks()
        initial = self.positions()
        tip = self.fk_and_ik(j1_offset=0.15)
        pose = Constraints()
        target = Pose()
        target.position = tip.pose.position
        target.orientation.w = 1.0
        region = BoundingVolume(primitives=[SolidPrimitive(type=SolidPrimitive.SPHERE,
                                                          dimensions=[0.015])],
                                primitive_poses=[target])
        pose.position_constraints = [PositionConstraint(header=tip.header, link_name=TIP,
                                                        constraint_region=region, weight=1.0)]
        pose.orientation_constraints = [OrientationConstraint(
            header=tip.header, link_name=TIP, orientation=tip.pose.orientation,
            absolute_x_axis_tolerance=0.05, absolute_y_axis_tolerance=0.05,
            absolute_z_axis_tolerance=0.05, weight=1.0)]
        pose_result = self.plan(pose)
        assert pose_result.error_code.val == MoveItErrorCodes.SUCCESS
        assert pose_result.planned_trajectory.joint_trajectory.points

        targets = {joint: initial[joint] for joint in JOINTS}
        targets['j1'] += 0.25
        joints = Constraints(joint_constraints=[
            JointConstraint(joint_name=name, position=value, tolerance_above=0.005,
                            tolerance_below=0.005, weight=1.0) for name, value in targets.items()
        ])
        for _ in range(repeats):
            planned = self.plan(joints)
            assert planned.error_code.val == MoveItErrorCodes.SUCCESS
            assert planned.planned_trajectory.joint_trajectory.points
        assert max(abs(self.positions()[name] - initial[name]) for name in JOINTS) < 0.002
        print('Pose + joint planning-only succeeded and joint feedback stayed unchanged')

        execution = ExecuteTrajectory.Goal(trajectory=planned.planned_trajectory)
        executed = self.result(self.goal(self.execute, execution))
        assert executed.status == GoalStatus.STATUS_SUCCEEDED
        assert executed.result.error_code.val == MoveItErrorCodes.SUCCESS
        self.spin_for(0.15)
        assert abs(self.positions()['j1'] - targets['j1']) < 0.015
        print('ExecuteTrajectory result SUCCESS, actual j1:', self.positions()['j1'])

        invalid = self.goal(self.follow, self.follow_goal(['not_a_joint'], [0.0], 2))
        assert not invalid.accepted
        pose.position_constraints[0].constraint_region.primitive_poses[0].position.x = 5.0
        failed = self.plan(pose)
        assert failed.error_code.val != MoveItErrorCodes.SUCCESS
        print('Rejected invalid JTC goal; unreachable pose planning error:', failed.error_code.val)

        self.collision_check(self.fk_and_ik())
        next_target = [self.positions()[name] for name in JOINTS]
        next_target[0] += 0.35
        handle = self.goal(self.follow, self.follow_goal(list(JOINTS), next_target, 6),
                           feedback_callback=self.count_feedback)
        assert handle.accepted
        self.spin_for(0.7)
        assert self.feedback > 0
        assert self.await_future(handle.cancel_goal_async()).goals_canceling
        canceled = self.result(handle)
        assert canceled.status == GoalStatus.STATUS_CANCELED
        self.spin_for(0.25)
        assert abs(self.positions()['j1'] - next_target[0]) > 0.05
        print('JTC cancel result CANCELED, feedback messages:', self.feedback,
              'JTC result code:', canceled.result.error_code, 'held j1:', self.positions()['j1'])
        self.check_stale_feedback(joints)
        intervals = [(b - a) / 1e6 for a, b in zip(self.stamps, self.stamps[1:])
                     if 0 < b - a < 100_000_000]  # exclude deliberate broadcaster pause
        print(json.dumps({'planning_ms': self.planning_ms[:-1],
                          'joint_state_period_median_ms': statistics.median(intervals),
                          'joint_state_period_p95_ms': sorted(intervals)[int(0.95 * len(intervals))],
                          'joint_state_samples': len(self.stamps)}))

    def count_feedback(self, _message):
        self.feedback += 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repeats', type=int, default=5)
    args = parser.parse_args()
    require_isolated_network()
    rclpy.init()
    node = rclpy.create_node('r2_motion_smoke')
    try:
        Smoke(node).run(args.repeats)
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
