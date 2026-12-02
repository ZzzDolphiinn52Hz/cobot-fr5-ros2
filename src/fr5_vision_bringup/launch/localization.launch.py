from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from ament_index_python.packages import get_package_share_directory
from pathlib import Path

def generate_launch_description():
    config = Path(get_package_share_directory('fr5_vision_bringup')) / 'config' / 'localization.yaml'
    return LaunchDescription([
        DeclareLaunchArgument('use_sim_time', default_value='false'),
        Node(package='fr5_depth_localization', executable='localize', output='screen',
             parameters=[str(config), {'use_sim_time': ParameterValue(LaunchConfiguration('use_sim_time'), value_type=bool)}])])
