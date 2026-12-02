from glob import glob
from setuptools import setup, find_packages
name = 'fr5_depth_localization'
setup(name=name, version='0.1.0', packages=find_packages(),
      data_files=[('share/ament_index/resource_index/packages', ['resource/' + name]),
                  ('share/' + name, ['package.xml'])] +
                 [('share/' + name + '/' + d, glob(d + '/*')) for d in ['launch', 'config', 'rviz']],
      install_requires=['setuptools'], zip_safe=True,
      maintainer='Vision Maintainer', maintainer_email='maintainer@example.invalid',
      description='Track B perception only', license='Apache-2.0',
      tests_require=['pytest'], entry_points={'console_scripts': ['localize = fr5_depth_localization.node:main']})
