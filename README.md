# FR5 Vision — Track B

FR5 Vision chạy pipeline RGB-D trên NVIDIA Jetson Orin Nano để phát hiện vật màu và ước lượng vị trí bề mặt trong hệ tọa độ camera. ROS 2 Humble kết nối RealSense D435, detector OpenCV, localizer và RViz2. Phần điều khiển FR5 nằm trong dự án `cobot-fr5-ui`.

## Mục tiêu

- Thu RGB, depth đã căn theo RGB và thông số nội tại camera.
- Xuất phát hiện 2D, ảnh kiểm tra và vị trí 3D theo mét cùng trạng thái hợp lệ.
- Cho phép kỹ sư chạy thử bằng camera thật hoặc rosbag, kiểm tra dữ liệu cũ và lưu bằng chứng nghiệm thu.
- Chuẩn bị hợp đồng dữ liệu cho Track C và quy trình hiệu chuẩn camera–robot.

B3 và B4 được chủ dự án chấp nhận cho demo với vật đỏ ngày 02/12/2026. Xem phạm vi nghiệm thu trong [PROJECT_STATUS.md](docs/PROJECT_STATUS.md).

## Kiến trúc phần cứng và phần mềm

D435 nối USB 3 với Jetson. Camera phát RGB và depth ở cấu hình mặc định 640 × 480, 30 FPS. Driver căn depth vào hệ pixel RGB. Detector dùng ảnh RGB để tạo bounding box và ảnh nhãn. Localizer kết hợp ảnh nhãn với aligned depth và CameraInfo. RViz2 hiển thị ảnh và các điểm bề mặt.

```mermaid
flowchart LR
    D435["RealSense D435"] -->|USB 3| Driver
    subgraph Jetson["Jetson Orin Nano · ROS 2 Humble"]
        Driver["RealSense ROS driver"]
        Detect["OpenCV HSV detector"]
        Locate["RGB-D localizer"]
        RViz["RViz2"]
        Bag["rosbag2"]
        Driver -->|RGB| Detect
        Driver -->|Aligned depth và CameraInfo| Locate
        Detect -->|Detection2DArray và ảnh nhãn| Locate
        Detect -->|Ảnh annotated| RViz
        Locate -->|MarkerArray| RViz
        Driver -->|RGB-D và CameraInfo| Bag
        Locate -->|Kết quả 3D| Bag
    end
    Locate -.->|JSON perception · tích hợp tương lai| UI["cobot-fr5-ui / Track C"]
```

## Technology stack và phiên bản đã xác nhận

| Thành phần | Phiên bản trên Jetson |
| --- | --- |
| Kiến trúc, OS, BSP | ARM64, Ubuntu 22.04.5 LTS, L4T 36.5.0 |
| ROS / Python | Humble, Python 3.10.12 |
| RealSense ROS / librealsense / firmware D435 | 4.59.2 / 2.59.2 / 5.15.1.55 |
| OpenCV / NumPy | 4.5.4 / 1.21.5 |
| vision_msgs / cv_bridge | 4.1.1 (build từ source Humble) / 3.2.1 |
| RViz2 / rosbag2 | 11.2.30 / 0.15.17 |
| Build và kiểm thử | colcon, ament_python, pytest |
| Cấu hình và trao đổi dữ liệu | YAML, ROS messages, JSON schema 1.0 |

Phiên bản JetPack chính xác, CUDA và TensorRT chưa được xác minh. Xem [báo cáo môi trường](docs/ENVIRONMENT_REPORT.md).

## Cấu trúc repository

```text
.
├── README.md
├── src/
│   ├── fr5_vision_bringup/
│   ├── fr5_object_detection/
│   ├── fr5_depth_localization/
│   └── fr5_camera_calibration/
├── scripts/       # Probe camera, benchmark, ghi và phát rosbag
├── tests/         # Bộ kiểm thử offline
├── docs/          # Kiến trúc, hướng dẫn, trạng thái và báo cáo
├── calibration/   # Ví dụ YAML và dữ liệu hiệu chuẩn cục bộ
└── models/        # Vị trí cho model tương lai
```

