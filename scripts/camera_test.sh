#!/usr/bin/env bash
# Start exactly one camera acquisition, collect evidence, then stop our processes.
set -euo pipefail
seconds="${1:-60}"
[[ "$seconds" =~ ^[0-9]+$ ]] && (( seconds >= 10 && seconds <= 1800 )) || exit 2
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
set +u
source /opt/ros/humble/setup.bash
source "$root/install/setup.bash"
set -u
if pgrep -f '[r]ealsense2_camera_node|[r]ealsense-viewer' >/dev/null; then
  printf 'Existing camera acquisition detected; refusing to start a second process\n' >&2
  exit 2
fi
mkdir -p "$root/artifacts"
run="$root/artifacts/camera-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir "$run"
ros2 launch fr5_vision_bringup camera.launch.py > "$run/driver.log" 2>&1 &
camera_pid=$!
cleanup() { kill -INT "$camera_pid" 2>/dev/null || true; wait "$camera_pid" || true; }
trap cleanup EXIT INT TERM
# Probe includes camera startup period; no arbitrary sleep needed.
python3 "$root/scripts/probe_camera.py" --seconds "$seconds" --output "$run/probe" > "$run/probe.log" 2>&1
ros2 node list > "$run/nodes.txt"
ros2 topic list -t > "$run/topics.txt"
ros2 param list /camera/camera > "$run/parameters.txt"
ros2 topic info /camera/camera/color/image_raw --verbose > "$run/color_qos.txt"
ros2 topic info /camera/camera/aligned_depth_to_color/image_raw --verbose > "$run/depth_qos.txt"
printf 'Camera evidence: %s\n' "$run"
python3 -c 'from pathlib import Path; import json,sys; d=json.loads(Path(sys.argv[1]).read_text()); print(json.dumps(d,indent=2)); ok=all(d["streams"][k]["count"]>30 and d["streams"][k]["silence_s_at_end"]<2 for k in ["color","depth","aligned","color_info"]); sys.exit(0 if ok else 1)' "$run/probe/camera_probe.json"
