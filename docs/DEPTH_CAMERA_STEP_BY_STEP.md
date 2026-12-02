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

## 2. Bật camera

```bash
pgrep -af '[r]ealsense2_camera_node'
```

Nếu có dòng chứa PID và tên node, camera đã chạy. Chuyển sang bước 3 hoặc 4.
Nếu không có kết quả, khởi động camera bằng lệnh sau và giữ terminal này mở:

```bash
ros2 launch fr5_vision_bringup camera.launch.py
```

Launch này bật RGB, depth và căn depth theo ảnh RGB. Hai stream dùng cấu hình 640 × 480 ở 30 FPS. Nhấn Ctrl+C trong terminal đã khởi động camera khi muốn dừng nó.

## 3. Xem ảnh depth trong RViz

Mở một terminal **trên desktop Jetson** và nạp lại môi trường:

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

Trong terminal thứ hai, chạy:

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
import numpy as np

depth = np.load(sys.argv[1], allow_pickle=False)
y, x = depth.shape[0] // 2, depth.shape[1] // 2
mm = int(depth[y, x])
if mm:
    print(f"Pixel ({x}, {y}): {mm} mm = {mm / 1000:.3f} m")
else:
    print(f"Pixel ({x}, {y}) không có depth hợp lệ")
PY
```

`python3 -` đọc đoạn Python bên dưới từ terminal và nhận đường dẫn file qua `sys.argv[1]`. Mảng depth được truy cập theo thứ tự hàng, cột `[y, x]`. Với stream D435 `16UC1`, giá trị depth ở đây tính bằng milimét và 0 biểu thị pixel thiếu dữ liệu.

## 5. Chạy thêm detection và localization

Khi camera ở bước 2 đang chạy, mở terminal mới:

```bash
cd ~/fr5_vision_ws
source /opt/ros/humble/setup.bash
source install/setup.bash
ros2 launch fr5_vision_bringup vision_pipeline.launch.py enable_camera:=false
```

`enable_camera:=false` cho pipeline dùng các topic camera hiện có. Để xem kết quả 3D mới nhất, mở terminal khác, nạp lại môi trường như ở bước 1 rồi gọi:

```bash
ros2 service call /vision/get_latest std_srvs/srv/Trigger '{}'
```

`success=True` báo có bản tin còn mới. Xem `objects` trong JSON để biết những vật đã phát hiện, và xem `depth_valid` của từng vật trước khi đọc `position_m`.
