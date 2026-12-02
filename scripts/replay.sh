#!/usr/bin/env bash
# Start vision_pipeline with enable_camera:=false use_sim_time:=true separately.
set -euo pipefail
bag="${1:?Usage: replay.sh PATH_TO_BAG [duration_s]}"
seconds="${2:-120}"
[[ "$seconds" =~ ^[0-9]+$ ]] && (( seconds >= 1 && seconds <= 600 )) || exit 2
[[ -d "$bag" ]] || { printf 'Bag directory not found\n' >&2; exit 2; }
status=0
timeout --signal=INT --kill-after=10s "${seconds}s" ros2 bag play "$bag" --clock \
 --remap /vision/detections_2d:=/recorded/detections_2d /vision/object_labels:=/recorded/object_labels /vision/detections_3d:=/recorded/detections_3d || status=$?
(( status == 0 || status == 124 )) || exit "$status"
