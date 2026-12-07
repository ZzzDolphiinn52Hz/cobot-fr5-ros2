#!/usr/bin/env bash
# Run on the Jetson. Camera + calibration TF + Gateway/MoveIt (GenericSystem) + vision pipeline.
#   scripts/b5_stack.sh status | stop | start | restart
# Processes are found by name, so it also works for ones started in another shell.
# The Gateway token is read from $FR5_TOKEN_FILE and never printed.
set -uo pipefail

REPO="${FR5_REPO:-$HOME/fr5_vision_ws}"
DEMO="${FR5_DEMO_DIR:-$HOME/telekin-m1/demo}"
TOKEN_FILE="${FR5_TOKEN_FILE:-$DEMO/token}"
LOGS="${FR5_LOG_DIR:-/tmp/b5live}"
CALIBRATION="${FR5_CALIBRATION_FILE:-$REPO/calibration_results/2026-12-07/validated.yaml}"
SERIAL="${FR5_CAMERA_SERIAL:-348522075049}"
BIND="${FR5_GATEWAY_BIND:-192.168.10.2}"
PORT=8081

# Pattern for pgrep/pkill -f, one per component.
P_PIPELINE='vision_pipeline.launch.py|lib/fr5_object_detection/detect|lib/fr5_depth_localization/localize'
P_GATEWAY='scripts/start_gateway.sh'
P_CALIB='publish_calibration|calibration.launch.py'
P_CAMERA='realsense2_camera_node|camera.launch.py'

show() {  # name pattern
  local pids
  pids=$(pgrep -f -- "$2" | tr '\n' ' ')
  if [ -n "$pids" ]; then
    printf '%-18s RUNNING  pid %s\n' "$1" "$pids"
  else
    printf '%-18s stopped\n' "$1"
  fi
}

status() {
  show pipeline "$P_PIPELINE"
  show gateway "$P_GATEWAY"
  show calibration "$P_CALIB"
  show camera "$P_CAMERA"
  if ss -ltn 2>/dev/null | grep -q ":$PORT "; then echo "port $PORT        LISTEN"; else echo "port $PORT        closed"; fi
}

any_running() { pgrep -f -- "$P_PIPELINE|$P_GATEWAY|$P_CALIB|$P_CAMERA" >/dev/null; }

stop_one() {  # name signal pattern wait_s
  local name=$1 sig=$2 pattern=$3 wait_s=$4 i
  pgrep -f -- "$pattern" >/dev/null || { echo "$name: not running"; return 0; }
  pkill "-$sig" -f -- "$pattern"
  for ((i = 0; i < wait_s; i++)); do
    pgrep -f -- "$pattern" >/dev/null || { echo "$name: stopped"; return 0; }
    sleep 1
  done
  echo "$name: STILL RUNNING after ${wait_s}s (pid $(pgrep -f -- "$pattern" | tr '\n' ' ')). Not forcing it; investigate or kill it yourself." >&2
  return 1
}

stop() {
  local rc=0
  # Reverse start order. The Gateway needs SIGTERM (a backgrounded shell script ignores SIGINT)
  # and time to take down its isolated MoveIt namespace.
  stop_one pipeline INT "$P_PIPELINE" 15 || rc=1
  stop_one gateway TERM "$P_GATEWAY" 30 || rc=1
  stop_one calibration INT "$P_CALIB" 15 || rc=1
  stop_one camera INT "$P_CAMERA" 15 || rc=1
  return $rc
}

wait_for() {  # description timeout_s command...
  local what=$1 limit=$2 i
  shift 2
  for ((i = 0; i < limit; i++)); do
    "$@" && { echo "ok: $what"; return 0; }
    sleep 1
  done
  echo "TIMEOUT waiting for: $what (see $LOGS)" >&2
  return 1
}

launch() {  # name logfile command...
  local name=$1 log=$2
  shift 2
  setsid nohup "$@" >"$log" 2>&1 </dev/null &
  echo "started $name (log $log)"
}

ros_env() {
  set +u
  source /opt/ros/humble/setup.bash
  source "$REPO/install/local_setup.bash"
  set -u
}

start() {
  if any_running; then
    echo "Something is still running; run '$0 stop' first:" >&2
    status >&2
    return 1
  fi
  [ -r "$TOKEN_FILE" ] || { echo "Token file not readable: $TOKEN_FILE" >&2; return 1; }
  [ -r "$CALIBRATION" ] || { echo "Calibration file not found: $CALIBRATION" >&2; return 1; }
  mkdir -p "$LOGS"
  ros_env

  launch camera "$LOGS/camera.log" ros2 launch fr5_vision_bringup camera.launch.py
  wait_for 'camera node' 40 bash -c 'ros2 node list 2>/dev/null | grep -q "^/camera/camera$"' || return 1
  sleep 3

  launch calibration "$LOGS/calib.log" ros2 launch fr5_vision_bringup calibration.launch.py \
    "calibration_file:=$CALIBRATION" "expected_camera_serial:=$SERIAL"
  wait_for 'calibration TF published' 40 grep -q 'Published validated calibration' "$LOGS/calib.log" || return 1

  # The demo 'run' script reads the token itself and starts MoveIt (GenericSystem) in an isolated namespace.
  (
    cd "$DEMO" || exit 1
    export FR5_TABLE_TOP_Z_M="${FR5_TABLE_TOP_Z_M:--0.014}"
    export FR5_OBJECT_SIZE_M="${FR5_OBJECT_SIZE_M:-0.015,0.030,0.010}"
    export FR5_VISION_ENABLED=1 FR5_SIMULATED_VISION=0
    export FR5_CALIBRATION_FILE="$CALIBRATION" FR5_CAMERA_SERIAL="$SERIAL" FR5_GATEWAY_BIND="$BIND"
    launch gateway "$LOGS/gateway.log" bash ./run
  )
  wait_for "Gateway listening on $PORT" 90 bash -c "ss -ltn | grep -q ':$PORT '" || return 1

  launch pipeline "$LOGS/pipeline.log" ros2 launch fr5_vision_bringup vision_pipeline.launch.py enable_camera:=false
  sleep 8
  pgrep -f -- "$P_PIPELINE" >/dev/null || { echo "pipeline exited; see $LOGS/pipeline.log" >&2; return 1; }
  verify
}

verify() {
  local token
  read -r token <"$TOKEN_FILE"
  printf 'Authorization: Bearer %s' "$token" | curl -s -m 20 -H @- \
    "http://$BIND:$PORT/api/v1/vision/objects?source=real" | python3 -c '
import json, sys
try:
    d = json.load(sys.stdin)
except ValueError:
    sys.exit("no valid JSON from the Gateway")
print("calibration_valid=%s calibration_id=%s stale=%s objects=%d" % (
    d.get("calibration_valid"), d.get("calibration_id"), d.get("stale"), len(d.get("objects", []))))'
  unset token
}

case "${1:-}" in
  status) status ;;
  stop) stop ;;
  start) start ;;
  restart) stop && start ;;
  verify) verify ;;
  *) echo "usage: $0 status|stop|start|restart|verify" >&2; exit 2 ;;
esac
