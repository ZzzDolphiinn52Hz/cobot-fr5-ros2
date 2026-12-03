"""Create readable Vietnamese handover docs; no unmeasured PASS claims."""
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
files = {
'README.md': '''# FR5 Vision — Track B

Workspace perception riêng: ROS 2 Humble native trên Jetson, không điều khiển FR5.
Ứng dụng Windows, MotionManager và FAIRINO SDK giữ nguyên. Không self-host web.

## Trạng thái

- 4 packages ament_python đã build trên Jetson ARM64 (9.39 s lần bootstrap).
- 41 synthetic tests đạt trên WSL và Jetson; chưa đồng nghĩa accuracy vật lý.
- Camera thật xác nhận **D435**, không phải D435i, firmware 5.15.1.55, USB 5000 Mbps.
- RGB và aligned depth ~30 FPS trong 60 s. Stability 10 phút đang kiểm thử.
- Runtime detection/localization đang chờ dependency `vision_msgs`; chưa nghiệm thu Track B.
- Physical calibration, độ chính xác đo thước, YOLO/TensorRT, rosbag replay: PENDING.

## Build trên Jetson

Không copy `build/`, `install/`, `log/` giữa x86 và ARM64.

```bash
cd ~/fr5_vision_ws
source /opt/ros/humble/setup.bash
# Nếu IT/operator cho phép apt và package chưa có:
sudo apt-get install -y ros-humble-vision-msgs
# Đã tải source Humble chính thức trong vendor, có thể build không cần sudo:
CMAKE_BUILD_PARALLEL_LEVEL=2 MAKEFLAGS=-j2 colcon build \\
  --base-paths src vendor/vision_msgs_humble/vision_msgs \\
  --symlink-install --parallel-workers 2
source install/setup.bash
colcon test --packages-select fr5_vision_bringup
colcon test-result --verbose
```

Nếu dùng apt `vision_msgs`, không thêm vendor vào build path; chỉ `--base-paths src`.
Không build package vendor RViz plugin không dùng. Không cập nhật kernel/firmware/JetPack.

## Chạy

```bash
source /opt/ros/humble/setup.bash
source ~/fr5_vision_ws/install/setup.bash
ros2 launch fr5_vision_bringup vision_pipeline.launch.py
# Camera-only:
ros2 launch fr5_vision_bringup camera.launch.py
# Khi camera đã chạy, không tạo acquisition thứ hai:
ros2 launch fr5_vision_bringup vision_pipeline.launch.py enable_camera:=false
# Từng node:
ros2 launch fr5_vision_bringup detection.launch.py
ros2 launch fr5_vision_bringup localization.launch.py
# Replay (camera thật phải tắt):
ros2 launch fr5_vision_bringup vision_pipeline.launch.py enable_camera:=false use_sim_time:=true
```

Default: HSV baseline 10 Hz, camera 640×480×30, alignment/sync bật, RViz/pointcloud/IMU/AI tắt.
`enable_ai:=true` bị từ chối vì chưa có model được xác minh.
Namespace/parameters configurable. RViz configs dùng topic/frame mặc định, phải sửa khi đổi namespace.

## Kiểm thử

```bash
python3 scripts/test_offline.py
python3 scripts/supervised_camera_test.py --seconds 600
python3 scripts/performance_probe.py --seconds 1800 --output artifacts/performance-NEW
bash scripts/record.sh 60
bash scripts/replay.sh recordings/BAG 120
```

Không chạy benchmark camera đồng thời nhiều acquisition. Nếu đang có camera, probe dùng
`--use-running-camera`. Camera snapshot/rosbag chỉ lưu local, không public upload.

## Tài liệu

Xem docs/PROJECT_STATUS.md, ENVIRONMENT_REPORT.md, REALSENSE_SETUP.md,
ROS2_VISION_ARCHITECTURE.md, ROS2_TOPIC_REFERENCE.md, OBJECT_DETECTION_GUIDE.md,
DEPTH_LOCALIZATION_GUIDE.md, CAMERA_ROBOT_CALIBRATION_GUIDE.md,
VISION_INTEGRATION_CONTRACT.md, PERFORMANCE_BENCHMARK.md, TRACK_B_REPORT.md.
''',
'docs/ENVIRONMENT_REPORT.md': '''# B1 — Environment Report

Ngày kiểm tra: 2026-12-02; SSH key, không lưu mật khẩu trong source.

| Thành phần | Kết quả quan sát |
|---|---|
| Model | NVIDIA Jetson Orin Nano Engineering Reference Developer Kit Super |
| CPU | aarch64, 6 CPU theo kiểm tra trước |
| Ubuntu | 22.04.5 LTS Jammy |
| L4T | 36.5.0-20260115194252, kernel variant oot |
| JetPack | meta-package nvidia-jetpack chưa được xác nhận; không suy ra exact version từ L4T |
| CUDA | không thấy toolkit /usr/local/cuda* trong kiểm tra; chưa xác minh runtime GPU |
| TensorRT | không thấy Python tensorrt; chưa xác minh GPU inference |
| Python | 3.10.12 |
| ROS | Humble, /opt/ros/humble |
| RAM | 7.4 GiB tổng, ~3.7 GiB available tại thời điểm kiểm tra |
| Swap | 3.7 GiB, ~139 MiB đã dùng |
| NVMe | filesystem 915 GiB, ~855 GiB available |
| OpenCV / NumPy | 4.5.4 / 1.21.5 |
| RealSense wrapper / SDK | 4.59.2 / 2.59.2, từ apt ROS ARM64 |
| pyrealsense2 | không import được; không cần cho ROS baseline |
| cv_bridge / RViz2 | đã cài, cv_bridge 3.2.1, RViz2 11.2.30 |
| vision_msgs | thiếu apt package tại lần kiểm tra; vendor source Humble 4.1.1 đã tải |
| Camera | RealSense D435, USB ID 8086:0b07, firmware 5.15.1.55 |
| USB | SuperSpeed 5000 Mbps qua USB 3 hub |
| Permissions | user trong video/plugdev/render; driver mở camera không sudo |
| udev | chưa thấy rule riêng trong /etc hoặc /lib; stream vẫn mở được, không đổi permission |

`rs-enumerate-devices` có trong /opt/ros/humble/bin sau source setup; chưa chạy khi camera
đang được acquisition process sử dụng để tránh tranh chấp thiết bị.

Không có workspace phù hợp trước khi tạo ~/fr5_vision_ws. Workspace FR5 local giữ nguyên.
Nguồn evidence: artifacts/environment-*.txt, camera-smoke.log, artifacts/live-camera-graph.json.
ROS CLI daemon có graph discovery bất thường; subscriber rclpy và graph inspector trực tiếp
đã thấy camera và topics. Không đổi system network để sửa tạm.
''',
'docs/REALSENSE_SETUP.md': '''# B2 — RealSense RGB-D

Tái dùng ros-humble-realsense2-camera 4.59.2 và ros-humble-librealsense2 2.59.2 đã cài.
Build/runtime SDK versions khớp trong log; camera mở trên ARM64 Jetson hiện tại.
Không lấy latest upstream, không patch kernel hoặc update firmware tự động.

Official wrapper: https://github.com/realsenseai/realsense-ros

```bash
source /opt/ros/humble/setup.bash
ros2 launch realsense2_camera rs_launch.py --show-args
source ~/fr5_vision_ws/install/setup.bash
ros2 launch fr5_vision_bringup camera.launch.py
```

Launch kiểm tra API thực tế trước include. Version này hỗ trợ:
`rgb_camera.color_profile`, `depth_module.depth_profile`, `align_depth.enable`, `enable_sync`.
Cấu hình 640x480x30, RGB8/Z16, color/depth bật, infra/gyro/accel/pointcloud tắt.
Wrapper launch được scoped để không nhận argument của bringup không hỗ trợ.

## Kết quả thực

Driver xác nhận D435 (không IMU), firmware 5.15.1.55, USB type 3.2 và sysfs 5000 Mbps.
60.07 s probe: RGB 29.96 FPS, raw depth 29.81 FPS, aligned depth 29.74 FPS.
CameraInfo color/aligned: 640×480, fx=605.8566, fy=605.4927, cx=329.8083, cy=250.3360;
plumb_bob, D=0. Không hardcode intrinsics này vào node.
Aligned image và CameraInfo dùng camera_color_optical_frame. Raw depth dùng camera_depth_optical_frame.

Một smoke test đầu có `Depth stream start failure`; lần sau 60 s streams đủ.
Không bỏ qua lỗi đầu: cần 10 phút/30 phút ổn định và replug test trước nghiệm thu.
Có warning power_line_frequency range và hardware clock; không tự update firmware để xử lý.

## Headless validation

```bash
python3 scripts/supervised_camera_test.py --seconds 600
python3 scripts/inspect_ros_graph.py --output artifacts/graph-NEW.json
```
Snapshot RGB và raw depth NPY lưu local. Không dựa chỉ vào 'Node Is Up' để PASS.
Kiểm tra count/FPS, max gap, silence, dimensions/frame ID, timestamp, intrinsics.
Visual alignment vật lý cần target có edges rõ; matching dimensions không chứng minh alignment accuracy.
Không đồng thời chạy realsense-viewer, rs-enumerate-devices và ROS acquisition.

Nếu CLI graph rỗng, dùng inspect_ros_graph.py, không đoán camera mất kết nối.
''',
'docs/ROS2_VISION_ARCHITECTURE.md': '''# Kiến trúc ROS 2 Vision

```mermaid
flowchart TD
    USB[RealSense D435 / USB3] --> DRIVER[realsense2_camera]
    DRIVER -->|RGB Image| DET[fr5_object_detection / detect]
    DRIVER -->|Aligned Depth + Color CameraInfo| LOC[fr5_depth_localization / localize]
    DET -->|Detection2DArray + mono16 labels| LOC
    DET -->|Annotated Image| RV[RViz camera-only]
    LOC -->|JSON perception + MarkerArray| RV
    LOC --> FUTURE[Future Track C bridge — not implemented]
    CAL[Measured calibration + held-out validation] -->|optional verified static TF| TF[TF2]
    DRIVER -->|camera subtree TF| TF
```

Publisher gửi message vào topic. Subscriber nhận theo message type và QoS tương thích.
Node detection giữ một pending image, timer xử lý mới nhất 10 Hz, không accumulate unbounded.
Node localization dùng ApproximateTimeSynchronizer queue 5 cho detection/mask/depth/info.
Mask và detections phải cùng exact RGB timestamp; depth/info trong slop 40 ms.

QoS sensor data: best-effort, volatile, bounded depth 5. Camera hiện publish reliable,
transient-local image; subscriber best-effort volatile tương thích nhưng không yêu cầu historic data.
Diagnostics reliable depth 10; TF static do driver publish transient-local.

Launch mô tả process và parameter startup. Bringup giữ camera namespace configurable;
node topics có parameters và YAML, camera acquisition chỉ một process.

Không cần fr5_vision_interfaces custom package khi dùng chuẩn Detection2DArray, Image,
MarkerArray, DiagnosticArray và std_srvs/Trigger. 3D validity-rich contract dùng String JSON
có schema riêng thay vì giả vờ Detection3D pose orientation đã biết.
Visualization configs nằm trong bringup, không thêm package trống để đủ tên.

Giới hạn baseline: frame-local detection IDs, không tracking; JSON chưa là typed custom interface;
không YOLO, không full orientation, không robot-base coordinate output trước calibration.
''',
'docs/ROS2_TOPIC_REFERENCE.md': '''# Topics & Messages

Camera topics **đã thấy trên hệ thống** qua graph inspector rclpy:

| Topic mặc định | Type | Ý nghĩa |
|---|---|---|
| /camera/camera/color/image_raw | sensor_msgs/Image | rgb8 640×480 |
| /camera/camera/color/camera_info | sensor_msgs/CameraInfo | color intrinsics |
| /camera/camera/depth/image_rect_raw | sensor_msgs/Image | 16UC1 raw depth, mm |
| /camera/camera/depth/camera_info | sensor_msgs/CameraInfo | depth intrinsics, không dùng cho aligned RGB |
| /camera/camera/aligned_depth_to_color/image_raw | sensor_msgs/Image | 16UC1 depth aligned RGB |
| /camera/camera/aligned_depth_to_color/camera_info | sensor_msgs/CameraInfo | giống color intrinsics trong probe |
| /tf_static | tf2_msgs/TFMessage | camera subtree static TF |

Topics Vision **đã có implementation, chưa xác nhận runtime**:

| Topic | Type | Notes |
|---|---|---|
| /vision/detections_2d | vision_msgs/Detection2DArray | bbox axis-aligned, score=HSV quality |
| /vision/object_labels | sensor_msgs/Image mono16 | label i ↔ detection i-1 |
| /vision/detection_metadata | std_msgs/String JSON | centroid, 2D angle, quality semantics |
| /vision/debug/annotated_image | sensor_msgs/Image bgr8 | chỉ publish khi frame mới hợp lệ |
| /vision/detections_3d | std_msgs/String JSON | position meters + explicit validity |
| /vision/object_markers | visualization_msgs/MarkerArray | surface spheres, NOT grasp pose |
| /vision/diagnostics | diagnostic_msgs/DiagnosticArray | stale/disconnect/latency |

Services implementation: /vision/get_latest, /vision/get_health (std_srvs/Trigger JSON).
On-demand fresh capture và calibration status typed services: thiết kế future, chưa triển khai.
Không gọi motion API. Marker expire sau 1s và DELETEALL khi stale.

```mermaid
flowchart LR
    C[RGB Image] --> D[Detector]
    D --> A[Detection2DArray]
    D --> M[Label Image]
    A --> L[Localization]
    M --> L
    Z[Aligned Depth] --> L
    I[Color CameraInfo] --> L
    L --> J[Perception JSON]
    L --> V[MarkerArray]
```
''',
'docs/OBJECT_DETECTION_GUIDE.md': '''# B3 — OpenCV Detection

DetectorInterface tách thuật toán khỏi ROS. OpenCVColorDetector:
BGR → HSV → configurable ranges → morphology opening → contours → min area/ROI.
Default red (hai hue ranges), green, blue. Đây là segmentation màu, không object classifier tổng quát.

Quality là contour area / axis-aligned bbox area; không là probability, contract confidence=null.
Centroid tính image moments. minAreaRect angle chỉ 2D image-plane angle (radians), không full 3D orientation.
Bbox message dùng axis-aligned center/theta=0, không ghép centroid với sai bbox convention.
Mask giữ holes bằng AND với threshold mask. Depth sampling dựa trên labels, không chỉ bbox center.

IDs dạng session:frame:index, frame-local, KHÔNG consistent tracking ID giữa các frame.
Không dùng làm identity dài hạn ở robot task planner. Muốn tracking phải thêm associator và tests.

```bash
ros2 run fr5_object_detection detect --ros-args -p processing_hz:=10.0 -p min_area:=300.0
ros2 param get /object_detection colors_json
```
Parameters ROI/colors đọc khi khởi động; thay runtime cần restart node.
ROI [x,y,width,height], [0,0,0,0] nghĩa full frame. HSV ranges cấu hình qua colors_json.

41 synthetic tests và real snapshot đã chạy. Snapshot có các vùng xanh nhưng không chứng minh vật thể demo.
Cần owner đặt vật thể màu đơn giản trên bàn, camera cố định, lighting ổn định; điều chỉnh thresholds theo ảnh thật.
Không vẽ kết quả giả khi disconnect; diagnostic báo ERROR khi không có frame mới.

AI: PENDING hardware versions/model license/classes/data. Không cài PyTorch/CUDA/TensorRT hàng loạt.
''',
'docs/DEPTH_LOCALIZATION_GUIDE.md': '''# B4 — RGB-D 3D Localization

16UC1 từ ROS RealSense quy ước millimeters → ×0.001 meters. 32FC1 nhận meters.
Không dùng SDK depth scale vào ROS image lần nữa. Encoding khác bị reject.
Dimensions phải khớp color CameraInfo; tất cả inputs ở color optical frame.

Segmentation mask → erosion 3×3 → bỏ 0/NaN/Inf/out-of-range → median depth → MAD outlier filter.
Min samples 20, valid fraction 0.35, depth 0.1..3.0 m, max spread 0.05 m.
Median robust khi hơn 50% samples thuộc object surface; không giải quyết mọi reflective/transparent object.

Vị trí là ray qua median pixel của samples valid và median Z; visible surface sample,
không biết geometric object center/TCP/grasp. Deprojection:
X=(u-cx)Z/fx, Y=(v-cy)Z/fy khi D=0. Với distortion hỗ trợ,
OpenCV undistortPoints (plumb_bob/rational) hoặc fisheye (equidistant).
Model unsupported bị reject. optical axes X-right, Y-down, Z-forward.

Timestamp RGB detection/mask exact match. Approximate sync slop 40 ms với depth/info;
mọi timestamp >0, không tương lai, age <=0.5 s, invalid data không giữ latest thành fresh.
use_sim_time được bật khi rosbag replay. QoS sensor-data cho inputs và outputs.

Contract orientation=null, orientation_valid=false; grasp_candidate=null/false.
Sphere quaternion identity chỉ để RViz vẽ sphere, không object orientation.

Tests synthetic: units, NaN/Inf/0, outliers, partial occlusion, deprojection center/edges,
distortion, timestamp mismatch/stale. Physical accuracy PENDING: đo khoảng cách bằng thước
ở nhiều pixel và nhiều bề mặt, lưu reference/estimated/error từng điểm.
Không tuyên bố mm-level accuracy hoặc verified grasp pose.
''',
'docs/CAMERA_ROBOT_CALIBRATION_GUIDE.md': '''# B5 — Eye-to-Hand Calibration Foundation

**Physical calibration: PENDING.** Camera cố định bên ngoài là giả định thiết kế,
owner cần xác nhận mounting. Không điều khiển FR5 hoặc gripper để thu dữ liệu.

## Thu dữ liệu

Cần >=4 correspondences không collinear, tốt hơn >=10 điểm phủ workspace nhiều độ cao.
Mỗi điểm phải có XYZ camera optical (m) và XYZ robot base (m) đo độc lập.
ChArUco target có kích thước square/marker đo thật; charuco.detect_board hỗ trợ OpenCV aruco.
Target pose từ solvePnP chưa cho robot-base pose: phải biết target position trong base.
Không tự tạo robot reference hoặc identity transform.

```bash
ros2 run fr5_camera_calibration calibrate collect --output calibration/training-NEW.yaml
ros2 run fr5_camera_calibration calibrate solve --points calibration/training-NEW.yaml \\
 --output calibration/candidate-NEW.yaml --parent-frame robot_base \\
 --optical-frame camera_color_optical_frame --camera-serial OBSERVED_SERIAL --physical-measurements
ros2 run fr5_camera_calibration calibrate validate --candidate calibration/candidate-NEW.yaml \\
 --heldout-points calibration/heldout-NEW.yaml --output calibration/validated-NEW.yaml \\
 --max-rms-m OWNER_DEFINED_TOLERANCE --max-error-m OWNER_DEFINED_TOLERANCE
```

Tolerances phải finite positive theo risk/accuracy requirements của demo, không chọn để ép PASS.
Held-out points không được trùng training; residual RMS và max error phải nằm threshold.
CLI tạo file exclusive, không ghi đè measured data. Synthetic test data không gắn physical flag.

## Transform convention

T_base_optical ánh xạ P_base = T_base_optical × P_optical.
SVD rigid registration, proper rotation, translation m, quaternion xyzw normalized.
Driver sở hữu camera_link→camera_color_optical_frame. Publisher mới chỉ thêm base→camera_link:
T_base_link = T_base_optical × inverse(T_link_optical), T_link_optical lookup từ driver TF.
Thiếu TF hoặc có path base↔camera trước đó thì reject; không publish duplicate optical child.

```bash
ros2 launch fr5_vision_bringup calibration.launch.py \\
 calibration_file:=PATH_VALIDATED expected_camera_serial:=OBSERVED_SERIAL
```

File YAML: schema/version, parent/optical frames, translation/quaternion, method,
serial, UTC timestamp, training fingerprint, held-out residuals, physical_measurements, valid.
example_pending.yaml dùng null transform và valid=false; không publish được.
Không thể chứng minh thao tác đo vật lý chỉ bằng flag; owner chịu trách nhiệm provenance.
Synthetic tests chứng minh toán học, không chứng minh calibration thực tế.

Camera-only RViz dùng optical frame. Robot calibrated mode chỉ có base khi validated publisher chạy.
Perception JSON hiện vẫn camera frame/calibration_valid=false, chưa transform output sang base.
''',
'docs/VISION_INTEGRATION_CONTRACT.md': '''# Track C Interface Preparation — chưa triển khai bridge

Perception topic String chứa JSON version 1.0; không public REST endpoints.

```json
{
  "schema_version": "1.0",
  "source": "fr5_vision/opencv",
  "frame_id": "camera_color_optical_frame",
  "timestamp": 0.0,
  "timestamp_clock": "ros",
  "calibration_id": null,
  "calibration_valid": false,
  "objects": []
}
```

Ví dụ trên là schema illustration, timestamp=0 không hợp lệ ở runtime. Runtime dùng actual RGB stamp.
Object: object_id frame-local, class_name màu, confidence=null, detection_quality,
position_m nullable, position_semantics=visible_surface_sample, orientation=null,
orientation_valid=false, depth_valid, valid_depth_samples, localization_quality,
reason, grasp_candidate=null, grasp_candidate_valid=false.

Future bridge phải reject stale/invalid/calibration thiếu. SI meters chỉ đổi mm tại FAIRINO boundary,
không cho vision gửi MoveJ/MoveL/Jog/gripper. Không coi surface sample là TCP goal.
ROS timestamp theo /clock khi replay, không mặc định là UTC wall-clock trên Windows.

Services đã có code: get_latest trả success=false khi stale; get_health báo lý do/calibration=false.
Future typed get_calibration_status và detect_on_demand cần semantics freshness/request ID/timeouts;
chưa có actual implementation, không giả thành đã sẵn sàng.

Integration tương lai: Jetson → Vision Bridge → FastAPI → TaskPlanner → RobotService
→ MotionManager → FairinoSDKDriver. Owner approval, validation và independent safety không bị bỏ qua.
''',
'docs/PERFORMANCE_BENCHMARK.md': '''# Performance Benchmark

## Thực đo camera 60.07 s

| Stream | FPS | Payload MiB/s | max callback gap s |
|---|---:|---:|---:|
| RGB | 29.960 | 25.751 | 0.077 |
| Raw depth | 29.811 | 17.216 | 0.260 |
| Aligned depth | 29.741 | 17.041 | 0.104 |

Không timestamp regressions trong probe. Color/aligned nearest timestamp max delta ~33.36 ms.
Snapshot valid-depth ratio raw ~0.834, aligned ~0.823. Không đại diện mọi frame hoặc mọi bề mặt.
Sensor FPS setpoint 30 không thay thế đo thực. Bytes là uncompressed payload, không toàn network overhead.

## Chưa đo

Pipeline 30 phút, detector/localization FPS/latency, CPU/GPU/temp, memory growth,
exact driver dropped-frame counters, sai số đo thước: PENDING.
Camera 10 phút đang chạy, chỉ cập nhật PASS sau result thực.

```bash
python3 scripts/performance_probe.py --seconds 1800 --output artifacts/performance-NEW
```

Probe bounded, resources.jsonl mỗi 5s (RSS process), tegrastats mỗi 1s.
Giữ một camera process, không bật RViz/pointcloud/AI. Analyze memory sau warm-up,
peak temperature, FPS/gaps và diagnostic errors; tránh chỉ nhìn RSS first/last rồi kết luận leak.
Exact sensor frame drops chưa có counter, không đổi callback gaps thành fake dropped-frame count.
''',
'docs/PROJECT_STATUS.md': '''# Project Status — 2026-12-02

| Phase | Implementation | Verification |
|---|---|---|
| B1 | Environment report/script | Jetson inspected; exact JetPack/CUDA/TensorRT pending |
| B2 | Camera launch/probe/RViz configs | 60s RGB-D delivery passed; 10min RUNNING; first startup warning noted |
| B3 | OpenCV detector/node/metadata/annotation | Synthetic + snapshot tested; live ROS runtime pending vision_msgs |
| B4 | Robust depth/localizer/JSON/services/markers | Synthetic tested; live accuracy/runtime pending |
| B5 | Rigid solver/held-out validator/ChArUco helper/static TF | Synthetic tested; physical calibration PENDING |

Build bootstrap: 4 packages PASS on ARM64. Offline pytest: 41 PASS on WSL and Jetson.
colcon test, live ROS serialization, ROS runtime disconnect/replay, 30min benchmark not run yet.
Source vision_msgs 4.1.1 Humble fetched; source build command denied by tool permissions.
Owner can apt install or manually run documented vendor build; no package reinstallation.

Remaining owner physical inputs: camera mounting, demo objects/colors/ROI, measured distance
references, calibration board/reference points, SDK/calibration serial provenance.
No FR5 application edits, no robot motion, no public endpoints, no commit/push, no Track C.
''',
'docs/TRACK_B_REPORT.md': '''# Track B Handover — IN PROGRESS / chưa nghiệm thu

## Đã thực hiện

Tạo workspace local fr5_vision_ws/ và Jetson ~/fr5_vision_ws, sync source riêng.
B1 inspected, existing ROS packages reused. Four ament_python packages build trên ARM64.
41 synthetic tests thực chạy trên cả WSL/Jetson. Real camera 60s RGB/depth/aligned streaming,
CameraInfo/frame IDs/USB/firmware xác nhận. Snapshot baseline chạy, invalid depth trả null.

Modules: fr5_object_detection, fr5_depth_localization, fr5_camera_calibration,
fr5_vision_bringup. Scripts environment/probe/graph/benchmark/snapshot/record/replay/testing.
Không dùng FR5 SDK/MoveIt runtime, không sửa ứng dụng điều khiển robot, không gọi motion APIs.

## Chưa hoàn tất

Live detector/localizer cần vision_msgs dependency; source vendor downloaded nhưng build chưa chạy.
colcon test/result, 10min stability final report, 30min full pipeline, disconnect/replay,
physical localization error, ChArUco real collection, calibration physical, AI: pending.
Không tuyên bố tất cả deliverables PASS khi chưa có evidence.

## Blockers

- sudo SSH cần interactive operator; không truyền password qua tools.
- Tool permission từ chối vendor build và stop camera launch. Không giả đã thành công.
- First smoke had hardware depth startup warning; subsequent stream run worked.
- CLI daemon graph discovery bất thường; direct rclpy inspection worked.
- D435 thực tế không D435i; IMU không có và không cần baseline.
- Camera hiện nhìn scene chưa phải demo objects được owner chốt.

## Next actions

Hoàn tất standard vision_msgs install/build; restart supervised camera safely;
launch detection/localization live, fix ROS-version API errors if any; colcon test;
record short synchronized bag/replay; 30min benchmark; collect independent physical measurements.
Chỉ bàn giao Track B nghiệm thu khi đủ camera-frame localization evidence; không tự chuyển Track C.

File inventory lấy bằng `find src scripts docs calibration models tests -type f`;
không gửi build artifacts x86 sang ARM64. Docs mô tả implementation và limits, code/logs English.
'''
}
for relative, content in files.items():
    path = ROOT/relative
    path.parent.mkdir(parents=True,exist_ok=True)
    if not path.exists():
        path.write_text(content)
