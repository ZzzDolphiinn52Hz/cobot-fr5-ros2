# Trạng thái dự án FR5 Vision

Cập nhật 02/12/2026 theo giờ Jetson (UTC+7). Chủ dự án xác nhận `ACCEPTED` cho B3 và B4 trong phạm vi demo vật đỏ. Các yêu cầu mở ở từng dòng vẫn được theo dõi riêng.

## Quy ước trạng thái

| Trạng thái | Bằng chứng cần có |
| --- | --- |
| `NOT STARTED` | Chưa có triển khai cho milestone hoặc hoạt động tương ứng. |
| `IMPLEMENTED` | Có code hay tài liệu và có đường sử dụng. |
| `AUTOMATED TEST PASSED` | Bộ kiểm thử tự động tương ứng đã chạy đạt. |
| `HARDWARE VERIFIED` | Có kết quả chạy từ thiết bị thật trong phạm vi ghi rõ. |
| `BLOCKED` | Thiếu điều kiện đã nêu để thực hiện bước xác minh tiếp theo. |
| `ACCEPTED` | Chủ dự án xác nhận nghiệm thu theo phạm vi và bằng chứng ghi trong tài liệu. |

Mỗi cột phản ánh một loại bằng chứng. Dấu gạch ngang ở cột tự động hoặc phần cứng nghĩa là chưa có bằng chứng tương ứng. Tiêu chí chưa có dung sai cụ thể cần được chủ dự án chốt trước khi đo.

## B1–B5

