"""Reuse installed RealSense driver; verify its launch API before starting it."""
from pathlib import Path
import re
import subprocess
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, OpaqueFunction, GroupAction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration


def camera(context):
    share = Path(get_package_share_directory('realsense2_camera'))
    path = share / 'launch' / 'rs_launch.py'
    # Inspect the installed version, rather than guessing launch argument names.
    check = subprocess.run(['ros2', 'launch', 'realsense2_camera', 'rs_launch.py', '--show-args'],
                           capture_output=True, text=True, timeout=30)
    if check.returncode:
        raise RuntimeError('RealSense launch argument inspection failed: ' + check.stderr[-1000:])
    available = set(re.findall(r"'([^']+)':", check.stdout))
    values = {'camera_namespace': LaunchConfiguration('camera_namespace').perform(context),
              'camera_name': LaunchConfiguration('camera_name').perform(context),
              'enable_color': 'true', 'enable_depth': 'true', 'enable_sync': 'true',
              'align_depth.enable': 'true', 'pointcloud.enable': LaunchConfiguration('enable_pointcloud').perform(context),
              'enable_infra1': 'false', 'enable_infra2': 'false',
              'enable_gyro': 'false', 'enable_accel': 'false'}
    for group in [('rgb_camera.color_profile', 'depth_module.depth_profile'), ('rgb_camera.profile', 'depth_module.profile')]:
        if all(key in available for key in group):
            values.update({key: '640x480x30' for key in group})
            break
    else:
        raise RuntimeError('No verified RGB/depth profile argument pair. Inspect installed rs_launch.py --show-args')
    missing = set(values) - available
    if missing:
        raise RuntimeError('Installed RealSense driver does not expose required arguments: ' + ', '.join(sorted(missing)))
    return [GroupAction(forwarding=False, actions=[IncludeLaunchDescription(
        PythonLaunchDescriptionSource(str(path)), launch_arguments=values.items())])]


def generate_launch_description():
    return LaunchDescription([DeclareLaunchArgument('camera_namespace', default_value='camera'),
                              DeclareLaunchArgument('camera_name', default_value='camera'),
                              DeclareLaunchArgument('enable_pointcloud', default_value='false'),
                              OpaqueFunction(function=camera)])
