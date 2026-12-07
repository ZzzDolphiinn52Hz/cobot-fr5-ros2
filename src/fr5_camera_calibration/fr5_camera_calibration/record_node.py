"""ROS front end for unattended ChArUco capture. Subscribes only; publishes nothing and never contacts the robot."""
import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import CameraInfo, Image

from .capture import CaptureSession

DEFAULT_IMAGE_TOPIC = '/camera/camera/color/image_raw'
DEFAULT_INFO_TOPIC = '/camera/camera/color/camera_info'


class RecordNode(Node):
    def __init__(self, session, image_topic, info_topic):
        super().__init__('charuco_capture')
        self.session = session
        self.last_report = self.get_clock().now()
        self.create_subscription(CameraInfo, info_topic, self.on_info, qos_profile_sensor_data)
        self.create_subscription(Image, image_topic, self.on_image, qos_profile_sensor_data)
        self.get_logger().info(f'Recording {image_topic} to {session.output}; Ctrl+C to stop. No robot commands are sent.')

    def on_info(self, msg):
        self.session.set_camera_info(msg.k, msg.d, msg.width, msg.height)

    def on_image(self, msg):
        stamp = msg.header.stamp.sec + msg.header.stamp.nanosec * 1e-9
        try:
            self.session.handle_image(bytes(msg.data), msg.encoding, msg.height, msg.width, msg.step, stamp,
                                      msg.header.frame_id)
        except Exception as error:  # keep an unattended run alive on one bad frame
            self.get_logger().warning(f'Frame skipped: {error}')
        now = self.get_clock().now()
        if (now - self.last_report).nanoseconds * 1e-9 >= 10.0:
            self.last_report = now
            self.get_logger().info(f'Capture counts: {self.session.counts}')


def run(session, image_topic=DEFAULT_IMAGE_TOPIC, info_topic=DEFAULT_INFO_TOPIC):
    rclpy.init()
    node = None
    try:
        node = RecordNode(session, image_topic, info_topic)
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        session.close()
        if node is not None:
            node.get_logger().info(f'Stopped. Final counts: {session.counts}')
            node.destroy_node()
        rclpy.try_shutdown()
