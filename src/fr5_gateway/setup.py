from setuptools import find_packages, setup

setup(
    name='fr5_gateway',
    version='0.1.0',
    packages=find_packages(),
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/fr5_gateway']),
        ('share/fr5_gateway', ['package.xml', 'requirements.txt']),
    ],
    tests_require=['pytest'],
    entry_points={'console_scripts': [
        'serve = fr5_gateway.server:main',
        'relay = fr5_gateway.relay:main',
    ]},
)
