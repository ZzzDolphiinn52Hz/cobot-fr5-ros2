# R2 — Báo cáo MoveIt 2 và Fake Hardware

**Đã xác minh luồng planning và execution trên GenericSystem trên Jetson. R2 chờ review, còn hai tiêu chí mở về stale feedback và shutdown của move_group.** Dừng tại R2. Physical hardware vẫn ở trạng thái `NOT AUTHORIZED`.

```mermaid
flowchart LR
    Client["R2 test client"] -->|"MoveGroup plan_only"| MoveIt["move_group · OMPL / KDL"]
    Client -->|"ExecuteTrajectory"| MoveIt
    MoveIt -->|"FollowJointTrajectory"| JTC["Joint Trajectory Controller"]
    JTC --> CM["ros2_control"]
    CM --> Fake["mock_components/GenericSystem"]
    Fake --> JSB["Joint State Broadcaster"]
    JSB -->|"joint_states"| MoveIt
    JSB -->|"joint_states"| RSP["Robot State Publisher"]
```

## Triển khai và kiểm cách ly

- `motion.repos` pin FAIRINO description/config ở `eea6fb85abd4f3d6beb5913eaab37bf2161a220b`. Build chỉ dùng hai package upstream và một package `fr5_motion_bringup` trong `~/telekin-r2/install`. Build Jetson hoàn thành 3 package, khoảng 9 s. Humble underlay dùng MoveIt 2.5.10, ros2_control 2.54.4 và JTC 2.54.1 từ R1.
- Tái sử dụng URDF/Xacro, SRDF, KDL, joint limits, mesh và JTC YAML. Cấu hình controller của MoveIt được override bằng YAML riêng với một `action_ns` và một `default`. Dùng OMPL mặc định. RViz tắt mặc định.
- Host launch không qua preflight. Launch thử trong `unshare -Urn` với network chỉ có `lo`, domain 177, `ROS_LOCALHOST_ONLY=1`. Guard kiểm XML trước khi tạo node, chỉ cho đúng một ros2_control system với GenericSystem và j1–j6 position-only. Runtime kiểm lại `FakeSystem` active và robot description đúng plugin. Build và launch chỉ nạp package fake, không link SDK.
- Kiểm model ở R1 đã xác nhận mesh tồn tại, URDF trùng bản TeleKin và thứ tự j1–j6 khớp SRDF/JTC. Trong R2, controller claims đủ sáu position interface, KDL chạy FK/IK, MoveIt collision check phản ánh obstacle thực sự được thêm vào PlanningScene. [Model audit](R1_ROBOT_MODEL_MAPPING.md) · [Lệnh khởi động](R2_QUICK_START.md)

## Kết quả Jetson

| Ca kiểm | Kết quả |
|---|---|
| Preflight tự động | 2/2 pytest qua colcon, kiểm từ chối network interface ngoài và plugin vật lý |
| Isolation và controller | Launch trên host bị từ chối, hai controller active trong namespace. Bản tin `/joint_states` có đủ sáu joint và giá trị ban đầu 0 rad |
| FK/IK | Khôi phục vị trí tip trong 3 mm sau round trip |
| Pose và joint planning-only | Pose suy từ FK lệch j1 0,15 rad, joint goal lệch j1 0,25 rad. Cả hai tạo trajectory, joint feedback giữ nguyên trong planning |
| Execution | `ExecuteTrajectory` SUCCEEDED, `MoveItErrorCodes.SUCCESS`. j1 thực đo từ GenericSystem 0,254 rad so với goal 0,25 rad trong cả hai cấu hình benchmark |
| Action invalid và planning failure | JTC từ chối tên joint sai tại goal acceptance. Pose ngoài reach trả mã −27 |
| Collision | Thêm box vào vị trí tip khiến state validity chuyển sang false và có contact, sau đó xóa box |
| Cancellation | JTC gửi 14 feedback trong mỗi lượt. Action status CANCELED, result code 0 và j1 giữ khoảng 0,294 rad thay vì chạy hết target |
| Stale state | Tạm deactivate broadcaster làm feedback cũ hơn 1,22 s. MoveIt vẫn trả SUCCESS cho plan-only từ state cache. Kích hoạt lại broadcaster khôi phục feedback mới. Gate từ chối plan/execute trên state cũ còn mở |
| Shutdown và restart | Các tiến trình đã được thu hồi. `move_group` 2.5.10 có lỗi SIGSEGV ở destructor `TrajectoryExecutionManager` khi shutdown sau execution. Lượt launch sau hoạt động lại từ joint zero. Chưa đạt clean shutdown |
| Vision regression | 41/41 pytest offline và 41/41 colcon. Combined run có RGB, aligned depth, annotated và kết quả 3D. Bất thường FPS RGB của probe cũng từng thấy ở R1. Lượt R2 đo đủ các node Vision thoát sạch |
| RViz | Cấu hình tùy chọn có sẵn. R2 đo headless nên GUI chưa được test |

Các test integration chạy bằng `scripts/test_fake_motion.sh motion` và `combined`. Log Jetson trong `~/telekin-r2/results/{motion-measured,combined-measured}/`. [Hiệu năng và phương pháp đo](R2_PERFORMANCE_BENCHMARK.md)

## File thay đổi và giới hạn

- `src/fr5_motion_bringup/` chứa launch, controller override, RViz, kiểm preflight và test integration.
- `motion.repos` và `scripts/test_fake_motion.sh` pin dependency và tái lập hai cấu hình.
- Ba tài liệu R2 và mục Track R trong `docs/PROJECT_STATUS.md` ghi bằng chứng và giới hạn.

GenericSystem phản chiếu position setpoint thành state. Các kết quả này xác minh đường đi ROS và semantics action trên mock. Dừng vật lý, feedback controller thật, giới hạn động lực, mapping TCP và tương thích firmware cần các phase được phê duyệt riêng. Không có triển khai Gateway, ROS2Driver hay R3.
