"""Bounded camera test supervising child processes and ROS graph inspection."""
import argparse
import json
import os
import signal
import subprocess
import sys
from pathlib import Path
from datetime import datetime, timezone


def stop(process):
    if process.poll() is not None:
        return
    os.killpg(process.pid, signal.SIGINT)
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGTERM)
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=5)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--seconds',type=int,default=60)
    p.add_argument('--use-running-camera',action='store_true')
    args = p.parse_args()
    if not 10 <= args.seconds <= 1800:
        p.error('seconds must be 10..1800')
    root = Path(__file__).resolve().parents[1]
    run = root/'artifacts'/('camera-supervised-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    run.mkdir(parents=True,exist_ok=False)
    existing = subprocess.run(['pgrep','-f','realsense2_camera_node|realsense-viewer'],capture_output=True,text=True)
    camera = None
    with (run/'driver.log').open('w') as log:
        try:
            if args.use_running_camera:
                if existing.returncode != 0:
                    p.error('No running camera found')
            else:
                if existing.returncode == 0:
                    p.error('Existing camera found; use --use-running-camera or stop it first')
                camera = subprocess.Popen(['ros2','launch','fr5_vision_bringup','camera.launch.py'],
                                           stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            with (run/'probe.log').open('w') as output:
                probe = subprocess.run([sys.executable,str(root/'scripts'/'probe_camera.py'),
                    '--seconds',str(args.seconds),'--output',str(run/'probe')],
                    stdout=output,stderr=subprocess.STDOUT,timeout=args.seconds+20)
            commands = {'nodes':['ros2','node','list','--no-daemon'],
                        'topics':['ros2','topic','list','-t','--no-daemon']}
            for name, command in commands.items():
                try:
                    result = subprocess.run(command,capture_output=True,text=True,timeout=15)
                    (run/(name+'.txt')).write_text(result.stdout+result.stderr)
                except subprocess.TimeoutExpired:
                    (run/(name+'.txt')).write_text('Graph inspection timed out; subscriber evidence remains authoritative.\n')
            if probe.returncode:
                raise RuntimeError('Camera probe failed; inspect log')
            data = json.loads((run/'probe'/'camera_probe.json').read_text())
            ok = all(data['streams'][k]['count'] > 30 and data['streams'][k]['silence_s_at_end'] < 2 for k in ['color','depth','aligned','color_info'])
            print(json.dumps({'evidence':str(run),'streams_present':ok,'data':data},indent=2))
            return 0 if ok else 1
        finally:
            # Only stop the child this invocation created; never touch a reused camera.
            if camera is not None:
                stop(camera)


if __name__ == '__main__':
    raise SystemExit(main())
