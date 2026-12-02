# Chạy thử RealSense D435 và xem depth trên Jetson

## 1. Chuẩn bị terminal

Từ máy đang dùng, đăng nhập Jetson:

```bash
ssh jetson@192.168.10.2
```

Nếu đang mở terminal trực tiếp trên Jetson, bắt đầu từ lệnh `cd`.

```bash
cd ~/fr5_vision_ws
source /opt/ros/humble/setup.bash
source install/setup.bash
```

- `cd` chuyển vào workspace chứa mã nguồn, script và kết quả đo.
- Lệnh `source` đầu tiên nạp ROS 2 Humble để terminal tìm thấy `ros2`.
- Lệnh `source` thứ hai nạp các package FR5 Vision đã build. Lặp lại hai lệnh này trong mỗi terminal mới.

## 2. Chạy pipeline trong terminal 1

Chạy từng lệnh theo thứ tự. Kiểm tra camera trước:

```bash
pgrep -af '[r]ealsense2_camera_node'
```

Nếu có dòng chứa PID và tên node, camera đã chạy. Chạy lệnh sau để dùng lại camera đó:

```bash
ros2 launch fr5_vision_bringup vision_pipeline.launch.py enable_camera:=false
```

Nếu không có kết quả, dùng lệnh sau để khởi động camera cùng detection và localization:

```bash
ros2 launch fr5_vision_bringup vision_pipeline.launch.py
```

Chọn đúng một lệnh launch. Hai nhánh tương ứng với chế độ `run` của script.
Nếu đã chạy script ở chế độ `run`, chuyển thẳng sang bước 3 hoặc 4.
Giữ terminal 1 mở. Nhấn Ctrl+C trong terminal đó khi muốn dừng pipeline.

## 3. Xem ảnh depth trong RViz

Trong terminal 2 **trên desktop Jetson**, nạp lại môi trường:

```bash
cd ~/fr5_vision_ws
source /opt/ros/humble/setup.bash
source install/setup.bash
```

Tìm thư mục cài đặt package rồi mở cấu hình RViz có sẵn:

```bash
ros2 pkg prefix fr5_vision_bringup
rviz_config="$(ros2 pkg prefix fr5_vision_bringup)/share/fr5_vision_bringup/rviz/camera_only.rviz"
rviz2 -d "$rviz_config"
```

- `ros2 pkg prefix` in đường dẫn cài đặt package.
- Dòng gán `rviz_config` ghép đường dẫn đó với file cấu hình.
- `rviz2 -d` mở RViz và nạp file cấu hình.

Camera phát các topic sau:

| Dữ liệu | Topic |
| --- | --- |
| Ảnh RGB | `/camera/camera/color/image_raw` |
| Depth thô theo camera depth | `/camera/camera/depth/image_rect_raw` |
| Depth đã căn theo RGB, có sẵn trong RViz | `/camera/camera/aligned_depth_to_color/image_raw` |

Ảnh depth trong RViz giúp quan sát hình dạng và vùng có dữ liệu. Dùng bước 4 để đọc giá trị theo mét tại một pixel.

## 4. Đọc depth qua SSH

Nếu dùng SSH, chọn bước này để xem một giá trị depth theo mét. Trong terminal 2, chạy:

```bash
cd ~/fr5_vision_ws
source /opt/ros/humble/setup.bash
source install/setup.bash
output="artifacts/depth-test-$(date +%Y%m%d-%H%M%S)"
python3 scripts/probe_camera.py --seconds 10 --output "$output"
ls "$output"
```

- Dòng `output=` đặt thư mục kết quả theo ngày giờ.
- Probe đăng ký các topic của camera đang chạy trong 10 giây và lưu snapshot.
- `ls` liệt kê các file đã lưu. `color.png` là ảnh RGB, `aligned_depth.npy` chứa giá trị depth theo pixel, và `camera_probe.json` chứa thống kê stream.

Chạy đoạn sau trong cùng terminal để đọc pixel giữa ảnh:

```bash
python3 - "$output/aligned_depth.npy" <<'PY'
import sys
from pathlib import Path

import numpy as np

snapshot = Path(sys.argv[1])
if not snapshot.is_file():
    sys.exit("Chưa nhận được ảnh aligned depth. Hãy kiểm tra camera đang chạy.")
depth = np.load(snapshot, allow_pickle=False)
y, x = depth.shape[0] // 2, depth.shape[1] // 2
mm = int(depth[y, x])
if mm:
    print(f"Pixel ({x}, {y}): {mm} mm = {mm / 1000:.3f} m")
else:
    print(f"Pixel ({x}, {y}) không có depth hợp lệ")
PY
```

`python3 -` đọc đoạn Python bên dưới từ terminal và nhận đường dẫn file qua `sys.argv[1]`. Mảng depth được truy cập theo thứ tự hàng, cột `[y, x]`. Với stream D435 `16UC1`, giá trị depth ở đây tính bằng milimét và 0 biểu thị pixel thiếu dữ liệu.

## 5. Đọc kết quả localization khi cần

Pipeline ở bước 2 đã chạy detection và localization. Trong một terminal đã nạp
môi trường như bước 1, gọi dịch vụ để đọc kết quả 3D mới nhất:

```bash
ros2 service call /vision/get_latest std_srvs/srv/Trigger '{}'
```

`success=True` báo có bản tin còn mới. Xem `objects` trong JSON để biết những vật đã phát hiện, và xem `depth_valid` của từng vật trước khi đọc `position_m`.
