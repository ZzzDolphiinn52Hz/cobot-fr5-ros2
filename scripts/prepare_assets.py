"""Generate package assets only if they do not yet exist."""
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
bringup = ROOT / 'src' / 'fr5_vision_bringup'
assets = {
    bringup/'config'/'detection.yaml': '''object_detection:
  ros__parameters:
    detector: opencv
    processing_hz: 10.0
    min_area: 150.0
    max_age_s: 0.5
    roi: [0, 0, 0, 0]
''',
    bringup/'config'/'localization.yaml': '''depth_localization:
  ros__parameters:
    sync_slop_s: 0.04
    max_age_s: 0.5
    min_samples: 20
    min_depth_m: 0.1
    max_depth_m: 3.0
    min_valid_fraction: 0.35
    max_spread_m: 0.05
''',
    ROOT/'calibration'/'example_pending.yaml': '''schema_version: '1.0'
valid: false
physical_measurements: false
calibration_id: null
parent_frame: robot_base
optical_frame: camera_color_optical_frame
translation_m: null
rotation_xyzw: null
camera_serial: null
validation: null
status: PENDING_PHYSICAL_MEASUREMENTS
''',
    ROOT/'models'/'README.md': '''# AI models — PENDING

Chưa tải model, PyTorch hoặc TensorRT mới. OpenCV baseline hoạt động độc lập với GPU.
Trước khi thêm AI: xác nhận JetPack/CUDA/TensorRT trên Jetson, license của framework,
model weights và dataset; chọn model nano batch=1, đo accuracy trên vật thể demo thật.
Không suy luận rằng pretrained classes bao gồm vật thể chưa kiểm thử.
`enable_ai:=true` hiện bị từ chối rõ ràng, không âm thầm chạy thuật toán khác.
''',
}
for mode, frame in [('camera_only', 'camera_color_optical_frame'), ('robot_calibrated', 'robot_base')]:
    assets[bringup/'rviz'/f'{mode}.rviz'] = f'''Panels:
  - Class: rviz_common/Displays
    Name: Displays
Visualization Manager:
  Class: ""
  Global Options:
    Fixed Frame: {frame}
    Frame Rate: 15
  Displays:
    - Class: rviz_default_plugins/TF
      Name: TF
      Enabled: true
    - Class: rviz_default_plugins/Image
      Name: RGB
      Enabled: true
      Topic:
        Value: /camera/camera/color/image_raw
        Reliability Policy: Best Effort
    - Class: rviz_default_plugins/Image
      Name: Aligned Depth
      Enabled: false
      Topic:
        Value: /camera/camera/aligned_depth_to_color/image_raw
        Reliability Policy: Best Effort
    - Class: rviz_default_plugins/Image
      Name: Annotated RGB
      Enabled: true
      Topic:
        Value: /vision/debug/annotated_image
        Reliability Policy: Best Effort
    - Class: rviz_default_plugins/MarkerArray
      Name: Surface samples (NOT grasp poses)
      Enabled: true
      Topic:
        Value: /vision/object_markers
        Reliability Policy: Best Effort
    - Class: rviz_default_plugins/PointCloud2
      Name: Optional point cloud
      Enabled: false
      Topic:
        Value: /camera/camera/depth/color/points
        Reliability Policy: Best Effort
  Tools:
    - Class: rviz_default_plugins/Interact
    - Class: rviz_default_plugins/MoveCamera
  Views:
    Current:
      Class: rviz_default_plugins/Orbit
      Distance: 1.5
Window Geometry:
  Width: 1200
  Height: 800
'''
for filename, module, executable in [('detection', 'fr5_object_detection', 'detect'), ('localization', 'fr5_depth_localization', 'localize'), ('calibration', 'fr5_camera_calibration', 'publish_calibration')]:
    if filename == 'calibration':
        contents = '''from launch import LaunchDescription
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
'''
    else:
        contents = f'''from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from ament_index_python.packages import get_package_share_directory
from pathlib import Path

def generate_launch_description():
    config = Path(get_package_share_directory('fr5_vision_bringup')) / 'config' / '{filename}.yaml'
    return LaunchDescription([
        DeclareLaunchArgument('use_sim_time', default_value='false'),
        Node(package='{module}', executable='{executable}', output='screen',
             parameters=[str(config), {{'use_sim_time': ParameterValue(LaunchConfiguration('use_sim_time'), value_type=bool)}}])])
'''
    assets[bringup/'launch'/f'{filename}.launch.py'] = contents
for path, contents in assets.items():
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(contents)
