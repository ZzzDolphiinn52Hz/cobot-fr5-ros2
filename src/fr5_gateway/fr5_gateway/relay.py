"""Read joint feedback in the isolated ROS domain and send local datagrams."""
import json
import os
import socket

import rclpy
from fr5_motion_bringup.preflight import require_isolated_network
from rclpy.executors import ExternalShutdownException
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import JointState

from .telemetry import ordered_positions


def main():
    require_isolated_network()
    path = os.environ['FR5_GATEWAY_SOCKET']
    rclpy.init()
    node = rclpy.create_node('fr5_gateway_relay')
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sender:
            sender.setblocking(False)

            def relay(state):
                try:
                    positions = ordered_positions(state.name, state.position)
                    stamp = state.header.stamp
                    packet = {
                        'stamp_ns': stamp.sec * 10**9 + stamp.nanosec,
                        'positions': positions,
                    }
                    sender.sendto(json.dumps(packet).encode(), path)
                except (KeyError, ValueError, BlockingIOError, FileNotFoundError, ConnectionRefusedError):
                    # Only the newest sample matters, even when the receiver is unavailable.
                    return

            node.create_subscription(JointState, '/joint_states', relay, qos_profile_sensor_data)
            rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
