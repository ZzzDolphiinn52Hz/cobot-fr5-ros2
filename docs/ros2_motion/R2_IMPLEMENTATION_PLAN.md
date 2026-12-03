# Kế hoạch R2 — Fake Hardware

**CONDITIONAL GO.** Chờ chủ dự án nghiệm thu R1. Gate R2 là xác nhận dependency, launch và expanded URDF chỉ cho phép GenericSystem trong môi trường cô lập. Bản SDK vật lý không cần có trong overlay fake.

| Bước | Việc thực hiện sau khi được duyệt | Điều kiện qua |
|---|---|---|
| R2.1 Dependency installation | Lập inventory theo manifest. Giữ các bản Humble ARM64 đã có. Không bật warehouse ở baseline headless. Nếu cần Mongo, kiểm tra candidate và trình package/version trước khi cài | rosdep kiểm được tập package R2, xác minh đầy đủ runtime dependencies |
| R2.2 Vendor source integration | Pin description/config ở `eea6fb85` qua manifest `.repos` hoặc cơ chế tương đương. Chốt quyền phân phối | Checkout tái lập, plugin vật lý nằm ngoài dependency graph mock |
| R2.3 Description validation | Xacro, kiểm SRDF, joint order/limits, mesh, group, tip và YAML keys | j1–j6 khớp tất cả config, no missing mesh, model limit được xác nhận cho mock |
| R2.4 Fake Hardware configuration | Diễn giải plugin duy nhất `mock_components/GenericSystem`, kiểm parsed URDF trước khi cho launch | Từ chối plugin vật lý theo test, fake mode có domain riêng và cô lập mạng robot |
| R2.5 ros2_control bringup | Launch mock Controller Manager, robot_state_publisher | Lifecycle interfaces đúng, không có SDK hoặc kết nối tới Controller Box |
| R2.6 Joint State Broadcaster | Spawn broadcaster trên mock | Joint names/order và timestamps ổn định |
| R2.7 Joint Trajectory Controller | Spawn position-only JTC, đặt tolerance mock và kiểm feedback | Controller active, claims đúng interfaces và nhận action trong test |
| R2.8 MoveIt 2 bringup | Launch move_group headless, kiểm OMPL/KDL/PlanningScene. Tùy chọn RViz để quan sát | Planning-only, plan failure và invalid-goal cases đạt |
| R2.9 Fake smoke | Execute trajectory trên mock, kiểm feedback/result, cancel, stale state, reject plan cũ, duplicate command và reconnect | Goal lifecycle có bằng chứng, mock trạng thái cuối xác định, negative tests từ chối đúng |
| R2.10 Regression | Chạy Vision 41 test, camera smoke, test tải ghép | Báo cáo overlay riêng, Vision hoạt động và số đo được ghi |

Cấu trúc đề xuất `src/fr5_motion_bringup` cho launch mock và guard, `src/fr5_moveit_config` cho cấu hình TeleKin sau đối chiếu, các package Vision hiện tại. `fr5_motion_gateway` thuộc R4. Ghim upstream qua manifest và giữ binary ngoài Git. Preflight R2 kiểm robot description chỉ có đúng một plugin mock, không nạp SDK, không dùng launch vật lý, kiểm domain và network isolation trước khi start. Mỗi phiên lưu config hash, log và kết quả test.

Có thể dùng `ros2 control list_hardware_components`, `ros2 control list_controllers`, `ros2 topic echo --once /joint_states` và `ros2 action list -t` sau khi mock bringup đã được phê duyệt. Mock cho phép kiểm plumbing mà không phụ thuộc firmware FR5. Không chuyển sang R2 từ báo cáo này.
