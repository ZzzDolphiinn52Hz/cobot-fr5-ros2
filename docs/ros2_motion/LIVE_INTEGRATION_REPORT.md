# Live integration — 04/12/2026

Baseline `8d977d4`, branch `feature/m4.1-task-planner`. Build native trên Jetson ARM64 trong `~/telekin-m1` với R2 underlay đã có. Hai package `fr5_task_planner` và `fr5_gateway` build thành công. Gateway chạy tại địa chỉ LAN development, port 8081, cùng bearer token lưu riêng ngoài repository.

## Kết quả live

| Phạm vi | Bằng chứng |
|---|---|
| R2 isolation | `nsenter --user --net --preserve-credentials ip -br link` trong namespace controller chỉ trả `lo`. GenericSystem dùng launch preflight R2 |
| M2 | Plan goal j1=0,25 rad, ExecuteTrajectory trả succeeded. Goal khác được hủy qua Gateway, terminal cancelled |
| M3 camera | Driver báo **RealSense D435**, khác tên D435i trong yêu cầu. Vision snapshot có source `fr5_vision/opencv`, ba vùng màu trong scene lúc thử |
| M3 REST/WS | Snapshot fresh, WebSocket 11 frame đo ~4,95 Hz. Khi tạm dừng localizer, stale=true và timestamp/sequence giữ nguyên, sau khi resume trở lại fresh |
| M4.1 planning | Đủ tám stage với 286/41/0/41/161/38/0/38 trajectory points trong lần thành công. Thời lượng planned lần lượt ~28,47/3,94/0/3,92/15,94/3,62/0/3,63 s |
| M4.1 execution | Execution `30724d98-b3e0-4692-b4b5-0aba3c3b05b6` terminal **succeeded**, completed_stages gồm đủ pre_grasp, approach, grasp, lift, transfer, place, release và retreat |
| Scene sau release | Cube nằm trong world tại object pose `[0.35,-0.2,0.2]` m, không còn trong attached objects. Tool geometry giả lập vẫn attached |
| Planning-only | Lập lại task sau execution, joint feedback trước/sau lệch tối đa 0,0 rad |
| Targeted regression | **21/21 passed** trên Jetson, gồm planner và Gateway với ROS underlay và dependency HTTP trong venv |

Fixture đã dùng đúng tọa độ pick `[0.4,0.1,0.2]`, place `[0.35,-0.2,0.2]` trong base_link. Các vị trí này là dữ liệu ảo. Collision checking giữ bật trong pose và Cartesian planning.

## Các lỗi trực tiếp đã sửa

1. Script truyền parameter ROS rỗng `calibration_file:=` khiến vision relay thoát và supervisor dừng cả Gateway. Tham số tùy chọn giờ chỉ được truyền khi có giá trị.
2. Geometry gripper offline chạm wrist2 ở tư thế zero và chạm cube tại cuối approach. Geometry PoC đổi thành box cạnh 0,06 m ở tool Z=0,10 m, TCP offset 0,16 m để có khoảng lắp và khoảng hở.
3. MoveIt có thể giữ cùng object trong world và attached state qua cập nhật scene. Adapter kiểm geometry hiện có, xóa geometry do task sở hữu, áp snapshot, rồi xóa bản world trùng với attached ID. Collision self-contact của cube đã hết, không bỏ qua collision pairs.
4. Lỗi planning được ghi kèm tên stage. Backend ghi traceback vào log khi IPC trả 503 để chẩn đoán lỗi tích hợp.

## Môi trường kiểm thử

System Python thiếu FastAPI khi chạy colcon test Gateway trực tiếp. Targeted suite chạy bằng Python của Gateway venv với HTTPX 0.28.1. Tắt auto-load plugin pytest bên thứ ba vì anyio plugin mới không tương thích pytest hệ thống. Các tests dùng dependency thực của server, không thay source Vision.

```bash
source /opt/ros/humble/setup.bash
source ~/telekin-r2/install/local_setup.bash
source ~/telekin-m1/install/local_setup.bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 ~/telekin-m1/venv/bin/python -m pytest -q \
  ~/fr5_vision_ws/src/fr5_task_planner/test ~/fr5_vision_ws/src/fr5_gateway/test
```

Log runtime và plan preview nằm cục bộ tại `~/telekin-m1/live-integration/`. Token và network configuration riêng không được commit.

## Blocker và giới hạn còn lại

- Physical calibration chưa có nên `calibration_valid=false`, base_position_m của vision vẫn null.
- Lần bật camera có cảnh báo depth stream startup, sau đó pipeline đã cung cấp snapshot và recovery. Chưa nghiệm thu stability camera dài hạn trong lượt này.
- R2 move_group vẫn có vấn đề shutdown đã ghi trong R1/R2. Phiên live hiện tại giữ running.
- Task cancel ở từng stage và nhiều scene/fixture chưa được kiểm thử live trong lượt này. Kết quả tám stage là một lần demo thành công trên GenericSystem.
- Health metadata vẫn báo version 0.2 từ M2. Task endpoints triển khai contract v0.4 và vision snapshot theo v0.3.

[Khởi động và API task](M4_1_TASK_PLANNER.md) · [Contract Gateway](M1_GATEWAY_CONTRACT.md)
