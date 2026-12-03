# R1.6 — Robot description và joint mapping

So sánh `fairino_description/urdf/fairino5_v6.urdf` ở vendor `eea6fb85` với `assets/fairino_description/urdf/fairino5_v6.urdf` trong UI checkout `1137c7fbdd0527501ad3a2880a93ed673520022c`. `sha256sum` cho cùng SHA `bf875243b954bba414a6fba876272e78deee8defbfa0cfc26b82f6d586bacb9e`. API UI `web_api/routes/robot.py:49–56` đổi vector độ sang radian và gán tên j1–j6 theo index. Dấu và offset dưới đây là quan hệ ở tầng model và chuyển đổi nominal trong source. Cần xác minh mapping với đúng controller và variant vật lý.

| TeleKin | ROS 2 | Index SDK (0-based) | Axis local | Sign nominal | Offset nominal | Unit SDK → ROS | Xác minh |
|---|---|---:|---|---|---|---|---|
| j1 | j1 | 0 | 0 0 1 | + | 0 | deg → rad | SOURCE_REVIEW_ONLY |
| j2 | j2 | 1 | 0 0 1 | + | 0 | deg → rad | SOURCE_REVIEW_ONLY |
| j3 | j3 | 2 | 0 0 1 | + | 0 | deg → rad | SOURCE_REVIEW_ONLY |
| j4 | j4 | 3 | 0 0 1 | + | 0 | deg → rad | SOURCE_REVIEW_ONLY |
| j5 | j5 | 4 | 0 0 1 | + | 0 | deg → rad | SOURCE_REVIEW_ONLY |
| j6 | j6 | 5 | 0 0 1 | + | 0 | deg → rad | SOURCE_REVIEW_ONLY |

| Joint | Origin XYZ m | Origin RPY rad | Min/max rad | Velocity rad/s |
|---|---|---|---|---:|
| j1 | 0 0 0 | 0 0 0 | −3.0543 / 3.0543 | 3.15 |
| j2 | 0 0 0.152 | 1.5708 0 0 | −4.6251 / 1.4835 | 3.15 |
| j3 | −0.425 0 0 | 0 0 0 | −2.8274 / 2.8274 | 3.15 |
| j4 | −0.39501 0 0 | 0 0 0 | −4.6251 / 1.4835 | 3.20 |
| j5 | 0 0 0.1021 | 1.5708 0 0 | −3.0543 / 3.0543 | 3.20 |
| j6 | 0 0 0.102 | −1.5708 0 0 | −3.0543 / 3.0543 | 3.20 |

- Kiểm tra XML thấy 7 visual và 7 collision STL, các path tồn tại. Xacro trên Jetson nạp được model và sáu position interface khớp SRDF/JTC. `joint_limits.yaml` thêm 0,7 rad/s² mỗi joint, velocity/acceleration scaling mặc định 0,1. Giới hạn CMake/YAML/URDF phục vụ planning. Cần lấy safety limits từ controller.
- `fairino5_v6_group` đi từ `base_link` tới `wrist3_link` với KDL. Không có link riêng cho flange/tool/TCP, entry SRDF end effector hay geometry gripper trong model đã xét. Cần chốt transform flange/TCP, payload và collision model trước tích hợp. Cần xác minh V6 thật trước khi dùng giới hạn và mapping của V6.
- SRDF có 11 cặp disabled. Sáu cặp Adjacent chạy dọc chuỗi từ base tới wrist3. Năm cặp Never là base/upperarm, forearm/shoulder, shoulder/wrist1, upperarm/wrist1 và wrist1/wrist3. Cần rà lại khi thêm gripper hoặc vật mang theo.

[URDF:85–450](https://github.com/FAIR-INNOVATION/frcobot_ros2/blob/eea6fb85abd4f3d6beb5913eaab37bf2161a220b/fairino_description/urdf/fairino5_v6.urdf#L85-L450) · [SRDF:12–49](https://github.com/FAIR-INNOVATION/frcobot_ros2/blob/eea6fb85abd4f3d6beb5913eaab37bf2161a220b/fairino5_v6_moveit2_config/config/fairino5_v6_robot.srdf#L12-L49) · [MoveIt config](https://github.com/FAIR-INNOVATION/frcobot_ros2/tree/eea6fb85abd4f3d6beb5913eaab37bf2161a220b/fairino5_v6_moveit2_config/config)
