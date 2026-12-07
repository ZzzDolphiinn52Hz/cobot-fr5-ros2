# M4.1 — Deterministic Pick & Place

**Live integration ngày 04/12/2026 đạt trên Jetson với GenericSystem.** Package `fr5_task_planner` tái sử dụng TaskPlanner, GraspPlanner và TaskExecutor. Backend GenericSystem cung cấp adapter MoveIt và simulated gripper. Fixture dùng vật ảo trong `base_link`.

## Luồng lập kế hoạch và execution

```mermaid
flowchart LR
    API["Gateway bearer API v0.4"] --> IPC["Unix command IPC"]
    IPC --> Manager["TaskManager · ownership chung M2"]
    Manager --> Planner["TaskPlanner / GraspPlanner"]
    Planner --> Adapter["MoveItAdapter"]
    Adapter --> Plan["MoveGroup plan_only / GetCartesianPath"]
    Manager --> Executor["TaskExecutor"]
    Executor --> Stored["ExecuteTrajectory với native trajectory đã lưu"]
    Executor --> Scene["ApplyPlanningScene + simulated gripper"]
```

Task có chín stage `home → pre_grasp → approach → grasp → lift → transfer → place → release → retreat`. Stage `home` đưa robot về tư thế khớp cố định (SRDF `pos2`, khuỷu gập, tool hướng xuống, đầu tool gần (−0,10, −0,42, 0,20) m trong `base_link`) bằng OMPL với goal theo khớp; nếu robot đã ở đó (sai lệch dưới 0,02 rad) thì stage không có trajectory và không chuyển động. Mọi motion stage phải lập được trước khi trả task plan. Các stage truyền joint end state cho stage kế tiếp. Approach, lift, place và retreat dùng GetCartesianPath với collision checking, bước 5 mm và yêu cầu fraction ≥ 0,999. Pre-grasp và transfer thử đường thẳng GetCartesianPath trước (cùng thông số, nhận khi fraction ≥ 0,999). Nếu không được, chúng dùng OMPL với goal là nghiệm IK lấy seed từ joint state hiện tại, để giữ cùng cấu hình khuỷu và cổ tay. Nếu IK thất bại, goal là pose constraint. OMPL chạy tối đa 10 lần trong khoảng 10 s và giữ đường có tổng độ dài joint-space nhỏ nhất. Log ghi độ dài joint-space của mỗi stage. Top-down quaternion xyzw `[1,0,0,0]`. Trajectory thiếu timing hoặc lệch start state bị từ chối.

Adapter đặt TCP giả định cách `wrist3_link` 0,26 m theo tool +Z (đầu pointer/gripper thật; trước đây 0,16 m). Collision geometry gripper là box 0,06 × 0,06 × 0,06 m, tâm ở tool Z=0,10 m. Vật ảo là cube cạnh 0,04 m, tọa độ pick/place chỉ **tâm cube**. Clearance 0,10 m. Đây là geometry cố định của PoC, cần kiểm tra reachability và collision ở live test.

Planning lấy scene ban đầu, áp scene giả định cho từng stage rồi khôi phục scene trong `finally`, bao gồm world và attachments. RobotState dùng joint state đầu vào từng stage. Những cập nhật planning scene này không gửi action execution. Task giữ reservation để M2 không dispatch motion trong thời gian planning. Nếu restore scene thất bại, reservation vẫn giữ để yêu cầu reconciliation.

Execution gửi native ROS trajectory đã lưu, gồm velocities, accelerations và timing. JSON trajectory chỉ dùng preview. Attach tại grasp chuyển cube từ world sang wrist3_link ở TCP. Release tháo cube và đặt lại ở world tại place. Gripper chỉ đổi state mô phỏng. Freshness/start state còn được kiểm tra trước mỗi motion stage.

## Contract v0.4

Giữ bearer auth cho tất cả route. Các API M1/M2/M3 tiếp tục có cùng schema.

| Route | Request | Response |
|---|---|---|
| POST `/api/v1/tasks/plans` | `{object_id, pick_position_m:[x,y,z], place_position_m:[x,y,z]}` | `{task_plan_id, session_id, status:"planned", expires_at, stages:[{name,trajectory}]}` |
| POST `/api/v1/tasks/executions` | `{task_plan_id, request_id:"UUID"}` | `{execution_id,status,current_stage,completed_stages,error}` |
| GET `/api/v1/tasks/executions/{execution_id}` | — | Snapshot execution cùng các trường trên |
| POST `/api/v1/tasks/executions/{execution_id}/cancel` | Không cần body | Snapshot execution sau yêu cầu hủy |

