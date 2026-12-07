"""Lightweight camera-only perception; no robot or network endpoints."""
from pathlib import Path
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, OpaqueFunction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def pipeline(context):
    def arg(name):
        return LaunchConfiguration(name).perform(context)
    def yes(name):
        return arg(name).lower() == 'true'
    if yes('enable_ai') or arg('detector') != 'opencv':
        raise RuntimeError('AI detector is pending model/JetPack compatibility verification')
    ns, name = arg('camera_namespace').strip('/'), arg('camera_name').strip('/')
    prefix = '/' + '/'.join(x for x in [ns, name] if x)
    share = Path(get_package_share_directory('fr5_vision_bringup'))
    common = {'use_sim_time': yes('use_sim_time')}
    actions = []
    if yes('enable_camera'):
        if yes('use_sim_time'):
            raise RuntimeError('For rosbag replay, enable_camera must be false')
        actions.append(IncludeLaunchDescription(PythonLaunchDescriptionSource(str(share/'launch'/'camera.launch.py')),
                       launch_arguments={'camera_namespace': ns, 'camera_name': name,
                                         'enable_pointcloud': arg('enable_pointcloud')}.items()))
    actions += [Node(package='fr5_object_detection', executable='detect', output='screen',
                     parameters=[str(share/'config'/'detection.yaml'), common,
                                 {'color_topic': prefix+'/color/image_raw'}]),
                Node(package='fr5_depth_localization', executable='localize', output='screen',
                     parameters=[str(share/'config'/'localization.yaml'), common,
                                 {'depth_topic': prefix+'/aligned_depth_to_color/image_raw',
                                  'camera_info_topic': prefix+'/color/camera_info'}])]
    if arg('calibration_file'):
        actions.append(Node(package='fr5_camera_calibration', executable='publish_calibration', output='screen',
                            parameters=[common, {'calibration_file': arg('calibration_file'),
                                                 'expected_camera_serial': ParameterValue(arg('expected_camera_serial'), value_type=str),
                                                 'camera_link_frame': arg('camera_link_frame')}]))
    if yes('enable_rviz'):
        mode = 'robot_calibrated.rviz' if arg('calibration_file') else 'camera_only.rviz'
        actions.append(Node(package='rviz2', executable='rviz2', arguments=['-d', str(share/'rviz'/mode)], parameters=[common]))
    return actions


def generate_launch_description():
    defaults = {'detector': 'opencv', 'enable_ai': 'false', 'enable_rviz': 'false',
                'enable_pointcloud': 'false', 'enable_camera': 'true', 'use_sim_time': 'false',
                'camera_namespace': 'camera', 'camera_name': 'camera', 'calibration_file': '',
                'expected_camera_serial': '', 'camera_link_frame': 'camera_link'}
    return LaunchDescription([DeclareLaunchArgument(k, default_value=v) for k, v in defaults.items()] + [OpaqueFunction(function=pipeline)])
