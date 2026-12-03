# R1.8 — Ma trận capability

Dựa trên vendor pin `eea6fb85`, SDK pin `24cb86bc` và UI `1137c7fb`. `SUPPORTED_BY_SOURCE` chỉ nói có đường code. `COMPILE_VERIFIED` dành cho kết quả build/link được ghi riêng. `FAKE_HARDWARE_VERIFIED` chưa áp dụng trong R1. Xem [evidence SDK](https://github.com/FAIR-INNOVATION/frcobot_ros2/blob/eea6fb85abd4f3d6beb5913eaab37bf2161a220b/fairino_hardware_v4_0_2/libfairino/include/robot.h) · [command server](https://github.com/FAIR-INNOVATION/frcobot_ros2/blob/eea6fb85abd4f3d6beb5913eaab37bf2161a220b/fairino_hardware_v4_0_2/src/command_server.cpp)

| Capability | SDK/TeleKin hiện tại và đường ROS | Trạng thái R1 |
|---|---|---|
| Connect / Disconnect | UI SDK có vòng đời kết nối, plugin mở/đóng RPC theo lifecycle | SUPPORTED_BY_SOURCE, REQUIRES_HARDWARE_VALIDATION |
| Joint position feedback | SDK đọc độ, plugin export rad qua state interface | SUPPORTED_BY_SOURCE, cần sửa lỗi read/freshness |
| TCP pose feedback | SDK có pose, MoveIt có FK theo model và tool transform | REQUIRES_ADAPTER, REQUIRES_HARDWARE_VALIDATION |
| Flange pose feedback | SDK API riêng, cần đối chiếu frame với tip URDF | REQUIRES_ADAPTER |
| Robot mode | SDK Mode và trạng thái, cần contract phân quyền | REQUIRES_ADAPTER |
| Servo state | Cần định nghĩa tín hiệu trạng thái cùng vendor | REQUIRES_VENDOR_CONFIRMATION |
| Robot fault codes | SDK/command server có state fields, plugin position-only | REQUIRES_ADAPTER |
| MoveJ | Native SDK, ROS path tương ứng cần plan + execute joint goal | SUPPORTED_BY_SOURCE ở SDK, REQUIRES_ADAPTER |
| MoveL | Native SDK. Cartesian planning có động học, collision và time parameterization riêng | REQUIRES_ADAPTER, REQUIRES_HARDWARE_VALIDATION |
| Cartesian pose goal | MoveGroup goal, IK KDL và OMPL | SUPPORTED_BY_SOURCE |
| Joint trajectory execution | FollowJointTrajectory → JTC → position hardware interface | SUPPORTED_BY_SOURCE |
| Joint Jog | SDK start/stop jog ở UI. ROS cần thiết kế adapter riêng | REQUIRES_ADAPTER |
| Cartesian Jog | SDK chọn frame jog. Chưa xác minh MoveIt Servo cho Jetson | REQUIRES_ADAPTER |
| Speed override | Phân biệt scale lúc planning và override khi đang chạy | REQUIRES_VENDOR_CONFIRMATION |
| Stop | SDK StopMotion và legacy Out-of-Band Stop có đường source | REQUIRES_HARDWARE_VALIDATION |
| Cancel execution | Action cancel có trong ROS, xác nhận dừng vật lý cần evidence riêng | SUPPORTED_BY_SOURCE, REQUIRES_HARDWARE_VALIDATION |
| Enable / Disable | SDK RobotEnable, activation ROS không gọi trực tiếp | REQUIRES_ADAPTER |
| Hand-guide / Drag | SDK DragTeachSwitch, cần mode owner và xác nhận thiết bị | REQUIRES_ADAPTER |
| Teach Point | Tầng ứng dụng lưu điểm, cần contract state/frame/units | REQUIRES_ADAPTER |
| Teach Action | Tầng ứng dụng orchestration, cần execution ownership và kết quả từng bước | REQUIRES_ADAPTER |
| Gripper open / close | UI driver có hàm, SDK MoveGripper ở command server:1137–1155. URDF và JTC FR5 chỉ có 6 joint arm | REQUIRES_ADAPTER, REQUIRES_HARDWARE_VALIDATION |
| Gripper position feedback | SDK header robot.h:1692, cần xác nhận model/bus/scale | REQUIRES_VENDOR_CONFIRMATION |
| Gripper grasp confirmation | MotionDone/fault và current có thể là input. Chưa có tiêu chí grasp theo task | UNKNOWN |
| Tool configuration | SDK tool frame và MoveIt attached/tool geometry cần đồng bộ | REQUIRES_ADAPTER |
| Workobject configuration | SDK workobject và ROS TF/planning frame cần mapping | REQUIRES_ADAPTER |

Luồng R2 chỉ dùng mock để kiểm tra trajectory và trạng thái. Gripper thật cần model, bus, trạng thái lỗi và tiêu chí xác nhận nắm trước khi tích hợp.
