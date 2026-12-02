"""Latest-frame ROS detector. HSV quality is not model probability."""
import json
import time
import uuid
import cv2
import numpy as np
import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from cv_bridge import CvBridge
from sensor_msgs.msg import Image
from std_msgs.msg import String
from vision_msgs.msg import Detection2DArray, Detection2D, ObjectHypothesisWithPose
from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus, KeyValue
from .detector import DEFAULT_COLORS, OpenCVColorDetector


class DetectionNode(Node):
    def __init__(self):
        super().__init__('object_detection')
        defaults = {'color_topic': '/camera/camera/color/image_raw',
                    'detections_topic': '/vision/detections_2d',
                    'mask_topic': '/vision/object_labels',
                    'metadata_topic': '/vision/detection_metadata',
                    'annotated_topic': '/vision/debug/annotated_image',
                    'diagnostics_topic': '/vision/diagnostics',
                    'colors_json': json.dumps(DEFAULT_COLORS), 'min_area': 150.0,
                    'roi': [0, 0, 0, 0], 'processing_hz': 10.0, 'max_age_s': 0.5,
                    'detector': 'opencv'}
        for k, value in defaults.items():
            self.declare_parameter(k, value)
        p = lambda k: self.get_parameter(k).value
        if p('detector') != 'opencv':
            raise ValueError('Only tested OpenCV baseline is implemented; AI is pending')
        roi = p('roi')
        self.detector = OpenCVColorDetector(json.loads(p('colors_json')), p('min_area'), roi if roi[2] else None)
        if p('processing_hz') <= 0 or p('max_age_s') <= 0:
            raise ValueError('Positive processing_hz and max_age_s required')
        self.max_age = p('max_age_s')
        self.bridge = CvBridge()
        self.latest = None
        self.session = uuid.uuid4().hex[:8]
        self.sequence = 0
        self.last_success = None
        self.replaced = 0
        self.status = 'waiting_for_camera'
        self.pub = self.create_publisher(Detection2DArray, p('detections_topic'), qos_profile_sensor_data)
        self.masks = self.create_publisher(Image, p('mask_topic'), qos_profile_sensor_data)
        self.metadata = self.create_publisher(String, p('metadata_topic'), qos_profile_sensor_data)
        self.images = self.create_publisher(Image, p('annotated_topic'), qos_profile_sensor_data)
        self.diag = self.create_publisher(DiagnosticArray, p('diagnostics_topic'), 10)
        self.create_subscription(Image, p('color_topic'), self.receive, qos_profile_sensor_data)
        self.create_timer(1.0/p('processing_hz'), self.process)
        self.create_timer(1.0, self.health)

    def receive(self, image):
        if self.latest is not None:
            self.replaced += 1
        self.latest = image

    def process(self):
        image, self.latest = self.latest, None
        if image is None:
            return
        stamp = image.header.stamp.sec + image.header.stamp.nanosec * 1e-9
        age = self.get_clock().now().nanoseconds * 1e-9 - stamp
        if not image.header.frame_id or stamp <= 0 or not 0 <= age <= self.max_age:
            self.status = 'invalid_or_stale_frame'
            return
        started = time.perf_counter()
        try:
            bgr = self.bridge.imgmsg_to_cv2(image, 'bgr8')
            detections = self.detector.detect(bgr)
            result = Detection2DArray()
            result.header = image.header
            labels = np.zeros(bgr.shape[:2], dtype=np.uint16)
            annotated = bgr.copy()
            self.sequence += 1
            metadata = []
            for index, d in enumerate(detections[:65534], start=1):
                detection = Detection2D()
                detection.header = image.header
                detection.id = f'{self.session}:{self.sequence}:{index}'
                # BoundingBox center is the box center, not the contour centroid.
                ys, xs = np.where(d.mask != 0)
                detection.bbox.center.position.x = float((xs.min()+xs.max())/2)
                detection.bbox.center.position.y = float((ys.min()+ys.max())/2)
                detection.bbox.center.theta = 0.0
                detection.bbox.size_x = d.width
                detection.bbox.size_y = d.height
                hypothesis = ObjectHypothesisWithPose()
                hypothesis.hypothesis.class_id = d.class_name
                hypothesis.hypothesis.score = d.quality
                detection.results.append(hypothesis)
                result.detections.append(detection)
                labels[d.mask != 0] = index
                metadata.append({'detection_id': detection.id, 'label_index': index,
                                 'centroid_px': [d.cx, d.cy], 'angle_2d_rad': d.angle,
                                 'orientation_3d_valid': False, 'confidence': None,
                                 'quality': d.quality, 'quality_semantics': 'contour_fill_ratio'})
                cv2.rectangle(annotated, (int(xs.min()), int(ys.min())), (int(xs.max()), int(ys.max())), (255, 255, 255), 1)
                cv2.circle(annotated, (int(d.cx), int(d.cy)), 3, (255, 255, 255), -1)
                cv2.putText(annotated, f'{d.class_name} q={d.quality:.2f} #{index} angle2d={d.angle:.2f}', (int(xs.min()), max(15, int(ys.min())-5)), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255,255,255), 1)
            elapsed = time.perf_counter() - started
            cv2.putText(annotated, f'processing {1000*elapsed:.1f}ms (not camera FPS)', (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255,255,255), 1)
            mask_msg = self.bridge.cv2_to_imgmsg(labels, encoding='mono16')
            mask_msg.header = image.header
            debug = self.bridge.cv2_to_imgmsg(annotated, encoding='bgr8')
            debug.header = image.header
            self.masks.publish(mask_msg)
            self.pub.publish(result)
            self.metadata.publish(String(data=json.dumps({'timestamp': stamp, 'frame_id': image.header.frame_id,
                                                         'objects': metadata}, allow_nan=False)))
            self.images.publish(debug)
            self.last_success = time.monotonic()
            self.status = 'ok'
            self.latency_ms = elapsed * 1000
        except (ValueError, TypeError, cv2.error) as error:
            self.status = 'invalid_image'
            self.get_logger().error(str(error))
        except Exception as error:
            self.status = 'conversion_or_message_error'
            self.get_logger().error(str(error))

    def health(self):
        healthy = self.last_success is not None and time.monotonic() - self.last_success < 2.0
        item = DiagnosticStatus(name='vision/object_detection', level=DiagnosticStatus.OK if healthy else DiagnosticStatus.ERROR,
                                message=self.status if healthy else 'camera_disconnected_or_stale')
        item.values = [KeyValue(key='replaced_pending_frames', value=str(self.replaced)),
                       KeyValue(key='processing_latency_ms', value=str(getattr(self, 'latency_ms', None))),
                       KeyValue(key='quality_semantics', value='HSV contour fill ratio, not probability'),
                       KeyValue(key='object_id_semantics', value='frame-local, not persistent tracking')]
        msg = DiagnosticArray()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.status.append(item)
        self.diag.publish(msg)


def main(args=None):
    rclpy.init(args=args)
    node = DetectionNode()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