`build/`, `install/`, `log/`, `recordings/` và `artifacts/` được tạo khi build hoặc chạy. Bản Jetson hiện có bản source `vision_msgs` trong `vendor/vision_msgs_humble/`.

| ROS 2 package | Vai trò | Điểm khởi chạy |
| --- | --- | --- |
| `fr5_vision_bringup` | Launch, tham số, RViz2 | `vision_pipeline.launch.py`, `camera.launch.py` |
| `fr5_object_detection` | Phân đoạn HSV, bounding box, ảnh nhãn và annotated | `detect` |
| `fr5_depth_localization` | Đồng bộ RGB-D, tính XYZ, xuất JSON và marker | `localize` |
| `fr5_camera_calibration` | Thu cặp điểm, giải và kiểm tra biến đổi, phát TF tĩnh khi hợp lệ | `calibrate`, `publish_calibration` |

## Cài đặt và build

Trên Jetson ARM64 có Ubuntu 22.04 và ROS 2 Humble, đặt checkout tại `~/fr5_vision_ws`. Cài các dependency qua kho ROS Humble đã cấu hình nếu máy còn thiếu:

```bash
sudo apt update
sudo apt install python3-colcon-common-extensions python3-pytest python3-opencv \
  python3-numpy python3-yaml ros-humble-ros-base ros-humble-realsense2-camera \
  ros-humble-cv-bridge ros-humble-message-filters ros-humble-tf2-ros \
  ros-humble-rviz2 ros-humble-rosbag2 \
  ros-humble-vision-msgs
```

Với `vision_msgs` cài bằng apt, build từ `src`:

```bash
cd ~/fr5_vision_ws
source /opt/ros/humble/setup.bash
colcon build --base-paths src --symlink-install --parallel-workers 2
source install/setup.bash
```

Jetson hiện tại đã kiểm chứng phương án build source Humble 4.1.1. Khi dùng bản vendor sẵn có, chạy lệnh build sau với ROS Humble đã nạp:

```bash
CMAKE_BUILD_PARALLEL_LEVEL=2 MAKEFLAGS=-j2 colcon build \
  --base-paths src vendor/vision_msgs_humble/vision_msgs \
  --symlink-install --parallel-workers 2
source install/setup.bash
```

Chọn một nguồn `vision_msgs` khi build. Build trực tiếp trên Jetson và nạp hai file `setup.bash` trong từng terminal ROS mới.

## Khởi động camera và pipeline

Trong terminal đã nạp môi trường, kiểm tra camera trước:

```bash
pgrep -af '[r]ealsense2_camera_node'
```

Chọn một luồng chạy:

| Mục đích | Lệnh |
| --- | --- |
| Chỉ bật camera nếu chưa chạy | `ros2 launch fr5_vision_bringup camera.launch.py` |
| Khởi động camera và pipeline cùng nhau | `ros2 launch fr5_vision_bringup vision_pipeline.launch.py` |
| Chạy pipeline với camera đã bật | `ros2 launch fr5_vision_bringup vision_pipeline.launch.py enable_camera:=false` |

Pipeline mặc định dùng detector HSV ở 10 Hz. Point cloud, RViz và AI mặc định tắt. Terminal khác có thể đọc kết quả 3D:

```bash
ros2 service call /vision/get_latest std_srvs/srv/Trigger '{}'
```

## Xem trong RViz2

Trên desktop Jetson, sau khi nạp môi trường ROS:

```bash
rviz2 -d "$(ros2 pkg prefix fr5_vision_bringup)/share/fr5_vision_bringup/rviz/camera_only.rviz"
```

Dùng fixed frame `camera_color_optical_frame`. Bật **Aligned Depth** trong Displays để xem depth. **Annotated RGB** hiển thị bounding box. **Surface samples** hiển thị điểm vị trí 3D. Khi xem qua SSH, dùng probe trong mục kiểm thử để lấy snapshot.

## Ghi và phát ROS Bag

Ghi trong một terminal khác khi camera và pipeline đang hoạt động:

