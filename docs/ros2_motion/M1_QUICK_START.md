# M1 — Chạy Gateway telemetry trên Jetson

Cần overlay R2 đã build tại `~/telekin-r2/install`. Chọn IP giao diện Jetson nối trực tiếp với mạng development Windows. Dừng phiên R2 độc lập nếu đang chạy để dùng một phiên motion duy nhất. [R2 Quick Start](R2_QUICK_START.md)

## Build một lần

```bash
mkdir -p ~/telekin-m1
cd ~/telekin-m1
source /opt/ros/humble/setup.bash
source ~/telekin-r2/install/local_setup.bash
colcon build --base-paths ~/fr5_vision_ws/src/fr5_gateway --symlink-install
python3 -m venv --system-site-packages venv
venv/bin/python -m pip install -r ~/fr5_vision_ws/src/fr5_gateway/requirements.txt
```

Jetson audit thiếu ensurepip. Khi gặp lỗi này, tạo venv với `--without-pip --system-site-packages` và bootstrap pip bên trong venv:

```bash
python3 -m venv --without-pip --system-site-packages venv
curl -fsSL https://bootstrap.pypa.io/get-pip.py -o get-pip.py
venv/bin/python get-pip.py
venv/bin/python -m pip install -r ~/fr5_vision_ws/src/fr5_gateway/requirements.txt
```

## Chạy

```bash
ip -br -4 addr
read -r -p 'Jetson development IPv4: ' FR5_GATEWAY_BIND
read -rs -p 'Shared bearer token: ' FR5_GATEWAY_TOKEN
printf '\n'
export FR5_GATEWAY_BIND FR5_GATEWAY_TOKEN
bash ~/fr5_vision_ws/scripts/start_gateway.sh
```

Gateway mặc định dùng port 8081, khởi động namespace R2 riêng và relay telemetry. Ctrl+C dừng phiên do script tạo. Có thể đặt `FR5_GATEWAY_HOME` và `FR5_R2_HOME` khi workspace nằm ở đường dẫn khác. Không tạo port forwarding.

## Kiểm thử từ Windows

Đặt `FR5_GATEWAY_TOKEN` trong environment của PowerShell bằng cùng giá trị với Jetson. Từ checkout của repo:

```powershell
$jetson = Read-Host 'Jetson development IPv4'
.\scripts\test_gateway_windows.ps1 -BaseUrl "http://${jetson}:8081"
```

Script kiểm REST/WS từ Windows, bao gồm từ chối kết nối thiếu bearer. Có thể dùng `-ObserveMotionAndStale` khi một operator chạy quỹ đạo test GenericSystem và tạm dừng Joint State Broadcaster trong namespace mock, rồi khôi phục broadcaster.

## Kết quả Jetson và Windows

- Colcon build package `fr5_gateway`. Targeted tests **2/2** cho joint order, invalid samples và timestamp/sequence khi stale.
- PowerShell Windows gọi REST và WS qua mạng development. Thiếu bearer bị từ chối. WS đo **10,0 Hz trong 90 frame** khi chạy ca chuyển động và mất feedback.
- JTC trên GenericSystem hoàn thành goal j1 0,35 rad. Windows thấy j1 đổi qua WebSocket. Khi tạm deactivate broadcaster, client nhận `stale=true`, `connected=false` và xác nhận hai snapshot stale giữ timestamp/sequence. Broadcaster được kích hoạt lại.
- Live integration demo ngày 03/12/2026 đã được Project Owner xác nhận hoạt động tốt. Quỹ đạo GenericSystem đưa j1 tới 0,35 rad rồi trở về 0 trong 8 giây, kết quả action SUCCEEDED.
- R2 và Vision giữ code cũ. Hai vấn đề kỹ thuật R2 vẫn theo dõi trong báo cáo R2.

[Contract v0.1](M1_GATEWAY_CONTRACT.md) · [R2 blockers](R2_IMPLEMENTATION_REPORT.md)

## M2 — Thử planning và execution

Dùng cùng lệnh `start_gateway.sh` và bearer token ở trên. PowerShell sau đây tạo plan và thực thi plan đó. Mỗi request execution mới cần UUID riêng.

```powershell
$base = "http://${jetson}:8081"
$headers = @{ Authorization = "Bearer $env:FR5_GATEWAY_TOKEN" }
$planBody = @{ joint_positions_rad = @(0.35,0,0,0,0,0); velocity_scaling = 0.1 } | ConvertTo-Json
$plan = Invoke-RestMethod -Method Post -Uri "$base/api/v1/plans" -Headers $headers -ContentType 'application/json' -Body $planBody
$execBody = @{ plan_id = $plan.plan_id; request_id = [guid]::NewGuid().ToString() } | ConvertTo-Json
$execution = Invoke-RestMethod -Method Post -Uri "$base/api/v1/executions" -Headers $headers -ContentType 'application/json' -Body $execBody
Invoke-RestMethod -Uri "$base/api/v1/executions/$($execution.execution_id)" -Headers $headers
# Để yêu cầu hủy execution đang chạy:
Invoke-RestMethod -Method Post -Uri "$base/api/v1/executions/$($execution.execution_id)/cancel" -Headers $headers
```

Đọc [contract v0.2](M1_GATEWAY_CONTRACT.md#motion-gateway-v02) để xử lý stale state, plan hết hạn, request ID và outcome unknown.
