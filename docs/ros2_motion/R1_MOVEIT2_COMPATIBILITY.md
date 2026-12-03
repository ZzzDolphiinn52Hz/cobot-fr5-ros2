# R1.7 — MoveIt 2 trên Humble ARM64

Jetson đã cài MoveIt 2.5.10, moveit_msgs 2.2.3, OMPL planner, KDL và Simple Controller Manager. `apt-cache policy` thấy moveit_py 2.5.10 và MTC core 0.1.3 cho arm64, trạng thái cả hai là Installed (none). Không dùng chúng làm dependency bắt buộc. [Audit môi trường](R1_ENVIRONMENT_AUDIT.md)

MoveIt 2 tính đường đi dựa vào robot model và PlanningScene. PlanningSceneMonitor hợp nhất geometry, TF và robot state. CurrentStateMonitor theo dõi joint states. `move_group` nhận yêu cầu planning, chạy plugin OMPL/KDL, xử lý thời gian trajectory theo pipeline đã cấu hình và chuyển trajectory sang controller qua FollowJointTrajectory. Cần ghi pipeline/adapters thực dùng và kiểm tra timestamp, joint limits và time parameterization ở R2. [move_group](https://moveit.picknik.ai/humble/doc/concepts/move_group.html) · [JTC Humble](https://control.ros.org/humble/doc/ros2_controllers/joint_trajectory_controller/doc/userdoc.html)

ROS 2 Service là yêu cầu và phản hồi. Action hỗ trợ goal kéo dài, feedback, result và yêu cầu cancel. Tách MoveGroup goal ở chế độ chỉ lập kế hoạch khỏi ExecuteTrajectory. Cần giữ goal handle và đối chiếu kết quả action với feedback robot trước khi xác nhận trạng thái cuối.

| Phương án R4 | Compatibility | Complexity và bảo trì | Cancel/kết quả/feedback | Tài nguyên |
|---|---|---|---|---|
| rclpy Action + Service | Import MoveGroup, ExecuteTrajectory, FollowJointTrajectory trên Humble ARM64 thành công | Mức vừa, cần adapter trạng thái goal, timeout và đồng bộ scene | Goal handle cho cancel, trajectory và mã lỗi MoveIt trong result, feedback qua action và controller state | Gateway là tiến trình Python riêng. CPU/RSS cần đo |
| C++ MoveGroupInterface | Có package planning interface 2.5.10, chưa build app | Nhiều CMake/C++ hơn, API planning tiện dụng | Có plan/execute và stop, cần kiểm tra lifecycle và mapping error/cancel chính xác | Có thể giảm overhead adapter, chưa đo |
| moveit_py | Có candidate apt, chưa cài/import/test | Cần xác minh API phiên bản Humble và binary overlay | Chưa xác minh parity cancellation/feedback | Chưa đo |

Đề xuất **rclpy Actions/Services** cho R4 để giữ tách planner và executor, dễ kiểm tra goal ID và tránh dependency binding chưa xác minh. C++ là phương án xem xét nếu benchmark cho thấy giới hạn ở adapter. [ExecuteTrajectory API](https://moveit.picknik.ai/humble/api/html/classmove__group_1_1MoveGroupExecuteTrajectoryAction.html) · [MoveGroupInterface](https://moveit.picknik.ai/humble/api/html/classmoveit_1_1planning__interface_1_1MoveGroupInterface.html)

### Kiểm chứng tĩnh trên Jetson

1. Build được `fairino_description`, `fairino_msgs` và `fairino5_v6_moveit2_config` từ pin `eea6fb85`.
2. Chạy `xacro fairino5_v6_moveit2_config/config/fairino5_v6_robot.urdf.xacro` với ament prefix của hai package cấu hình. XML xác nhận duy nhất `mock_components/GenericSystem` và thứ tự j1–j6 khớp SRDF, ros2 controllers và MoveIt controllers.
3. `MoveItConfigsBuilder(...).to_moveit_configs()` chọn OMPL, import ba action trên thành công. Có warning `load_yaml() directly is deprecated`. `moveit_controllers.yaml` lặp hai key giống nhau `action_ns` và `default`. Cần làm rõ dependency runtime và kiểm tra YAML strict ở R2.
4. Không launch move_group hoặc controller manager trong R1. Fake Hardware mô phỏng phản hồi interface để kiểm tra workflow mà không mở kết nối SDK. Mock phản hồi lý tưởng nên không xác nhận động lực học hoặc dừng thực. [Mock components](https://control.ros.org/humble/doc/ros2_control/hardware_interface/doc/mock_components_userdoc.html)
