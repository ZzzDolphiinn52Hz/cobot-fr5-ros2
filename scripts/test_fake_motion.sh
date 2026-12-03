#!/usr/bin/env bash
# Run within an isolated R2 network namespace with both overlays sourced.
set -eo pipefail

mode="${1:-motion}"
case "$mode" in
  motion|combined) ;;
  *) printf 'Usage: %s [motion|combined] [new-results-directory]\n' "$0" >&2; exit 2 ;;
esac
workspace="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
python3 -c 'from fr5_motion_bringup.preflight import require_isolated_network; require_isolated_network()'
if [[ "$mode" == combined ]] && pgrep -f '[r]ealsense2_camera_node'; then
    printf 'Camera is already running. Stop that acquisition before the combined trial.\n' >&2
    exit 2
fi
root="${2:-$workspace/artifacts/r2-$mode-$(date +%Y%m%d-%H%M%S)}"
mkdir -p "$(dirname -- "$root")"
mkdir "$root"
printf 'Results: %s\n' "$root"

pids=()
cleanup() {
    for pid in "${pids[@]}"; do kill -INT "$pid" 2>/dev/null || true; done
    for pid in "${pids[@]}"; do wait "$pid" || true; done
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
env --default-signal=INT ros2 launch fr5_motion_bringup fake_motion.launch.py > "$root/motion.log" 2>&1 &
pids+=("$!")
probe=
if [[ "$mode" == combined ]]; then
    env --default-signal=INT ros2 launch fr5_vision_bringup vision_pipeline.launch.py > "$root/vision.log" 2>&1 &
    pids+=("$!")
    sleep 5
    env --default-signal=INT python3 "$workspace/scripts/performance_probe.py" --seconds 22 \
        --output "$root/vision" > "$root/performance.log" 2>&1 &
    probe=$!
    pids+=("$probe")
fi
timeout 90s python3 -u "$workspace/src/fr5_motion_bringup/test/fake_motion_smoke.py" | tee "$root/smoke.log"
if [[ -n "$probe" ]]; then wait "$probe"; fi
