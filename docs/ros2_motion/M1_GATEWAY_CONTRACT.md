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

## Motion Gateway v0.2

Các route M1 và telemetry schema 0.1 giữ nguyên. Health version là `0.2`, capabilities báo `schema_version=0.2`, `hardware_mode=fake`, `telemetry=true`, `planning=true`, `execution=true`. Dùng cùng Authorization bearer cho mọi route.

| Route | Request | Response |
|---|---|---|
| POST `/api/v1/plans` | `{"joint_positions_rad":[0,0,0,0,0,0],"velocity_scaling":0.1}` | `plan_id`, Gateway `session_id`, `status=planned`, `joint_names`, `trajectory` với `time_from_start_sec` và `positions_rad`, `expires_at` UTC |
| POST `/api/v1/executions` | `{"plan_id":"UUID","request_id":"UUID"}` | `execution_id`, `plan_id`, `status`, `error` |
| GET `/api/v1/executions/{execution_id}` | — | Snapshot execution cùng các trường trên |
| POST `/api/v1/executions/{execution_id}/cancel` | Không cần body | Snapshot execution sau yêu cầu cancel |

Planning là plan-only. Executor giữ trajectory từ MoveIt và không nhận trajectory từ client. Joint state nguồn quá 1 giây, plan quá 60 giây, start state lệch quá 0,02 rad và execution khác đang active đều bị từ chối với HTTP 409. Input sai trả 422. Backend không sẵn sàng hoặc timeout trả 503. Sau 503, outcome có thể chưa xác định và client phải truy vấn lại bằng cùng request ID.

Lặp `request_id` với cùng plan trong cùng session trả lại execution đã tạo, kể cả khi execution đã kết thúc. Dùng cùng request ID cho plan khác trả 409. Plan/execution/request map hiện lưu trong RAM và bị xóa khi backend restart. Client phải coi execution chưa có kết quả tại thời điểm restart là `unknown`, đồng thời không tự gửi lại yêu cầu cũ.

Các status gồm `accepted`, `executing`, `succeeded`, `failed`, `cancel_requested`, `cancelled`, `unknown`. `cancel_requested` là yêu cầu đang xử lý. Trong namespace mock độc quyền, executor yêu cầu cancel MoveIt và JTC, chờ kết quả action trước khi báo `cancelled`. Kết quả này phản ánh GenericSystem. Outcome `unknown` giữ chặn execution tiếp theo trong phiên.

HTTP process gọi backend qua Unix stream socket trong cùng private directory với socket telemetry. Cả MoveIt actions lẫn controller cancellation đều ở namespace Fake Hardware. TLS, durable idempotency, scene revision và xác nhận dừng phần cứng thuộc phạm vi sau.

## Task Gateway v0.4

Các route task plan/execute/status/cancel, geometry PoC và quy tắc ownership được mô tả trong [Task Planner v0.4](M4_1_TASK_PLANNER.md#contract-v04). Những API đã có tiếp tục dùng schema tương ứng. Kiểm thử task live GenericSystem đang pending.

## Simulated Vision v0.5

[Contract M4.2a](M4_2A_SIMULATED_VISION.md) bổ sung nguồn `simulated` trên Vision REST/WS và task planning bằng object_id + destination. Health/capabilities báo v0.5. Vision camera thật giữ schema v0.3. Calibration mô phỏng luôn false.
