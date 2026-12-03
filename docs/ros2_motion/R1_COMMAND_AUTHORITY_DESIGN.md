# R1.10 — Single Command Authority

Trong ROS 2 mode, Jetson xác nhận execution cuối cùng. Windows giữ React/FastAPI, RobotService, MotionManager và ROS2Driver adapter. ROS namespace và ROS_DOMAIN_ID phục vụ tổ chức/discovery. Quyền truy cập cần network isolation và xác thực riêng.

| Nguồn | Quyền đề xuất |
|---|---|
| Web HMI, Teach Action | Gửi intent qua MotionManager và ROS2Driver, lease của operator được kiểm ở Jetson |
| AI/MCP | Gợi ý task qua lớp có kiểm duyệt. Execution theo cùng quyền operator và gateway |
| Vision Task Executor | Tiêu thụ perception, gửi yêu cầu task qua nhánh được cấp quyền |
| RViz MoveIt | Quan sát trong ROS 2 mode vận hành. Công cụ planning/execution chỉ dùng trong fake test đã cô lập |
| ROS Action client | Chỉ executor được cho phép gửi goal tới MoveIt/JTC |
| Teach Pendant | Giữ chức năng manual và safety đúng quy trình vendor. Khi chuyển manual, đóng quyền remote execution |
| Legacy SDK | Chỉ nhận quyền trong legacy mode. ROS 2 physical backend đóng khi lease legacy hoạt động |

Đề xuất mạng ROS riêng bên Jetson, firewall chỉ cho Windows tiếp cận Gateway trên đường quản trị đã xác thực. Controller Box chỉ nhận lưu lượng từ execution authority hợp lệ theo mode. Với nhiều ROS process có mức tin cậy khác nhau, kiểm tra DDS Security/SROS2 ACL cho action, service và controller command topic. Default deny khi thiếu permission. Thử negative cases trong mock, kể cả client trực tiếp trên ROS graph và truy cập command topic thay action.

Chuyển mode cần không có active task hoặc trajectory, xác nhận stationary bằng feedback mới, biết outcome, đóng session cũ, operator xác nhận, sau đó cấp lease mới. Timeout hoặc mất liên lạc chuyển về inhibit và yêu cầu đối chiếu. Không tự fallback sang SDK. Không mở direct SDK command server cùng JTC trong ROS 2 mode.

Đây là thiết kế R1. [Audit stop](R1_STOP_AND_FAILURE_AUDIT.md) · [Contract dự kiến](R1_GATEWAY_REQUIREMENTS.md)
