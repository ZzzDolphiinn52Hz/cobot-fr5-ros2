"""Reject physical plugins and ROS graphs with external network interfaces."""
import os
import socket
from xml.etree import ElementTree

JOINTS = tuple(f'j{i}' for i in range(1, 7))


def require_isolated_network():
    if {name for _, name in socket.if_nameindex()} != {'lo'}:
        raise RuntimeError('R2 requires a loopback-only network namespace')
    if os.environ.get('ROS_DOMAIN_ID') != '177' or os.environ.get('ROS_LOCALHOST_ONLY') != '1':
        raise RuntimeError('R2 requires ROS_DOMAIN_ID=177 and ROS_LOCALHOST_ONLY=1')
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(('127.0.0.1', 0))


def validate_description(xml):
    robot = ElementTree.fromstring(xml)
    systems = robot.findall('ros2_control')
    plugins = [p.text.strip() for p in robot.findall('.//hardware/plugin') if p.text]
    if len(systems) != 1 or systems[0].get('type') != 'system':
        raise ValueError('Expected exactly one ros2_control system')
    if plugins != ['mock_components/GenericSystem']:
        raise ValueError('R2 supports only mock_components/GenericSystem')
    joints = systems[0].findall('joint')
    if tuple(joint.get('name') for joint in joints) != JOINTS:
        raise ValueError('Expected ordered FR5 joints j1 through j6')
    for joint in joints:
        for interface in ('command_interface', 'state_interface'):
            if [entry.get('name') for entry in joint.findall(interface)] != ['position']:
                raise ValueError('Expected position-only command and state interfaces')