Mỗi trajectory point là `{time_from_start_sec, positions_rad}`, theo j1–j6. Grasp/release có trajectory rỗng. Status dùng accepted, executing, succeeded, failed, cancel_requested, cancelled và unknown. Task planning HTTP timeout là 140 s.

Task plan hết hạn sau 60 s kể từ lúc lập xong. Feedback cũ từ 1 s hoặc start state lệch quá 0,02 rad trả HTTP 409. Shared `active_id` chặn đồng thời task và execution M2. Lặp request ID cùng plan trả cùng execution. Request ID đã dùng cho plan khác hoặc API M2 bị từ chối. Cache/idempotency là RAM theo phiên backend, tương tự M2.

Không retry tự động. Cancellation chỉ báo cancelled sau kết quả action hoặc khi dừng giữa stage. Nếu task bị hủy, thất bại hoặc outcome unknown, ownership vẫn bị giữ vì scene/gripper có thể đang mang vật. Với PoC, cần kiểm tra log và restart phiên fake để reconciliation trước task mới. Thành công giải phóng ownership.

## Kiểm thử offline ngày 04/12/2026

- **11/11 pytest** cho planner, manager và adapter với ROS interfaces giả lập. Bao gồm state chaining, attach/detach, Cartesian request, scene restore khi path không đủ, plan failure, cancellation trước dispatch, idempotency, ownership, expiry, stale và changed start state.
- Windows FastAPI TestClient chạy đủ bốn task route, kiểm bearer và từ chối request sai. Backend IPC được mock trong phép thử này.
- Kiểm tra cú pháp Python và liên kết tài liệu. Các test này không chứng minh IK, reachability, timing controller hoặc thực thi ROS live.

```bash
PYTHONPATH=src/fr5_task_planner python3 -m pytest -q src/fr5_task_planner/test
```

## Chuẩn bị live GenericSystem

Trong overlay Gateway trên Jetson, build cả planner và Gateway với underlay R2. Giữ nguyên pin vendor từ R2:

```bash
cd ~/telekin-m1
source /opt/ros/humble/setup.bash
source ~/telekin-r2/install/local_setup.bash
colcon build --base-paths ~/fr5_vision_ws/src/fr5_task_planner \
  ~/fr5_vision_ws/src/fr5_gateway --symlink-install
# Thiết lập bind IP và bearer như M1/M2 Quick Start.
bash ~/fr5_vision_ws/scripts/start_gateway.sh
```

Từ PowerShell Windows, nạp bearer vào environment rồi dùng fixture:

```powershell
$jetson = Read-Host 'Jetson development IPv4'
$base = "http://${jetson}:8081"
$headers = @{ Authorization = "Bearer $env:FR5_GATEWAY_TOKEN" }
$body = Get-Content .\src\fr5_task_planner\test\task_fixture.json -Raw
$plan = Invoke-RestMethod -Method Post -Uri "$base/api/v1/tasks/plans" -Headers $headers -ContentType 'application/json' -Body $body -TimeoutSec 145
$plan.stages | Select-Object name
$executionBody = @{ task_plan_id=$plan.task_plan_id; request_id=[guid]::NewGuid().ToString() } | ConvertTo-Json
$execution = Invoke-RestMethod -Method Post -Uri "$base/api/v1/tasks/executions" -Headers $headers -ContentType 'application/json' -Body $executionBody
Invoke-RestMethod -Uri "$base/api/v1/tasks/executions/$($execution.execution_id)" -Headers $headers
# Lặp GET để theo dõi, hoặc yêu cầu hủy:
Invoke-RestMethod -Method Post -Uri "$base/api/v1/tasks/executions/$($execution.execution_id)/cancel" -Headers $headers
```

Trước execute, kiểm tra joint feedback giữ nguyên sau planning và scene đã khôi phục. Sau execute, kiểm tra đủ sáu trajectory, scene attach sau grasp, detach sau release, gripper state và telemetry. Thử request ID lặp, concurrent M2 request, plan hết hạn, stale và cancel ở approach/lift. Chỉ chạy trong namespace GenericSystem đã qua preflight. Fixture tọa độ là đề xuất offline, live planner có thể từ chối nếu không đạt IK/collision; giữ lỗi đó làm evidence thay vì bỏ collision checking.

R2 shutdown debt vẫn theo dõi tại [báo cáo R2](R2_IMPLEMENTATION_REPORT.md). Task live đã đạt với fixture. Các ca task cancel ở từng stage, TF calibration vật lý và nhiều fixture khác chưa được nghiệm thu. Xem [báo cáo live](LIVE_INTEGRATION_REPORT.md).
