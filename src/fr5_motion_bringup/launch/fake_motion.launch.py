"""Headless FR5 planning and execution against an isolated GenericSystem."""
from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from moveit_configs_utils import MoveItConfigsBuilder

from fr5_motion_bringup.preflight import require_isolated_network, validate_description


def launch_stack(context):
    require_isolated_network()
    vendor = 'fairino5_v6_moveit2_config'
    package = Path(get_package_share_directory('fr5_motion_bringup'))
    vendor_config = Path(get_package_share_directory(vendor)) / 'config'
    config = (
        MoveItConfigsBuilder('fairino5_v6_robot', package_name=vendor)
        .trajectory_execution(file_path=package / 'config/moveit_controllers.yaml')
        .planning_pipelines(pipelines=['ompl'], default_planning_pipeline='ompl')
        .to_moveit_configs()
    )
    description = config.robot_description
    validate_description(description['robot_description'])
    return [
        Node(package='robot_state_publisher', executable='robot_state_publisher',
             parameters=[description], output='screen'),
        Node(package='controller_manager', executable='ros2_control_node',
             parameters=[description, str(vendor_config / 'ros2_controllers.yaml')], output='screen'),
        Node(package='controller_manager', executable='spawner',
             arguments=['joint_state_broadcaster', 'fairino5_controller',
                        '--controller-manager-timeout', '20'], output='screen'),
        Node(package='moveit_ros_move_group', executable='move_group',
             parameters=[config.to_dict()], output='screen'),
        Node(package='rviz2', executable='rviz2', parameters=[config.to_dict()],
             arguments=['-d', str(package / 'config/motion.rviz')],
             condition=IfCondition(LaunchConfiguration('rviz')), output='screen'),
    ]


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument('rviz', default_value='false'),
        OpaqueFunction(function=launch_stack),
    ])
