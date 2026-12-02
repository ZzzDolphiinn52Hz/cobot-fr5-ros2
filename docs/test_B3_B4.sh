#!/usr/bin/env bash
set -eo pipefail

if [[ "${1:-}" == --help ]]; then
    printf '%s\n' 'Chạy: bash ~/fr5_vision_ws/docs/test_B3_B4.sh' \
        'Chọn một vật đỏ, xanh lá hoặc xanh dương. Có thể nhập Z đo bằng thước (mm).' \
        'Script tự in kết quả nhanh và lưu dữ liệu ROS. Ctrl+C để dừng.'
    exit 0
fi

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
source /opt/ros/humble/setup.bash
source install/setup.bash
report="$(mktemp -d "$PWD/artifacts/b3-b4-$(date +%Y%m%d-%H%M%S)-XXXXXX")"
printf 'Kết quả lưu tại %s\n' "$report"

pipeline_pid=
cleanup() {
    if [[ -n "$pipeline_pid" ]] && kill -0 "$pipeline_pid" 2>/dev/null; then
        kill -INT "$pipeline_pid"
        wait "$pipeline_pid" || true
    fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

if ! timeout 5s ros2 service type /vision/get_latest 2>/dev/null | grep -qx 'std_srvs/srv/Trigger'; then
    env --default-signal=INT bash docs/test_depth_cam.sh run > "$report/pipeline.log" 2>&1 &
    pipeline_pid=$!
fi

printf 'Đang chờ dịch vụ localization...\n'
python3 - <<'PY'
import rclpy
from std_srvs.srv import Trigger

rclpy.init()
node = rclpy.create_node('acceptance_wait')
try:
    client = node.create_client(Trigger, '/vision/get_latest')
    if not client.wait_for_service(timeout_sec=25):
        raise SystemExit('Không thấy /vision/get_latest. Kiểm tra pipeline.log.')
finally:
    node.destroy_node()
    rclpy.try_shutdown()
PY

printf '\nĐặt một vật đỏ, xanh lá hoặc xanh dương trước camera. Dọn các vật màu khác khỏi ảnh.\n'
read -r -p 'Nhập Z đo bằng thước (mm), hoặc nhấn Enter để kiểm tra nhanh: ' reference
if [[ -n "$reference" && ! "$reference" =~ ^[1-9][0-9]*$ ]]; then
    printf 'Số đo cần là số nguyên dương theo mm. Tiếp tục kiểm tra nhanh.\n'
    reference=
fi

if timeout 8s ros2 topic echo --once --qos-reliability best_effort \
    /vision/detections_2d vision_msgs/msg/Detection2DArray > "$report/b3.yaml"; then
    python3 - "$report/b3.yaml" <<'PY'
import sys
import yaml

with open(sys.argv[1]) as stream:
    message = next(yaml.safe_load_all(stream))
labels = [item['results'][0]['hypothesis']['class_id']
          for item in message['detections'] if item['results']]
print(f"B3: {len(labels)} vật, nhãn: {', '.join(labels) or 'trống'}. Đối chiếu với màu vật mẫu.")
PY
else
    printf 'B3: Không nhận được bản tin detection trong 8 giây.\n'
fi

python3 - "$report/b4.json" "$reference" <<'PY'
import json
from pathlib import Path
import sys

import rclpy
from std_srvs.srv import Trigger

rclpy.init()
node = rclpy.create_node('acceptance_read_depth')
try:
    client = node.create_client(Trigger, '/vision/get_latest')
    response = None
    if client.wait_for_service(timeout_sec=5):
        future = client.call_async(Trigger.Request())
        rclpy.spin_until_future_complete(node, future, timeout_sec=5)
        if future.done():
            response = future.result()
finally:
    node.destroy_node()
    rclpy.try_shutdown()

data = json.loads(response.message) if response else {}
Path(sys.argv[1]).write_text(json.dumps(data, indent=2) + '\n')
objects = data.get('objects', [])
if not response or not response.success or data.get('frame_id') != 'camera_color_optical_frame':
    print('B4: Chưa có dữ liệu 3D mới trong frame camera.')
elif len(objects) != 1 or not objects[0].get('depth_valid') or objects[0].get('position_m') is None:
    print('B4: Cần đúng một vật có depth hợp lệ để đối chiếu.')
else:
    obj = objects[0]
    x, y, z = obj['position_m']
    print(f"B4: {obj['class_name']}, X={x:.3f} m, Y={y:.3f} m, Z={z:.3f} m")
    if sys.argv[2]:
        print(f"Sai số Z: {abs(z * 1000 - int(sys.argv[2])):.1f} mm")
PY

printf 'Dữ liệu gốc: %s\n' "$report"
