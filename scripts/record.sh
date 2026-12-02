#!/usr/bin/env bash
# Bounded, private recording. Source ROS/workspace first. Topic prefix is configurable.
set -euo pipefail
seconds="${1:-60}"
prefix="${2:-/camera/camera}"
[[ "$seconds" =~ ^[0-9]+$ ]] && (( seconds >= 1 && seconds <= 600 )) || { printf 'Duration must be 1..600 seconds\n' >&2; exit 2; }
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
mkdir -p "$root/recordings"
output="$root/recordings/bag-$(date -u +%Y%m%dT%H%M%SZ)"
[[ ! -e "$output" ]] || exit 2
# Total run <=600 seconds and segment size <=512 MiB. A 60s recording is recommended.
status=0
timeout --signal=INT --kill-after=15s "${seconds}s" ros2 bag record -o "$output" --max-bag-size 536870912 \
  "$prefix/color/image_raw" "$prefix/aligned_depth_to_color/image_raw" "$prefix/color/camera_info" \
  /vision/detections_2d /vision/object_labels /vision/detections_3d /tf /tf_static || status=$?
(( status == 0 || status == 124 )) || exit "$status"
printf 'Recording stopped; inspect with ros2 bag info %s\n' "$output"
