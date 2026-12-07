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

Đặt một vật đỏ, xanh lá hoặc xanh dương trước camera, với nền ít màu và ánh sáng ổn định.

## 3. Xem ảnh depth và nhận diện trong RViz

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

Trong bảng **Displays**, bật các mục cần xem:

| Mục | Hiển thị |
| --- | --- |
| RGB | Ảnh camera màu |
| Aligned Depth | Ảnh depth đã căn theo RGB |
| Annotated RGB | Bounding box và nhãn màu vật |
| Surface samples | Điểm bề mặt vật đã định vị 3D |

Nếu RViz khựng, thử chỉ bật Aligned Depth, sau đó bật thêm Annotated RGB.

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

Pipeline ở bước 2 đã chạy detection và localization. Mở terminal 3 và chạy:

```bash
cd ~/fr5_vision_ws
source /opt/ros/humble/setup.bash
source install/setup.bash
```

Gọi dịch vụ để đọc kết quả 3D mới nhất:

```bash
ros2 service call /vision/get_latest std_srvs/srv/Trigger '{}'
```

`success=True` báo có bản tin còn mới. Xem `objects` trong JSON để biết những vật đã phát hiện, và xem `depth_valid` của từng vật trước khi đọc `position_m`.

Xem `class_name` để biết màu phát hiện. Khi `depth_valid=true`, `position_m=[X,Y,Z]` là tọa độ bề mặt theo mét trong `camera_color_optical_frame`. Trục X sang phải ảnh, Y xuống dưới, Z hướng ra trước camera. `success=False` và `no_fresh_data` báo chưa có dữ liệu đồng bộ còn mới.

## 6. Dùng script kiểm tra nhanh

Khi pipeline ở bước 2 đang chạy, dùng script B3/B4 trong terminal khác:

```bash
bash ~/fr5_vision_ws/docs/test_B3_B4.sh
```

Đặt riêng một vật màu trong ảnh rồi nhấn Enter để xem nhãn và XYZ. Nếu có Z đo bằng thước theo mm, nhập số đó để xem sai số.

Để lấy snapshot depth 10 giây và đọc depth ở tâm ảnh:

```bash
bash ~/fr5_vision_ws/docs/test_depth_cam.sh probe
```

## 7. Dừng phiên

Nhấn Ctrl+C trong terminal 1 để dừng pipeline do terminal đó tạo. Đóng RViz bằng Ctrl+C trong terminal 2. Nếu pipeline dùng camera đã chạy từ trước với `enable_camera:=false`, dừng camera ở terminal đã khởi động nó.

## 8. Chạy RGB Full HD 1920 × 1080

Dừng pipeline và camera đang chạy bằng Ctrl+C trước khi chọn chế độ này.
Trong terminal 1, khởi động RGB 1920 × 1080 và depth gốc 1280 × 720, cùng 30 FPS:

```bash
source /opt/ros/humble/setup.bash

ros2 launch realsense2_camera rs_launch.py \
  rgb_camera.color_profile:=1920x1080x30 \
  depth_module.depth_profile:=1280x720x30 \
  align_depth.enable:=true \
  enable_sync:=true
```

Giữ terminal 1 mở. Trong terminal 2, chạy detection và localization với camera vừa bật:

```bash
source /opt/ros/humble/setup.bash
source ~/fr5_vision_ws/install/setup.bash

ros2 launch fr5_vision_bringup vision_pipeline.launch.py enable_camera:=false
```

Trong terminal 3 trên desktop Jetson, mở RViz với cấu hình có sẵn:

```bash
source /opt/ros/humble/setup.bash
source ~/fr5_vision_ws/install/setup.bash

rviz2 -d "$(ros2 pkg prefix fr5_vision_bringup)/share/fr5_vision_bringup/rviz/camera_only.rviz"
```

Trong bảng **Displays** bên trái:

1. Đặt **Global Options → Fixed Frame** thành `camera_color_optical_frame`.
2. Bật **RGB** để xem ảnh màu.
3. Bật **Aligned Depth** để xem ảnh depth.
4. Bật **Annotated RGB** để xem bounding box và nhãn màu.
5. Bật **Surface samples** để xem điểm vị trí 3D của vật.

Nếu ảnh trống, mở từng mục ảnh rồi kiểm tra **Topic** và **Reliability Policy**:

| Mục | Topic | Reliability Policy |
| --- | --- | --- |
| RGB | `/camera/camera/color/image_raw` | Best Effort |
| Aligned Depth | `/camera/camera/aligned_depth_to_color/image_raw` | Best Effort |
| Annotated RGB | `/vision/debug/annotated_image` | Best Effort |

Full HD tăng tải xử lý và hiển thị trên Jetson. Nếu RViz chậm, trước tiên chỉ bật **Annotated RGB**, rồi bật thêm **Aligned Depth** khi cần.
Các lệnh Full HD chưa được kiểm thử live trong lần cập nhật tài liệu này.