```bash
bash scripts/record.sh 12
ros2 bag info recordings/bag-YYYYMMDDThhmmssZ
```

Thay tên bag bằng đường dẫn lệnh ghi in ra. Để replay, dùng cùng một ROS domain riêng ở cả hai terminal và nạp môi trường ROS như bước build:

```bash
# Terminal 1
export ROS_DOMAIN_ID=173 ROS_LOCALHOST_ONLY=1
ros2 launch fr5_vision_bringup vision_pipeline.launch.py enable_camera:=false use_sim_time:=true
```

```bash
# Terminal 2
export ROS_DOMAIN_ID=173 ROS_LOCALHOST_ONLY=1
bash scripts/replay.sh recordings/bag-YYYYMMDDThhmmssZ 30
```

Replay phát `/clock` và chuyển output đã ghi sang `/recorded/...` để pipeline tạo kết quả mới. Bag ảnh RGB-D có dung lượng lớn. Bag mẫu dài 10,97 giây chiếm khoảng 539 MiB.

## Kiểm thử

```bash
python3 scripts/test_offline.py
colcon test --packages-select fr5_vision_bringup
colcon test-result --verbose
```

Khi camera đang chạy, lấy snapshot hoặc đo pipeline tối đa 10 phút:

```bash
python3 scripts/probe_camera.py --seconds 10 --output "artifacts/depth-test-$(date +%Y%m%d-%H%M%S)"
python3 scripts/performance_probe.py --seconds 600 --output "artifacts/perf-$(date +%Y%m%d-%H%M%S)"
```

Jetson có `bash docs/test_B3_B4.sh` để kiểm tra nhanh với một vật mẫu. Nhấn Enter sau khi đặt vật, hoặc nhập Z đo bằng thước theo mm để tính sai số. Kết quả được lưu trong `artifacts/b3-b4-*/`.

## Xử lý sự cố

| Triệu chứng | Kiểm tra |
| --- | --- |
| Không tìm thấy package hoặc message | Nạp Humble và overlay trong terminal hiện tại. Kiểm tra `ros2 pkg prefix vision_msgs` và `ros2 pkg prefix fr5_vision_bringup`. |
| Camera báo bận hoặc mất stream | Kiểm tra tiến trình RealSense và kết nối USB 3. Nếu camera đang chạy, khởi động pipeline với `enable_camera:=false`. |
| RViz chậm hoặc trống | Mở trên desktop Jetson. Thử chỉ bật **Aligned Depth**, kiểm tra fixed frame và topic. Dùng probe để phân biệt tốc độ camera với tốc độ hiển thị. |
| Dịch vụ trả `no_fresh_data` | Kiểm tra RGB, aligned depth, CameraInfo và đồng hồ replay. Xem `/vision/diagnostics` hoặc chạy probe để kiểm tra dữ liệu thực nhận. |
| Phát hiện trùng với nền hoặc depth thiếu | Dùng vật mờ, nền ít màu, ánh sáng ổn định. Kiểm tra ROI và HSV trong `src/fr5_vision_bringup/config/detection.yaml` và tham số node. |

## Giới hạn và tích hợp tương lai

Detector mặc định phân đoạn đỏ, xanh lá và xanh dương. ID có phạm vi một frame. XYZ là mẫu bề mặt ở hệ camera, trong đó Z là độ sâu dọc trục quang học. Hiệu chuẩn thực tế, định lượng sai số XYZ, theo dõi vật qua nhiều frame, suy luận TensorRT và tọa độ robot base còn mở.

Track C dự kiến đọc kết quả perception qua Vision Bridge cho `cobot-fr5-ui`. Bridge cần kiểm tra schema, timestamp, frame, trạng thái hợp lệ và phiên bản hiệu chuẩn trước khi chuyển cho bộ lập kế hoạch. Các tác vụ robot dùng giao diện điều khiển của `cobot-fr5-ui`. Xem [hợp đồng dữ liệu](docs/VISION_INTEGRATION_CONTRACT.md), [trạng thái B1–B10](docs/PROJECT_STATUS.md) và [báo cáo Track B](docs/TRACK_B_REPORT.md).
