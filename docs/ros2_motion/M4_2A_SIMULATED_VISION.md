# M4.2a — Simulated Vision Pick & Place

GenericSystem PoC, base `71ea032`. Registry mô phỏng thuộc motion backend, được đọc qua Vision REST/WS hiện có. Registry camera M3 tiếp tục độc lập.

## Gateway contract v0.5

Health và capabilities báo version 0.5. Bearer auth cùng APIs M1–M4.1 được giữ.

| Route | Chức năng |
|---|---|
| GET `/api/v1/vision/objects?source=simulated` | Snapshot mô phỏng v0.5 trong base_link |
| WS `/ws/v1/vision?source=simulated` | Cùng snapshot, khoảng 5 Hz |
| Vision GET/WS với `source=real` hoặc không có tham số | Snapshot camera M3 theo schema v0.3 |
| POST `/api/v1/tasks/plans` | `{"object_id":"sim_red_01","place_position_m":[0.35,-0.2,0.2]}` |
| POST/GET/cancel task execution | Như M4.1 |

Backend resolve pick XYZ theo ID, kiểm tra freshness, validity và availability, ghi revision vào plan và kiểm tra lại trước execute. Từ chối pick XYZ do client cung cấp cho ID mô phỏng. Các ID camera không được resolve thành object mô phỏng.

Snapshot có `source="simulated"`, `frame_id="base_link"`, `calibration_valid=false`, `calibration_id=null`. Mỗi object có ID ổn định, color/class_name, dimensions_m, position_m, orientation_xyzw, base_position_m, state (available/attached), revision. Position là tâm object ảo, `position_semantics="simulated_object_center"`, `depth_valid=false`.

Heartbeat dựa trên joint feedback GenericSystem. Source cũ từ 1 giây, object thiếu, pose/geometry sai hoặc object đang attached bị từ chối. Callback FK trễ không thể ghi đè vị trí sau release nhờ kiểm revision. Registry lưu RAM và khởi tạo lại cùng fake scene khi restart stack.

## Đồng bộ scene và registry

Object đỏ `sim_red_01` là cube cạnh 0,04 m ở `[0.4,0.1,0.2]`. Lần đọc registry hoặc plan đầu tiên khởi tạo collision object trong scene. Grasp cập nhật registry sau khi attach thành công. Khi mang vật, FK wrist3_link và offset TCP 0,16 m tính pose từ joint feedback. Release cập nhật world và registry sau detach thành công. Collision checking giữ bật.

Tái sử dụng tám stage M4.1. Idempotency, expiry, start-state validation và ownership dùng chung M2. Sau cancel/failure/unknown, quyền execution vẫn chặn để reconciliation theo M4.1. Tọa độ mô phỏng không chứng minh calibration vật lý.

## Khởi động Jetson

Build planner và Gateway theo M4.1, sau đó bật nguồn mô phỏng:

```bash
export FR5_SIMULATED_VISION=1
# FR5_GATEWAY_BIND và FR5_GATEWAY_TOKEN theo M1.
bash ~/fr5_vision_ws/scripts/start_gateway.sh
```

Flag này bật nguồn mô phỏng. `FR5_VISION_ENABLED=1` bật riêng relay camera thật. Windows chọn `source=simulated` để xem object mô phỏng.

```powershell
$base = "http://${jetson}:8081"
$headers = @{ Authorization = "Bearer $env:FR5_GATEWAY_TOKEN" }
Invoke-RestMethod "$base/api/v1/vision/objects?source=simulated" -Headers $headers
$body = @{ object_id="sim_red_01"; place_position_m=@(0.35,-0.2,0.2) } | ConvertTo-Json
$plan = Invoke-RestMethod -Method Post "$base/api/v1/tasks/plans" -Headers $headers -ContentType 'application/json' -Body $body
$body = @{ task_plan_id=$plan.task_plan_id; request_id=[guid]::NewGuid().ToString() } | ConvertTo-Json
$execution = Invoke-RestMethod -Method Post "$base/api/v1/tasks/executions" -Headers $headers -ContentType 'application/json' -Body $body
Invoke-RestMethod "$base/api/v1/tasks/executions/$($execution.execution_id)" -Headers $headers
```

## Kết quả — 04/12/2026

- Targeted tests planner/Gateway trên Jetson đạt **28/28**, phủ registry, nguồn thật/mô phỏng, REST/WS, resolve server-side, invalid/stale/missing objects và revision thay đổi.
- Demo live `ef7a3020-c62e-4a5a-bb3a-622ef8d69cab` đạt **succeeded**, đủ tám completed_stages.
- Registry báo attached khi lift/transfer. FK quan sát từ `[0.4000,0.1000,0.2001]` tới khoảng `[0.3528,-0.2011,0.2995]` khi mang vật.
- Sau release, vị trí cuối `[0.35,-0.2,0.2]`, state available, revision 3. GetPlanningScene xác nhận world object ở cùng pose và không còn attached.
- Adapter chỉ chấp nhận kết quả false khi xóa world nếu đọc lại xác nhận object đã biến mất. Nếu object vẫn tồn tại, lỗi tiếp tục chặn workflow.

Đã xác minh một fixture live. Calibration thật, tracking và lấy–đặt theo camera vật lý còn ngoài phạm vi bằng chứng này.
