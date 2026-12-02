"""Create new Track B packages; never overwrite existing work."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEPENDENCIES = {
    'fr5_object_detection': ['rclpy', 'sensor_msgs', 'vision_msgs', 'diagnostic_msgs', 'cv_bridge', 'python3-opencv', 'python3-numpy'],
    'fr5_depth_localization': ['rclpy', 'sensor_msgs', 'vision_msgs', 'visualization_msgs', 'diagnostic_msgs', 'cv_bridge', 'message_filters', 'python3-opencv', 'python3-numpy', 'fr5_object_detection'],
    'fr5_camera_calibration': ['rclpy', 'tf2_ros', 'geometry_msgs', 'python3-numpy', 'python3-yaml'],
    'fr5_vision_bringup': ['launch', 'launch_ros', 'ament_index_python', 'realsense2_camera', 'fr5_object_detection', 'fr5_depth_localization', 'fr5_camera_calibration'],
}
ENTRIES = {
    'fr5_object_detection': ['detect = fr5_object_detection.node:main'],
    'fr5_depth_localization': ['localize = fr5_depth_localization.node:main'],
    'fr5_camera_calibration': ['calibrate = fr5_camera_calibration.cli:main', 'publish_calibration = fr5_camera_calibration.node:main'],
    'fr5_vision_bringup': [],
}
for name, deps in DEPENDENCIES.items():
    p = ROOT / 'src' / name
    p.mkdir(parents=True, exist_ok=True)
    files = {
        p / 'package.xml': f'''<?xml version="1.0"?>
<package format="3">
  <name>{name}</name><version>0.1.0</version>
  <description>FR5 Track B perception only; no robot control.</description>
  <maintainer email="maintainer@example.invalid">Vision Maintainer</maintainer>
  <license>Apache-2.0</license>
  <buildtool_depend>ament_python</buildtool_depend>
''' + ''.join(f'  <exec_depend>{d}</exec_depend>\n' for d in deps) + '''  <test_depend>python3-pytest</test_depend>
  <export><build_type>ament_python</build_type></export>
</package>
''',
        p / 'setup.cfg': f'[develop]\nscript_dir=$base/lib/{name}\n[install]\ninstall_scripts=$base/lib/{name}\n',
        p / 'setup.py': f'''from glob import glob
from setuptools import setup, find_packages
name = {name!r}
setup(name=name, version='0.1.0', packages=find_packages(),
      data_files=[('share/ament_index/resource_index/packages', ['resource/' + name]),
                  ('share/' + name, ['package.xml'])] +
                 [('share/' + name + '/' + d, glob(d + '/*')) for d in ['launch', 'config', 'rviz']],
      install_requires=['setuptools'], zip_safe=True,
      maintainer='Vision Maintainer', maintainer_email='maintainer@example.invalid',
      description='Track B perception only', license='Apache-2.0',
      tests_require=['pytest'], entry_points={{'console_scripts': {ENTRIES[name]!r}}})
''',
        p / 'resource' / name: '',
        p / name / '__init__.py': '',
    }
    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text(text)
for directory in ['docs', 'calibration', 'models', 'tests']:
    (ROOT / directory).mkdir(exist_ok=True)
