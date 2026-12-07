from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue

def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument('calibration_file'),
        DeclareLaunchArgument('expected_camera_serial'),
        DeclareLaunchArgument('camera_link_frame', default_value='camera_link'),
        Node(package='fr5_camera_calibration', executable='publish_calibration', output='screen',
             # value_type=str keeps an all-digit serial from being parsed as an integer parameter.
             parameters=[{key: ParameterValue(LaunchConfiguration(key), value_type=str) for key in
                          ['calibration_file', 'expected_camera_serial', 'camera_link_frame']}])])
