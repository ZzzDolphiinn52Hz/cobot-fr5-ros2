# M3 — Vision Gateway v0.3

Gateway nhận `/vision/detections_3d` từ Vision Pipeline qua relay ROS trên Jetson và Unix datagram socket riêng. ROS graph Vision dùng môi trường và domain của pipeline đang chạy. Motion vẫn hoạt động trong namespace loopback R2. HTTP/WS process giữ snapshot mới nhất và không cần ROS.

## Contract

- `GET /api/v1/vision/objects` và `WS /ws/v1/vision` dùng cùng bearer authorization của M1, trả cùng schema v0.3. WS phát mỗi 0,2 s.
- `sequence` tăng khi nhận snapshot có timestamp nguồn mới. Snapshot cũ hoặc trùng không thay timestamp. `stale=true` sau 1 giây không có snapshot mới. Khi startup chưa có dữ liệu, timestamp, frame và source là null, objects rỗng.
- `position_m` là surface sample trong `frame_id`. `object_id` chỉ có ý nghĩa trong frame. Khi depth không hợp lệ, position là null. Mock có `source=mock`.
- TF và calibration là tùy chọn. Relay chỉ xuất `base_position_m` khi file calibration vật lý hợp lệ, serial khớp, frame khớp, TF tại timestamp ảnh tồn tại và transform TF khớp calibration file. Khi thiếu điều kiện, `calibration_valid=false` và base position là null. Snapshot stale không chứa base position có thể dùng như dữ liệu mới.

## Khởi động trên Jetson

Build package theo [M1 Quick Start](M1_QUICK_START.md), dùng checkout M3. Bật Vision Pipeline trong ROS graph của host, rồi khởi động Gateway:

```bash
export FR5_VISION_ENABLED=1
# Tùy chọn nếu đã có calibration vật lý hợp lệ:
export FR5_CALIBRATION_FILE=/path/to/validated.yaml
export FR5_CAMERA_SERIAL=YOUR_OBSERVED_SERIAL
export FR5_BASE_FRAME=base_link
bash ~/fr5_vision_ws/scripts/start_gateway.sh
```

Nếu chưa có calibration, bỏ hai biến file và serial. Đường dẫn Unix socket được in khi Gateway khởi động. Để thử fixture offline qua socket trong máy có Gateway đang chạy:

```bash
source ~/telekin-m1/install/local_setup.bash
python3 -m fr5_gateway.mock_vision --socket /path/from/gateway/output \
  --fixture ~/fr5_vision_ws/src/fr5_gateway/test/vision_fixture.json
```

Source `mock` xác định fixture. Không dùng fixture đồng thời với relay thật.

## Bằng chứng và kiểm tra còn lại

Ngày 04/12/2026 chạy offline bốn test registry vision và telemetry trong workspace, kết quả 4/4. Windows TestClient kiểm tra REST/WS, bearer và snapshot ban đầu thành công bằng FastAPI 0.165.0. Đã kiểm tra cú pháp Python và shell. Chưa kết nối Jetson, RealSense, ROS topic, TF2 hoặc HTTP/WS live trong M3. Ngày mai cần kiểm tra bearer REST/WS, 5 Hz, fresh/stale với camera, source timestamp và cả hai trường hợp calibration hợp lệ/không hợp lệ trên đúng frame cùng các API M1/M2.
