# R2 — Khởi động FR5 Fake Hardware

Trên Jetson, giữ Vision overlay ở `~/fr5_vision_ws/install`. Build R2 trong `~/telekin-r2` từ ROS 2 Humble. `motion.repos` ghi upstream và commit đã chốt trong R1. Chỉ checkout hai thư mục cần thiết của vendor:

```bash
mkdir -p ~/telekin-r2/vendor
cd ~/telekin-r2
git clone --filter=blob:none --no-checkout \
  https://github.com/FAIR-INNOVATION/frcobot_ros2.git vendor/frcobot_ros2
git -C vendor/frcobot_ros2 sparse-checkout set fairino_description fairino5_v6_moveit2_config
git -C vendor/frcobot_ros2 checkout --detach eea6fb85abd4f3d6beb5913eaab37bf2161a220b
source /opt/ros/humble/setup.bash
colcon build --base-paths vendor ~/fr5_vision_ws/src/fr5_motion_bringup \
  --symlink-install --parallel-workers 2
```

Nếu đã có bản copy hai package đã pin tại `vendor/` từ phiên audit Jetson, dùng lại và chạy từ lệnh `source`. Kiểm tra `colcon list --base-paths vendor` chỉ có `fairino_description` và `fairino5_v6_moveit2_config`.

## Một phiên cô lập cho cả launch và client

```bash
unshare -Urn bash
ip link set lo up
ip -br link
export ROS_DOMAIN_ID=177 ROS_LOCALHOST_ONLY=1
source /opt/ros/humble/setup.bash
source ~/telekin-r2/install/local_setup.bash
ros2 launch fr5_motion_bringup fake_motion.launch.py
```

`ip -br link` chỉ hiện `lo`. Dùng shell Bash mới trong namespace để chạy cùng launch hoặc chạy launch nền bằng `&` và dùng client trong **chính shell đó**. Có thể thêm `rviz:=true` từ desktop. RViz GUI tùy chọn chưa được kiểm chứng trong R2. Shell SSH khác mặc định ở network namespace khác.

Để chạy tự động thay cho lệnh launch, từ cùng shell đã cách ly và nạp overlay:

```bash
bash ~/fr5_vision_ws/scripts/test_fake_motion.sh motion
```

Để đo ghép Vision, dừng acquisition đang có trước, nạp Vision overlay rồi nạp lại R2 overlay. Script sẽ mở một camera trong cùng namespace:

```bash
source ~/fr5_vision_ws/install/setup.bash
source ~/telekin-r2/install/local_setup.bash
bash ~/fr5_vision_ws/scripts/test_fake_motion.sh combined
```

Lưu số liệu `tegrastats --interval 1000` từ một terminal ngoài namespace. Jetson từ chối phần sampling platform của tegrastats trong user namespace. Test kết thúc và thu hồi các tiến trình do script tạo. Có thể xem log trong `~/fr5_vision_ws/artifacts/r2-*`.

## Kiểm tra thủ công

Chạy khi stack đang hoạt động trong cùng namespace:

```bash
ros2 control list_hardware_components
ros2 control list_controllers
ros2 topic echo --once /joint_states
ros2 action list -t
```

Kỳ vọng `FakeSystem` active, Joint State Broadcaster và `fairino5_controller` active. Launch dừng trước khi tạo node nếu ROS domain, localhost mode, network interfaces hoặc plugin trong expanded URDF sai. Nếu host không cho phép `unshare`, xử lý quyền tạo namespace trước khi thử lại.

[Giới hạn và bằng chứng](R2_IMPLEMENTATION_REPORT.md) · [Benchmark](R2_PERFORMANCE_BENCHMARK.md)
