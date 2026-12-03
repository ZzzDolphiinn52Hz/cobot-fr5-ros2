# M1 — Shared Gateway Contract v0.1

Base URL `http://<jetson-development-ip>:8081`. M1 chỉ cung cấp telemetry từ GenericSystem. Mọi route dưới đây yêu cầu `Authorization: Bearer <shared-token>`, kể cả WebSocket upgrade. REST trả 401 khi xác thực không hợp lệ. WebSocket từ chối upgrade.

| Transport | Route | Response |
|---|---|---|
| GET | `/api/v1/health` | `{"status":"ok","version":"0.1"}`. Server có thể khỏe trong khi feedback stale |
| GET | `/api/v1/capabilities` | `{"schema_version":"0.1","telemetry":true,"planning":false,"execution":false}` |
| GET | `/api/v1/robot/state` | Snapshot theo schema dưới đây |
| WebSocket | `/ws/v1/telemetry` | Snapshot JSON khoảng 10 Hz. Header bearer được gửi lúc upgrade |

```json
{
  "schema_version": "0.1",
  "robot_id": "fr5_primary",
  "session_id": "59d4e213-640b-448f-878d-59207c6d66bc",
  "sequence": 1,
  "timestamp": "2026-12-03T14:00:00.123456789Z",
  "hardware_mode": "fake",
  "connected": true,
  "joint_names": ["j1", "j2", "j3", "j4", "j5", "j6"],
  "joint_positions_rad": [0, 0, 0, 0, 0, 0],
  "robot_state": "unknown",
  "stale": false
}
```

- `session_id` đổi khi HTTP Gateway khởi động lại. `sequence` tăng khi nhận một joint sample mới hơn. Bản tin phát lại cache giữ nguyên sequence và timestamp.
- `timestamp` lấy từ ROS `JointState.header.stamp`, biểu diễn UTC theo system clock của R2 hiện tại. Gateway đánh dấu `stale=true` và `connected=false` khi nguồn hoặc cache đã cũ từ 1 giây. Khi chưa nhận sample, timestamp là `null`, sequence là 0 và positions là `[]`. Khi mất feedback sau khi có dữ liệu, positions giữ giá trị cuối để hiển thị với trạng thái stale.
- Client phải cập nhật `stale` và `connected` trên mỗi frame, kể cả sequence lặp. Sáu vị trí đều là radian, theo tên j1–j6 cố định. `robot_state` hiện là `unknown`.
- Client Windows dùng adapter hoặc client WebSocket hỗ trợ Authorization header. Browser WebSocket API không hỗ trợ tùy chỉnh header này. Token thuộc tiến trình trusted ở Windows và Jetson.
- HTTP/WS v0.1 dùng mạng development riêng, vì bearer qua HTTP chưa mã hóa. Bind đúng địa chỉ LAN đã chọn. Không port forward hoặc định tuyến Gateway ra Internet.

```mermaid
flowchart LR
    subgraph NS["Namespace R2 · loopback only"]
        Fake["GenericSystem"] --> JSB["Joint State Broadcaster"]
        JSB -->|"/joint_states"| R["rclpy relay"]
    end
    R -->|"Unix datagrams · thư mục private"| H["FastAPI / Uvicorn · Jetson LAN IPv4:8081"]
    H -->|"Bearer REST / WebSocket"| W["TeleKin Windows"]
```

ROS spin chạy trong tiến trình relay. Server HTTP giữ cache và phục vụ REST/WS trên event loop riêng. Chỉ relay subscribe DDS. Gateway HTTP không import rclpy và không giữ ROS client. Unix socket dùng đường dẫn cục bộ với directory chỉ user sở hữu truy cập.

[Lệnh khởi động và test](M1_QUICK_START.md) · [FastAPI WebSockets](https://fastapi.tiangolo.com/advanced/websockets/)
