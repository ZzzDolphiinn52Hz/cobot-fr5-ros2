from setuptools import find_packages, setup

setup(
    name='fr5_task_planner',
    version='0.1.0',
    packages=find_packages(),
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/fr5_task_planner']),
        ('share/fr5_task_planner', ['package.xml']),
    ],
    tests_require=['pytest'],
)
