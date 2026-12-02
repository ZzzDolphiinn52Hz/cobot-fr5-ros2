# B1 — Environment Report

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
| vision_msgs | đã build vendor source Humble 4.1.1 trong overlay Jetson |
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
