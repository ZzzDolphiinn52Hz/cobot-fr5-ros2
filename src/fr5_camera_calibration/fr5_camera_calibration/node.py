"""Publish a fixed-camera TF only after measured physical validation."""
import numpy as np
import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.time import Time
from tf2_ros import Buffer, TransformListener, StaticTransformBroadcaster
from geometry_msgs.msg import TransformStamped
from .core import load_validated, document_transform, quaternion_to_matrix, matrix_to_quaternion


class CalibrationNode(Node):
    def __init__(self):
        super().__init__('validated_camera_calibration')
        self.declare_parameter('calibration_file', '')
        self.declare_parameter('camera_link_frame', 'camera_link')
        self.declare_parameter('expected_camera_serial', '')
        self.declare_parameter('tf_timeout_s', 10.0)
        path = self.get_parameter('calibration_file').value
        serial = self.get_parameter('expected_camera_serial').value
        if not path or not serial:
            raise ValueError('Validated physical calibration and observed camera serial are required')
        self.doc = load_validated(path, serial)
        self.link = self.get_parameter('camera_link_frame').value
        if self.link in [self.doc['optical_frame'], self.doc['parent_frame']] or not self.link or self.link.startswith('/'):
            raise ValueError('camera_link_frame must be a distinct valid TF frame')
        self.buffer = Buffer()
        self.listener = TransformListener(self.buffer, self)
        self.broadcaster = StaticTransformBroadcaster(self)
        self.started = self.get_clock().now()
        self.timer = self.create_timer(0.2, self.publish_when_ready)

    def publish_when_ready(self):
        parent, optical = self.doc['parent_frame'], self.doc['optical_frame']
        try:
            # Refuse to add a second route from robot_base to the same camera subtree.
            if self.buffer.can_transform(parent, self.link, Time()):
                raise RuntimeError('Existing robot-base/camera TF path detected; refusing duplicate publisher')
            if not self.buffer.can_transform(self.link, optical, Time()):
                if (self.get_clock().now()-self.started).nanoseconds*1e-9 > self.get_parameter('tf_timeout_s').value:
                    raise RuntimeError('RealSense optical-to-link TF unavailable; no fallback calibration published')
                return
            existing = self.buffer.lookup_transform(self.link, optical, Time())
            t_link_optical = np.eye(4)
            q = existing.transform.rotation
            t_link_optical[:3,:3] = quaternion_to_matrix([q.x, q.y, q.z, q.w])
            p = existing.transform.translation
            t_link_optical[:3,3] = [p.x, p.y, p.z]
            t_base_link = document_transform(self.doc) @ np.linalg.inv(t_link_optical)
            out = TransformStamped()
            out.header.stamp = self.get_clock().now().to_msg()
            out.header.frame_id, out.child_frame_id = parent, self.link
            out.transform.translation.x, out.transform.translation.y, out.transform.translation.z = t_base_link[:3,3].tolist()
            q = matrix_to_quaternion(t_base_link[:3,:3])
            out.transform.rotation.x, out.transform.rotation.y, out.transform.rotation.z, out.transform.rotation.w = q
            self.broadcaster.sendTransform(out)
            self.timer.cancel()
            self.get_logger().info(f"Published validated calibration {self.doc['calibration_id']}: {parent} -> {self.link}")
        except Exception as error:
            self.timer.cancel()
            self.get_logger().fatal(f'Calibration rejected: {error}')
            raise


def main(args=None):
    rclpy.init(args=args)
    node = None
    try:
        node = CalibrationNode()
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        if node is not None:
            node.destroy_node()
        rclpy.try_shutdown()
