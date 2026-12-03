"""Bridge ROS localization snapshots to the Gateway's local datagram socket."""
import json
import os
import socket

import numpy as np
import rclpy
from rclpy.duration import Duration
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from rclpy.time import Time
from std_msgs.msg import String
from tf2_ros import Buffer, TransformException, TransformListener

from fr5_camera_calibration.core import document_transform, load_validated, quaternion_to_matrix


class VisionRelay(Node):
    def __init__(self):
        super().__init__('fr5_gateway_vision_relay')
        self.declare_parameter('calibration_file', '')
        self.declare_parameter('camera_serial', '')
        self.declare_parameter('base_frame', 'base_link')
        self.buffer = Buffer()
        self.listener = TransformListener(self.buffer, self)
        self.sender = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.sender.setblocking(False)
        self.path = os.environ['FR5_VISION_SOCKET']
        self.create_subscription(String, '/vision/detections_3d', self.receive, qos_profile_sensor_data)

    def receive(self, message):
        try:
            payload = json.loads(message.data)
            stamp = payload['timestamp']
            age = self.get_clock().now().nanoseconds / 1e9 - stamp
            if payload.get('timestamp_clock') != 'ros' or not 0 <= age < 1:
                return
            payload['calibration_valid'] = False
            payload['calibration_id'] = None
            for obj in payload['objects']:
                obj['base_position_m'] = None
            path = self.get_parameter('calibration_file').value
            serial = self.get_parameter('camera_serial').value
            base = self.get_parameter('base_frame').value
            if path and serial:
                try:
                    doc = load_validated(path, serial)
                    if doc['parent_frame'] != base or doc['optical_frame'] != payload['frame_id']:
                        raise ValueError('Calibration frame mismatch')
                    transform = self.buffer.lookup_transform(
                        base, payload['frame_id'], Time(nanoseconds=int(stamp * 1e9)),
                        timeout=Duration(seconds=0))
                    q = transform.transform.rotation
                    t = transform.transform.translation
                    matrix = np.eye(4)
                    matrix[:3, :3] = quaternion_to_matrix([q.x, q.y, q.z, q.w])
                    matrix[:3, 3] = [t.x, t.y, t.z]
                    if not np.allclose(matrix, document_transform(doc), atol=1e-5, rtol=0):
                        raise ValueError('TF differs from validated calibration')
                    for obj in payload['objects']:
                        if obj.get('depth_valid') is True and obj.get('position_m') is not None:
                            xyz = np.asarray(obj['position_m'], dtype=float)
                            if xyz.shape == (3,) and np.isfinite(xyz).all():
                                obj['base_position_m'] = (matrix[:3, :3] @ xyz + matrix[:3, 3]).tolist()
                    payload['calibration_valid'] = True
                    payload['calibration_id'] = doc['calibration_id']
                except (ValueError, KeyError, TypeError, OSError, TransformException):
                    pass
            self.sender.sendto(json.dumps(payload, allow_nan=False).encode(), self.path)
        except (ValueError, KeyError, TypeError, OSError):
            return


def main():
    rclpy.init()
    node = VisionRelay()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.sender.close()
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
