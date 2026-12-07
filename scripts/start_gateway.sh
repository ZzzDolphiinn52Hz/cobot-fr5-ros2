#!/usr/bin/env bash
# Launch M1 host HTTP and an isolated R2 stack with a one-way ROS relay.
set -eo pipefail

: "${FR5_GATEWAY_BIND:?Set the Jetson private development LAN IPv4 address}"
: "${FR5_GATEWAY_TOKEN:?Set a shared bearer token in the environment}"
gateway_home="${FR5_GATEWAY_HOME:-$HOME/telekin-m1}"
r2_home="${FR5_R2_HOME:-$HOME/telekin-r2}"
source /opt/ros/humble/setup.bash
source "$r2_home/install/local_setup.bash"
source "$gateway_home/install/local_setup.bash"

runtime="$(mktemp -d /tmp/fr5-m1.XXXXXX)"
export FR5_GATEWAY_SOCKET="$runtime/telemetry.sock"
export FR5_MOTION_SOCKET="$runtime/motion.sock"
export FR5_VISION_SOCKET="$runtime/vision.sock"
printf "Vision IPC socket: %s\n" "$FR5_VISION_SOCKET"
pids=()
cleanup() {
    for pid in "${pids[@]}"; do kill -TERM "$pid" 2>/dev/null || true; done
    for pid in "${pids[@]}"; do wait "$pid" || true; done
    rmdir "$runtime" 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
"$gateway_home/venv/bin/python" -c 'from fr5_gateway.server import main; main()' &
server=$!
pids+=("$server")
for _ in {1..50}; do
    [[ -S "$FR5_GATEWAY_SOCKET" ]] && break
    kill -0 "$server" 2>/dev/null || exit 1
    sleep 0.1
done
[[ -S "$FR5_GATEWAY_SOCKET" ]] || { printf 'Gateway socket startup timed out\n' >&2; exit 1; }

env -u FR5_GATEWAY_TOKEN unshare -Urn bash -s <<'INNER' &
set -eo pipefail
ip link set lo up
export ROS_DOMAIN_ID=177 ROS_LOCALHOST_ONLY=1
env --default-signal=INT ros2 launch fr5_motion_bringup fake_motion.launch.py &
motion=$!
env --default-signal=INT python3 -m fr5_gateway.relay &
relay=$!
env --default-signal=INT python3 -m fr5_gateway.motion &
backend=$!
cleanup_inner() {
    kill -INT "$motion" "$relay" "$backend" 2>/dev/null || true
    wait "$motion" || true
    wait "$relay" || true
    wait "$backend" || true
}
trap cleanup_inner EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
wait -n "$motion" "$relay" "$backend"
INNER
isolated=$!
pids+=("$isolated")
if [[ "${FR5_VISION_ENABLED:-0}" == 1 ]]; then
    source "${FR5_VISION_OVERLAY:-$HOME/fr5_vision_ws/install}/local_setup.bash"
    vision_args=(--ros-args -p "base_frame:=${FR5_BASE_FRAME:-base_link}")
    if [[ -n "${FR5_CALIBRATION_FILE:-}" ]]; then
        vision_args+=(-p "calibration_file:=$FR5_CALIBRATION_FILE")
    fi
    if [[ -n "${FR5_CAMERA_SERIAL:-}" ]]; then
        # Inner single quotes keep an all-digit D435 serial a string; unquoted it becomes an INTEGER parameter.
        vision_args+=(-p "camera_serial:='$FR5_CAMERA_SERIAL'")
    fi
    env -u FR5_GATEWAY_TOKEN python3 -m fr5_gateway.vision_relay "${vision_args[@]}" &
    vision=$!
    pids+=("$vision")
fi
wait -n "${pids[@]}"
