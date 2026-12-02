from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument('calibration_file'),
        DeclareLaunchArgument('expected_camera_serial'),
        DeclareLaunchArgument('camera_link_frame', default_value='camera_link'),
        Node(package='fr5_camera_calibration', executable='publish_calibration', output='screen',
             parameters=[{key: LaunchConfiguration(key) for key in
                          ['calibration_file', 'expected_camera_serial', 'camera_link_frame']}])])
