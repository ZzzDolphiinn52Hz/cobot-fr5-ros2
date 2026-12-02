"""Bounded ROS camera evidence collector; run after sourcing ROS (no -I).
Does not open a second SDK acquisition process. Subscribes to existing ROS driver.
"""
import argparse
import json
import time
from pathlib import Path
from collections import deque
import numpy as np
import cv2
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image, CameraInfo
from cv_bridge import CvBridge


class Probe(Node):
    def __init__(self, prefix, output):
        super().__init__('vision_camera_probe')
        self.output = output
        self.started = time.monotonic()
        self.bridge = CvBridge()
        self.stats = {}
        self.stamps = {key: deque(maxlen=100) for key in ['color', 'depth', 'aligned']}
        self.subs = []
        for key, suffix, typ in [('color','color/image_raw',Image), ('depth','depth/image_rect_raw',Image),
                                  ('aligned','aligned_depth_to_color/image_raw',Image),
                                  ('color_info','color/camera_info',CameraInfo), ('aligned_info','aligned_depth_to_color/camera_info',CameraInfo)]:
            topic = prefix + '/' + suffix
            self.stats[key] = {'topic': topic, 'count': 0, 'bytes': 0, 'max_gap_s': 0, 'timestamp_regressions': 0}
            self.subs.append(self.create_subscription(typ,topic,lambda msg,k=key: self.receive(k,msg),qos_profile_sensor_data))

    def receive(self, key, msg):
        now = time.monotonic()
        state = self.stats[key]
        stamp = msg.header.stamp.sec + msg.header.stamp.nanosec*1e-9
        previous = state.get('last_monotonic')
        if previous is not None:
            state['max_gap_s'] = max(state['max_gap_s'], now-previous)
        state.setdefault('first_monotonic', now)
        state['last_monotonic'] = now
        if stamp <= state.get('last_stamp', 0):
            state['timestamp_regressions'] += 1
        state['last_stamp'] = stamp
        state['count'] += 1
        state['frame_id'] = msg.header.frame_id
        state['width'], state['height'] = msg.width, msg.height
        if isinstance(msg,CameraInfo):
            state['k'], state['d'], state['distortion_model'] = list(msg.k), list(msg.d), msg.distortion_model
            return
        state['bytes'] += len(msg.data)
        state['encoding'] = msg.encoding
        self.stamps[key].append(stamp)
        if state['count'] == 30:
            try:
                data = self.bridge.imgmsg_to_cv2(msg, 'bgr8' if key == 'color' else 'passthrough')
                if key == 'color':
                    cv2.imwrite(str(self.output/'color.png'),data)
                else:
                    valid = np.isfinite(data) & (data > 0)
                    state['valid_depth_ratio_snapshot'] = float(valid.mean())
                    if valid.any():
                        scale = 0.001 if msg.encoding == '16UC1' else 1.0
                        state['median_depth_m_snapshot'] = float(np.median(data[valid])*scale)
                    # Raw lossless depth, no misleading color-map or fake measurements.
                    np.save(self.output/(key+'_depth.npy'),data)
            except Exception as error:
                state['snapshot_error'] = str(error)

    def finish(self):
        elapsed = time.monotonic()-self.started
        for state in self.stats.values():
            interval = state.get('last_monotonic',0)-state.get('first_monotonic',0)
            state['fps'] = (state['count']-1)/interval if interval > 0 else 0
            state['MiB_s'] = state['bytes']/max(elapsed,1)/2**20
            state['silence_s_at_end'] = time.monotonic()-state.get('last_monotonic',self.started)
        paired = []
        for color in self.stamps['color']:
            if self.stamps['aligned']:
                paired.append(min(abs(color-z) for z in self.stamps['aligned']))
        result = {'duration_s':elapsed, 'streams':self.stats,
                  'nearest_color_aligned_delta_max_s':max(paired) if paired else None,
                  'note':'Timing/rate evidence only; alignment and physical accuracy require validation.'}
        (self.output/'camera_probe.json').write_text(json.dumps(result,indent=2,allow_nan=False))
        print(json.dumps(result,indent=2,allow_nan=False))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--seconds',type=int,default=60)
    parser.add_argument('--prefix',default='/camera/camera')
    parser.add_argument('--output',required=True)
    args = parser.parse_args()
    if not 1 <= args.seconds <= 1800:
        parser.error('seconds must be 1..1800')
    output = Path(args.output)
    output.mkdir(parents=True,exist_ok=False)
    rclpy.init()
    node = Probe(args.prefix,output)
    try:
        deadline = time.monotonic()+args.seconds
        while time.monotonic() < deadline:
            rclpy.spin_once(node,timeout_sec=0.2)
        node.finish()
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
