"""Bounded subscriber benchmark; rates are measured, not guaranteed robot accuracy."""
import argparse
import json
import subprocess
import time
from pathlib import Path
from datetime import datetime, timezone
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image
from std_msgs.msg import String
from diagnostic_msgs.msg import DiagnosticArray


class PerformanceProbe(Node):
    def __init__(self, topics):
        super().__init__('vision_performance_probe')
        self.stats = {}
        self.diagnostics = {}
        self.subs = []
        for name, topic, typ in topics:
            self.stats[name] = {'topic':topic,'count':0,'max_gap_s':0,'invalid_objects':0,'total_objects':0}
            self.subs.append(self.create_subscription(typ,topic,lambda m,n=name: self.receive(n,m),qos_profile_sensor_data))
        self.subs.append(self.create_subscription(DiagnosticArray,'/vision/diagnostics',self.diag,10))

    def receive(self,name,msg):
        state, now = self.stats[name], time.monotonic()
        if 'last' in state:
            state['max_gap_s'] = max(state['max_gap_s'],now-state['last'])
        state.setdefault('first',now)
        state['last'] = now
        state['count'] += 1
        if isinstance(msg,String):
            data = json.loads(msg.data)
            objects = data.get('objects',[])
            state['total_objects'] += len(objects)
            state['invalid_objects'] += sum(not item['depth_valid'] for item in objects)
            state['latest_calibration_valid'] = data.get('calibration_valid')
            state['latest_frame_id'] = data.get('frame_id')

    def diag(self,msg):
        for item in msg.status:
            level = int.from_bytes(item.level, 'little') if isinstance(item.level, bytes) else item.level
            self.diagnostics[item.name] = {'level':level,'message':item.message,'values':{v.key:v.value for v in item.values}}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--seconds',type=int,default=1800)
    parser.add_argument('--prefix',default='/camera/camera')
    parser.add_argument('--output',required=True)
    args = parser.parse_args()
    if not 10 <= args.seconds <= 1800:
        parser.error('seconds must be 10..1800')
    root = Path(args.output)
    root.mkdir(parents=True,exist_ok=False)
    rclpy.init()
    node = PerformanceProbe([('color',args.prefix+'/color/image_raw',Image),
                             ('aligned_depth',args.prefix+'/aligned_depth_to_color/image_raw',Image),
                             ('annotated','/vision/debug/annotated_image',Image),
                             ('localization','/vision/detections_3d',String)])
    started = time.monotonic()
    next_sample = started
    tegra = None
    with (root/'tegrastats.txt').open('w') as log, (root/'resources.jsonl').open('w') as samples:
        try:
            try:
                tegra = subprocess.Popen(['tegrastats','--interval','1000'],stdout=log,stderr=subprocess.STDOUT)
            except FileNotFoundError:
                log.write('tegrastats unavailable\n')
            while time.monotonic()-started < args.seconds:
                rclpy.spin_once(node,timeout_sec=0.1)
                now = time.monotonic()
                if now >= next_sample:
                    processes = []
                    for directory in Path('/proc').iterdir():
                        if not directory.name.isdigit():
                            continue
                        try:
                            cmd = (directory/'cmdline').read_bytes().replace(b'\0',b' ').decode(errors='replace')
                            if any(x in cmd for x in ['fr5_object_detection','fr5_depth_localization','realsense2_camera_node']):
                                status = (directory/'status').read_text()
                                rss = next((int(x.split()[1]) for x in status.splitlines() if x.startswith('VmRSS:')),None)
                                processes.append({'pid':int(directory.name),'rss_kib':rss})
                        except (OSError,StopIteration):
                            pass
                    samples.write(json.dumps({'elapsed_s':now-started,'processes':processes})+'\n')
                    samples.flush()
                    next_sample = now+5
            stats = node.stats
            for state in stats.values():
                interval = state.get('last',0)-state.get('first',0)
                state['fps'] = (state['count']-1)/interval if interval>0 else 0
                state['invalid_depth_ratio'] = state['invalid_objects']/state['total_objects'] if state['total_objects'] else None
                state['silence_at_end_s'] = time.monotonic()-state.get('last',started)
            report = {'utc':datetime.now(timezone.utc).isoformat(),'duration_s':time.monotonic()-started,
                      'streams':stats,'latest_diagnostics':node.diagnostics,
                      'physical_accuracy':'NOT_MEASURED','frame_drops':'Subscriber gaps measured; exact sensor frame drops not available.'}
            (root/'performance.json').write_text(json.dumps(report,indent=2,allow_nan=False))
            print(json.dumps(report,indent=2))
        finally:
            if tegra is not None:
                tegra.terminate()
                try:
                    tegra.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    tegra.kill()
            node.destroy_node()
            rclpy.shutdown()


if __name__ == '__main__':
    main()