| Milestone | Implementation | Automated test | Hardware validation | Kết luận | Giới hạn và blocker | Tiêu chí nghiệm thu | Source và bằng chứng |
| --- | --- | --- | --- | --- | --- | --- | --- |
| B1 — Environment Setup | IMPLEMENTED | AUTOMATED TEST PASSED, 41 test suite trên overlay Jetson | HARDWARE VERIFIED, build native 5 package | HARDWARE VERIFIED | Phiên bản JetPack chính xác, CUDA và TensorRT chưa xác minh cho B8 | Kỹ sư build được overlay ARM64 trên Humble, nạp môi trường và chạy test | [Probe môi trường](../scripts/environment_report.sh), [báo cáo](ENVIRONMENT_REPORT.md) |
| B2 — RGB-D Acquisition | IMPLEMENTED | — | HARDWARE VERIFIED, D435 chạy 600,07 s | HARDWARE VERIFIED | Chưa thử rút cáp trên thiết bị thật. Có cảnh báo khởi động depth ở lần thử đầu | Nhận RGB, raw/aligned depth và CameraInfo đúng kích thước/frame, xác nhận nhịp và timestamp trong phép đo đã định | [Camera launch](../src/fr5_vision_bringup/launch/camera.launch.py), [probe](../scripts/probe_camera.py), [benchmark](PERFORMANCE_BENCHMARK.md) |
| B3 — Object Detection | IMPLEMENTED | AUTOMATED TEST PASSED, HSV và mask qua suite | HARDWARE VERIFIED với D435 và vật đỏ | ACCEPTED, demo vật đỏ | Phân đoạn HSV nhạy với nền và ánh sáng. Cảnh thử có thêm hai vùng xanh. Chưa có thống kê theo nhiều màu và bố trí | Trong demo, phát hiện đúng nhãn đỏ của vật mẫu theo xác nhận chủ dự án | [Thuật toán](../src/fr5_object_detection/fr5_object_detection/detector.py), [node](../src/fr5_object_detection/fr5_object_detection/node.py), [demo](TRACK_B_REPORT.md#kiểm-thử-và-xác-minh-phần-cứng) |
| B4 — 3D Localization | IMPLEMENTED | AUTOMATED TEST PASSED, deprojection, depth invalid, timestamp | HARDWARE VERIFIED với D435 và rosbag | ACCEPTED, demo vật đỏ trong hệ camera | Chưa có số đo thước để tính sai số. Vị trí là mẫu bề mặt. Chưa nghiệm thu X/Y theo dung sai | Vật đỏ có `depth_valid=true`, XYZ hữu hạn theo mét trong `camera_color_optical_frame`. Sau replay, dịch vụ từ chối dữ liệu cũ | [Geometry](../src/fr5_depth_localization/fr5_depth_localization/geometry.py), [node](../src/fr5_depth_localization/fr5_depth_localization/node.py), [demo](TRACK_B_REPORT.md#kiểm-thử-và-xác-minh-phần-cứng) |
| B5 — Camera Calibration | IMPLEMENTED, CLI và publisher TF | AUTOMATED TEST PASSED cho phép giải rigid và kiểm tra held-out | BLOCKED, thiếu cặp điểm thực và dung sai | BLOCKED | Cần xác nhận mount, serial D435, điểm camera/base đo độc lập và tập kiểm tra riêng | Solve và validate với dữ liệu thật, RMS và sai số lớn nhất đạt dung sai đã chốt, phát đúng TF theo serial | [CLI](../src/fr5_camera_calibration/fr5_camera_calibration/cli.py), [solver](../src/fr5_camera_calibration/fr5_camera_calibration/core.py), [hướng dẫn](CAMERA_ROBOT_CALIBRATION_GUIDE.md) |

## B6–B10

| Milestone | Implementation | Automated test | Hardware validation | Kết luận | Giới hạn và blocker | Tiêu chí nghiệm thu | Source và bằng chứng |
| --- | --- | --- | --- | --- | --- | --- | --- |
| B6 — Documentation | IMPLEMENTED | — | Chưa có lần onboarding độc lập trên Jetson | IMPLEMENTED | Cần kỹ sư mới chạy theo README và ghi lại bước còn thiếu | Kỹ sư mới build, bật camera, xem RViz, ghi/phát bag và chạy test theo tài liệu | [README](../README.md), [báo cáo](TRACK_B_REPORT.md) |
| B7 — Object Tracking | NOT STARTED | — | — | NOT STARTED | ID hiện chỉ dùng trong một frame. Chưa có bộ clip và tiêu chí liên kết track | ID ổn định qua các frame trong clip đã chốt, đo ID switches và khôi phục track sau khi che khuất | [Detector hiện tại](../src/fr5_object_detection/fr5_object_detection/node.py) |
| B8 — AI Detection & TensorRT | NOT STARTED | — | BLOCKED, thiếu model và runtime xác minh | BLOCKED | Cần model, class list, giấy phép, dữ liệu kiểm thử và phiên bản JetPack/CUDA/TensorRT | Engine chạy trên Jetson, đo độ đúng theo tập kiểm thử, latency/FPS và tài nguyên đạt ngưỡng đã chốt | [Launch hiện tại](../src/fr5_vision_bringup/launch/vision_pipeline.launch.py), [báo cáo môi trường](ENVIRONMENT_REPORT.md) |
| B9 — Robot Base Frame Localization | NOT STARTED, đã có nền tảng TF ở B5 | — | BLOCKED bởi B5 | BLOCKED | JSON hiện dùng camera frame. Thiếu hiệu chuẩn thật và phép biến đổi output sang robot base | Xuất XYZ đúng frame robot base, đúng timestamp và calibration ID, kiểm tra sai số bằng điểm đo độc lập | [TF publisher](../src/fr5_camera_calibration/fr5_camera_calibration/node.py), [hợp đồng dữ liệu](VISION_INTEGRATION_CONTRACT.md) |
| B10 — Performance & Acceptance | IMPLEMENTED, probe và quy trình ghi evidence | AUTOMATED TEST PASSED, 41/41 suite baseline | HARDWARE VERIFIED một phần, camera 600 s và 10 phút đầu log tài nguyên pipeline | HARDWARE VERIFIED một phần | Lần đo đầy đủ dừng trước thời lượng cấu hình nên thiếu tổng hợp FPS/latency pipeline. Thiếu đo sai số vật lý và thử mất kết nối thật | Hoàn tất probe 600 s với đầy đủ FPS, callback gap, latency quan sát được, tài nguyên và các ca mất dữ liệu. Đối chiếu dung sai và ký biên bản theo phạm vi | [Probe](../scripts/performance_probe.py), [benchmark](PERFORMANCE_BENCHMARK.md), [kiểm thử](../tests/test_baseline.py) |

## Track R — ROS 2 Motion

Cập nhật 03/12/2026. **R1 — Compatibility Audit** đã có báo cáo và bằng chứng kiểm tra trên Jetson, chờ System Architect và Project Owner nghiệm thu. Vision giữ baseline B3/B4 đã chấp nhận. Test Jetson đạt 41/41 trước và sau audit. Camera-only và pipeline live đều có dữ liệu, với bất thường về FPS RGB trong probe và lỗi localizer lúc shutdown được ghi riêng.

- **R2 Fake Hardware — CONDITIONAL GO**, chờ duyệt R1, kiểm cấu hình và cô lập mock.
- **R6 Physical Hardware — NOT AUTHORIZED**. Firmware chưa xác nhận, còn blocker stop/freshness và lifecycle. ARM64 chỉ qua build/link trong workspace audit với SDK cùng mốc.

[Báo cáo R1](ros2_motion/R1_COMPATIBILITY_AUDIT_REPORT.md) · [Kế hoạch R2](ros2_motion/R2_IMPLEMENTATION_PLAN.md)

### R2 — MoveIt 2 & Fake Hardware

**IMPLEMENTED, HARDWARE VERIFIED trên Jetson với GenericSystem**, chờ Joint Architecture Review. Hai lượt chạy xác nhận planning-only, trajectory execution, joint feedback, invalid goal, cancellation và collision check. Vision hồi quy 41/41. Hai tiêu chí còn mở là từ chối planning/execution khi joint state stale và clean shutdown của move_group. Physical hardware vẫn **NOT AUTHORIZED**.

[Báo cáo R2](ros2_motion/R2_IMPLEMENTATION_REPORT.md) · [Quick Start](ros2_motion/R2_QUICK_START.md) · [Benchmark](ros2_motion/R2_PERFORMANCE_BENCHMARK.md)

### M1 — Minimal ROS 2 Gateway

**IMPLEMENTED, VERIFIED với GenericSystem trên Jetson và client Windows.** Gateway REST/WS v0.1 có bearer auth, bind IP development, nhận telemetry một chiều qua Unix socket từ namespace R2. Windows xác nhận joint telemetry khi chuyển động và đánh dấu mất feedback sau 1 giây. ROS graph tiếp tục chạy trong namespace loopback. Scope M1 chỉ telemetry.

**Live integration demo — PASS theo xác nhận của Project Owner.** R2 GenericSystem chạy quỹ đạo j1 tới 0,35 rad rồi trở về 0, Gateway REST/WS hoạt động và Windows kết nối thành công.

[Contract v0.1](ros2_motion/M1_GATEWAY_CONTRACT.md) · [Quick Start và kết quả test](ros2_motion/M1_QUICK_START.md)

### M2 — ROS 2 Motion Gateway

**IMPLEMENTED, VERIFIED với GenericSystem trên Jetson** cho planning-only, execution trajectory được lưu tại server, WebSocket feedback và cancellation. Kiểm tra targeted gồm stale feedback, expired plan, start state thay đổi, request ID trùng và concurrent execution. ROS actions và JTC nằm trong namespace loopback. M1 telemetry schema 0.1 được giữ.

M2 dùng cache RAM cho plan và idempotency trong phiên backend. Sau restart, client phải reconcile outcome và không tự gửi lại execution. Bằng chứng cùng các route nằm trong [Gateway Contract v0.2](ros2_motion/M1_GATEWAY_CONTRACT.md#motion-gateway-v02). Physical hardware tiếp tục **NOT AUTHORIZED**.

### M3 — Vision Gateway

**IMPLEMENTED, OFFLINE TESTED.** Object Registry, REST/WS v0.3, ROS relay và fixture mock đã được chuẩn bị. Ngày 04/12/2026 chạy 4/4 test offline cho registry và telemetry. Kiểm thử live Jetson/RealSense và TF2 còn pending.

[Contract, lệnh chạy và kiểm thử còn lại](ros2_motion/M3_VISION_GATEWAY.md)

### M4.1 — Task Planner

**IMPLEMENTED, LIVE VERIFIED trên GenericSystem ngày 04/12/2026.** TaskPlanner, GraspPlanner và TaskExecutor được nối với MoveIt adapter, simulated gripper, planning scene và task API v0.4. Có 11/11 test offline với mock motion/ROS interfaces cùng Windows HTTP TestClient. Ownership, freshness, expiry, start state và idempotency dùng chung backend M2.

[Contract, kiểm thử và live demo](ros2_motion/M4_1_TASK_PLANNER.md)

### Live Integration — 04/12/2026

M2 planning/execution/cancel đạt. M3 nhận RealSense D435 theo tên thiết bị thực tế, REST và WS ~4,95 Hz, stale/resume đạt. M4.1 hoàn thành đủ tám stage, terminal succeeded, cube được detach ở place. Motion namespace chỉ có loopback. Targeted tests planner/Gateway 21/21. [Kết quả và blocker](ros2_motion/LIVE_INTEGRATION_REPORT.md)

### M4.2a — Simulated Vision Pick & Place

**IMPLEMENTED, LIVE VERIFIED trên GenericSystem.** ID mô phỏng được resolve server-side, scene/registry cập nhật khi attach, FK movement và placement. Demo đủ tám stage succeeded, final pose khớp scene. Targeted tests đạt 28/28. Nguồn thật/mô phỏng tách riêng và calibration mô phỏng luôn false.

[Contract v0.5, lệnh chạy và bằng chứng](ros2_motion/M4_2A_SIMULATED_VISION.md)

### M3 calibration (B5) và M4.2b live-camera pick/place

M3 calibration (B5) and M4.2b live-camera pick/place: LIVE VERIFIED on GenericSystem 2026-12-07 (calibration_id 590e56d2bda06f59, 9-stage plan including Home, camera source live, workbench in MoveIt). Not verified: real robot, real gripper, z accuracy for grasping (7.6 mm z offset observed), M4.3, M5.
