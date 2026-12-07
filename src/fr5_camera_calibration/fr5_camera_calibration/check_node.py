"""ROS front end for `calibrate check`. Subscribes only; publishes nothing and never contacts the robot."""
import time

import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import CameraInfo, Image


class CheckNode(Node):
    def __init__(self, averager, image_topic, info_topic):
        super().__init__('charuco_check')
        self.averager = averager
        self.create_subscription(CameraInfo, info_topic, lambda m: averager.set_camera_info(m.k, m.d, m.width, m.height),
                                 qos_profile_sensor_data)
        self.create_subscription(Image, image_topic, self.on_image, qos_profile_sensor_data)

    def on_image(self, msg):
        try:
            self.averager.handle_image(bytes(msg.data), msg.encoding, msg.height, msg.width, msg.step)
        except Exception as error:  # one bad frame must not end the check
            self.get_logger().warning(f'Frame skipped: {error}')


def run(averager, image_topic, info_topic, timeout_s):
    """Spin until every wanted corner has enough samples or the timeout passes; returns averager.done."""
    rclpy.init()
    node = None
    try:
        node = CheckNode(averager, image_topic, info_topic)
        deadline = time.monotonic() + timeout_s
        while rclpy.ok() and not averager.done and time.monotonic() < deadline:
            rclpy.spin_once(node, timeout_sec=0.1)
    finally:
        if node is not None:
            node.destroy_node()
        rclpy.try_shutdown()
    return averager.done
