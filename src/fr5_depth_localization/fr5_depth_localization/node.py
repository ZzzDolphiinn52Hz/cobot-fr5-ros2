"""Synchronize segmentation/detections/aligned depth/intrinsics; never control robot."""
import json
import time
import numpy as np
import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from cv_bridge import CvBridge
from message_filters import Subscriber, ApproximateTimeSynchronizer
from sensor_msgs.msg import Image, CameraInfo
from vision_msgs.msg import Detection2DArray
from visualization_msgs.msg import Marker, MarkerArray
from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus, KeyValue
from std_msgs.msg import String
from std_srvs.srv import Trigger
from .geometry import localize, timestamps_valid


def stamp_seconds(header):
    return header.stamp.sec + header.stamp.nanosec * 1e-9


class LocalizationNode(Node):
    def __init__(self):
        super().__init__('depth_localization')
        defaults = {'detections_topic': '/vision/detections_2d', 'mask_topic': '/vision/object_labels',
                    'depth_topic': '/camera/camera/aligned_depth_to_color/image_raw',
                    'camera_info_topic': '/camera/camera/color/camera_info',
                    'output_topic': '/vision/detections_3d', 'marker_topic': '/vision/object_markers',
                    'diagnostics_topic': '/vision/diagnostics', 'sync_slop_s': 0.04,
                    'max_age_s': 0.5, 'min_samples': 20, 'min_depth_m': 0.1,
                    'max_depth_m': 3.0, 'min_valid_fraction': 0.35, 'max_spread_m': 0.05,
                    'latest_service': '/vision/get_latest', 'health_service': '/vision/get_health'}
        for k, value in defaults.items():
            self.declare_parameter(k, value)
        self.p = lambda k: self.get_parameter(k).value
        self.bridge = CvBridge()
        self.last_payload = None
        self.last_success = None
        self.reason = 'waiting_for_synchronized_data'
        self.rejects = 0
        self.results = self.create_publisher(String, self.p('output_topic'), qos_profile_sensor_data)
        self.markers = self.create_publisher(MarkerArray, self.p('marker_topic'), qos_profile_sensor_data)
        self.diagnostics = self.create_publisher(DiagnosticArray, self.p('diagnostics_topic'), 10)
        self.subscribers = [Subscriber(self, typ, self.p(topic), qos_profile=qos_profile_sensor_data) for typ, topic in
                            [(Detection2DArray, 'detections_topic'), (Image, 'mask_topic'), (Image, 'depth_topic'), (CameraInfo, 'camera_info_topic')]]
        self.synchronizer = ApproximateTimeSynchronizer(self.subscribers, queue_size=5, slop=self.p('sync_slop_s'))
        self.synchronizer.registerCallback(self.process)
        self.create_timer(1.0, self.health)
        self.create_service(Trigger, self.p('latest_service'), self.latest_service)
        self.create_service(Trigger, self.p('health_service'), self.health_service)

    def current(self):
        if self.last_payload is None or self.last_success is None:
            return False
        return (time.monotonic() - self.last_success <= self.p('max_age_s') and
                timestamps_valid([self.last_payload['timestamp']], self.get_clock().now().nanoseconds*1e-9,
                                 self.p('sync_slop_s'), self.p('max_age_s')))

    def latest_service(self, request, response):
        response.success = self.current()
        response.message = json.dumps(self.last_payload, allow_nan=False) if response.success else json.dumps({'valid': False, 'objects': [], 'reason': 'no_fresh_data'})
        return response

    def health_service(self, request, response):
        response.success = self.current()
        response.message = json.dumps({'healthy': response.success, 'reason': self.reason, 'calibration_valid': False, 'rejected_frames': self.rejects})
        return response

    def process(self, detections, labels, depth, info):
        started = time.perf_counter()
        stamps = [stamp_seconds(x.header) for x in [detections, labels, depth, info]]
        now = self.get_clock().now().nanoseconds*1e-9
        try:
            if not timestamps_valid(stamps, now, self.p('sync_slop_s'), self.p('max_age_s')):
                raise ValueError('timestamp_mismatch_or_stale_data')
            # Labels and detections are produced from exactly the same RGB frame.
            if detections.header.stamp != labels.header.stamp:
                raise ValueError('mask_detection_timestamp_mismatch')
            if not info.header.frame_id or any(x.header.frame_id != info.header.frame_id for x in [detections, labels, depth]):
                raise ValueError('aligned_rgb_optical_frame_mismatch')
            if labels.encoding != 'mono16' or (depth.width, depth.height) != (info.width, info.height) or (labels.width, labels.height) != (info.width, info.height):
                raise ValueError('alignment_dimensions_or_label_encoding_invalid')
            mask = self.bridge.imgmsg_to_cv2(labels, 'passthrough')
            depth_array = self.bridge.imgmsg_to_cv2(depth, 'passthrough')
            objects = []
            markers = MarkerArray()
            # Clear previous objects before drawing this frame; spheres also expire.
            markers.markers.append(Marker(action=Marker.DELETEALL))
            for index, detection in enumerate(detections.detections, start=1):
                if not detection.results:
                    continue
                estimate = localize(depth_array, depth.encoding, mask == index, info.k,
                                    info.distortion_model, info.d, self.p('min_samples'),
                                    self.p('min_depth_m'), self.p('max_depth_m'),
                                    self.p('min_valid_fraction'), self.p('max_spread_m'))
                hypothesis = detection.results[0].hypothesis
                objects.append({'object_id': detection.id, 'class_name': hypothesis.class_id,
                                'confidence': None, 'detection_quality': float(hypothesis.score),
                                'position_m': estimate.position, 'position_semantics': 'visible_surface_sample',
                                'orientation': None, 'orientation_valid': False, 'depth_valid': estimate.valid,
                                'valid_depth_samples': estimate.samples, 'localization_quality': estimate.quality,
                                'reason': estimate.reason, 'grasp_candidate': None, 'grasp_candidate_valid': False})
                if estimate.valid:
                    marker = Marker()
                    marker.header = detections.header
                    marker.ns = 'object_surface_samples'
                    marker.id = index
                    marker.type = Marker.SPHERE
                    marker.action = Marker.ADD
                    marker.pose.position.x, marker.pose.position.y, marker.pose.position.z = estimate.position
                    # Identity here orients a visualization sphere only, never an object pose.
                    marker.pose.orientation.w = 1.0
                    marker.scale.x = marker.scale.y = marker.scale.z = 0.015
                    marker.color.r, marker.color.g, marker.color.b, marker.color.a = 1.0, 0.8, 0.1, 1.0
                    marker.lifetime.sec = 1
                    markers.markers.append(marker)
            self.last_payload = {'schema_version': '1.0', 'source': 'fr5_vision/opencv',
                                 'frame_id': info.header.frame_id, 'timestamp': stamps[0],
                                 'timestamp_clock': 'ros', 'calibration_id': None,
                                 'calibration_valid': False, 'objects': objects}
            self.results.publish(String(data=json.dumps(self.last_payload, allow_nan=False)))
            self.markers.publish(markers)
            self.last_success = time.monotonic()
            self.latency_ms = (time.perf_counter() - started)*1000
            self.reason = 'ok'
        except Exception as error:
            self.rejects += 1
            self.reason = str(error)
            self.last_payload = None
            self.get_logger().warning(self.reason)

    def health(self):
        healthy = self.current()
        item = DiagnosticStatus(name='vision/depth_localization', level=DiagnosticStatus.OK if healthy else DiagnosticStatus.ERROR,
                                message=self.reason if healthy else 'no_fresh_synchronized_data')
        item.values = [KeyValue(key='rejected_frames', value=str(self.rejects)),
                       KeyValue(key='localization_latency_ms', value=str(getattr(self, 'latency_ms', None))),
                       KeyValue(key='calibration_valid', value='false')]
        msg = DiagnosticArray()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.status.append(item)
        self.diagnostics.publish(msg)
        if not healthy:
            self.markers.publish(MarkerArray(markers=[Marker(action=Marker.DELETEALL)]))


def main(args=None):
    rclpy.init(args=args)
    node = LocalizationNode()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
