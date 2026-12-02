#!/usr/bin/env bash
set -eo pipefail

case "${1:-help}" in
  run|view|probe) ;;
  help|-h|--help)
    cat <<'HELP'
Cách dùng: ./test_depth_cam.sh {run|view|probe}
  run    Chạy pipeline, dùng camera đang chạy nếu có.
  view   Mở RViz trên desktop Jetson để xem RGB và aligned depth.
  probe  Qua SSH, lưu dữ liệu camera trong 10 giây và đọc depth ở tâm ảnh.
Chạy run ở một terminal, rồi chạy view hoặc probe ở terminal thứ hai.
HELP
    exit 0
    ;;
  *) printf 'Tham số hợp lệ gồm run, view và probe.\n' >&2; exit 2 ;;
esac

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
source /opt/ros/humble/setup.bash
source install/setup.bash

case "$1" in
  run)
    if pgrep -f '[r]ealsense2_camera_node' >/dev/null; then
      exec ros2 launch fr5_vision_bringup vision_pipeline.launch.py enable_camera:=false
    fi
    exec ros2 launch fr5_vision_bringup vision_pipeline.launch.py
    ;;
  view)
    config="$(ros2 pkg prefix fr5_vision_bringup)/share/fr5_vision_bringup/rviz/camera_only.rviz"
    exec rviz2 -d "$config"
    ;;
  probe)
    output="artifacts/depth-test-$(date +%Y%m%d-%H%M%S)"
    python3 scripts/probe_camera.py --seconds 10 --output "$output"
    printf 'Dữ liệu đã lưu tại %s/%s\n' "$PWD" "$output"
    python3 - "$output/aligned_depth.npy" <<'PY'
import sys
from pathlib import Path

import numpy as np

snapshot = Path(sys.argv[1])
if not snapshot.is_file():
    sys.exit("Chưa nhận được ảnh aligned depth. Hãy kiểm tra camera đang chạy.")
depth = np.load(snapshot, allow_pickle=False)
mm = int(depth[depth.shape[0] // 2, depth.shape[1] // 2])
print(f"Depth ở tâm ảnh: {mm / 1000:.3f} m" if mm else "Tâm ảnh không có depth hợp lệ")
PY
    ;;
esac
