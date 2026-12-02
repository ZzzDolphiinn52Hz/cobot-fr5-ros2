# B2 — RealSense RGB-D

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
