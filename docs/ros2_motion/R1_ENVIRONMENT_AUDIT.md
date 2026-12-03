# R1.1 — Môi trường Jetson

Đo ngày 03/12/2026 theo giờ UTC+7, checkout Vision `3de5b27`. Cả local và Jetson bắt đầu với `main` sạch. Repo `ZzzDolphiinn52Hz/cobot-fr5-ros2`. Audit ở nhánh local `feature/r1-ros2-compatibility-audit`.

| Thành phần | Quan sát |
|---|---|
| Model và CPU | NVIDIA Jetson Orin Nano Engineering Reference Developer Kit Super, aarch64, 6 CPU |
| Hệ điều hành | Ubuntu 22.04.5 LTS, kernel 5.15.185-tegra, L4T 36.5.0 (OOT) |
| JetPack/CUDA/TensorRT | Không thấy meta-package JetPack, CUDA Toolkit, nvcc hoặc libnvinfer trong kiểm tra. Phiên bản chính xác UNKNOWN |
| Bộ nhớ | 7607 MiB tổng, 4829 MiB available lúc đo. Swap 3803 MiB trên 6 zram, 0 MiB dùng lúc đo |
| Đĩa | NVMe, filesystem 915 GiB, 854 GiB available |
| Power | MAXN_SUPER, mode 2 |
| Toolchain | Python 3.10.12, GCC/G++ 11.4.0, CMake 3.22.1, glibc 2.35, libstdc++ 12.3.0, colcon-core 0.21.3 |
| ROS | Humble, rmw_fastrtps_cpp, 365 package khi nạp Vision overlay |
| Overlay | `/opt/ros/humble` + `~/fr5_vision_ws/install`, gồm 4 package Vision và vendor vision_msgs |
| rosdep | 0.27.0, nguồn mặc định đã khởi tạo |
| Motion | MoveIt 2.5.10, moveit_msgs 2.2.3, controller_manager/ros2_control 2.54.4, ros2_controllers/JTC 2.54.1, xacro 2.1.1 |
| Camera | RealSense wrapper 4.59.2, librealsense 2.59.2, OpenCV 4.5.4, cv_bridge import thành công. USB ID 8086:0b07 xác nhận D435, context thiết kế ghi D435i |
| Cần cân nhắc ở R2 | APT cache ARM64 có MoveIt Task Constructor core 0.1.3 và moveit_py 2.5.10. Cả hai chưa cài |

Evidence `uname -mrs`, `/etc/os-release`, `/etc/nv_tegra_release`, `nproc`, `free -m`, `swapon --show`, `df -h .`, `nvpmodel -q`, `dpkg-query -W`, `apt-cache policy`, `ros2 pkg list | wc -l` và RMW identifier từ rclpy. Workspace audit và output build độc lập với overlay đang dùng. Các lần chạy không thay APT, firmware, kernel, power mode hay shell startup.
