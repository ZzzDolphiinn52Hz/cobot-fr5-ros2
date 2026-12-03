# R1.11 — Yêu cầu Gateway cho A1/R4

Đề xuất HTTPS API có versioning, xác thực hai đầu hoặc token scoped qua mạng riêng. Windows dùng ROS2Driver chạy làm adapter HTTPS. Jetson giữ ROS graph và thống nhất authority qua executor. Không cần cài ROS trên Windows. Không có endpoint trong R1.

| Nhóm | Capability cần thiết kế |
|---|---|
| Quan sát | Get health, capabilities, robot state, joint states, control mode, execution ownership |
| Planning | Request plan, get planning result, preview trajectory |
| Execution | Request execution với plan ID đã kiểm lại, get command status, cancel execution, request controlled stop khi được xác minh |
| Vision | Get perception objects, calibration status |

Envelope gồm `schema_version`, `robot_id`, `session_id`, `command_id`, `plan_id`, `lease_id`, timestamp, nguồn clock, expiry, freshness và request correlation ID. Pose có `frame_id`, XYZ mét, góc/rate radian và quaternion `xyzw` chuẩn hóa. Không tự suy ra TCP từ điểm bề mặt. Error codes tối thiểu `STALE_STATE`, `PLAN_EXPIRED`, `SCENE_CHANGED`, `LEASE_REQUIRED`, `DENIED`, `CANCEL_PENDING`, `OUTCOME_UNKNOWN`, `UNSUPPORTED_CAPABILITY`.

Plan lưu start state revision, scene version, frame và calibration ID khi áp dụng. Execution là request riêng có lease. Kiểm lại start state/scene, frame và expiry trước mỗi lần nhận lệnh. Plan lỗi thời cần lập kế hoạch lại. Khi gửi lại cùng idempotency key và payload, chỉ trả trạng thái của cùng command, từ chối khác payload. Sau reconnect tra cứu command cũ và tạo session mới khi cần. ACK nhận request, accepted goal, canceled goal và xác nhận stationary là các trạng thái riêng.

Bàn giao thiết kế để đối chiếu với A1 về capability naming, timeout, auth và đơn vị. Chưa có contract chính thức hoặc phối hợp runtime với UI. [Perception schema](../VISION_INTEGRATION_CONTRACT.md) · [Command authority](R1_COMMAND_AUTHORITY_DESIGN.md)

## M1 — Contract telemetry đã triển khai

Prototype v0.1 triển khai health, capabilities và robot state qua REST, kèm WebSocket telemetry. Các yêu cầu planning, execution và lease ở trên vẫn là thiết kế. [Shared Gateway Contract v0.1](M1_GATEWAY_CONTRACT.md)
