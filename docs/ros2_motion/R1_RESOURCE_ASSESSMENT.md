# R1.12–R1.13 — Tài nguyên Jetson và Vision regression

Jetson có 7607 MiB RAM chia sẻ cho CPU/GPU. Track B ghi 10 phút đầu pipeline với CPU trung bình 35,1%, Tj cao nhất 54,0 °C, RAM 4388–4426 MB và RSS camera/detector/localizer lần lượt 96,9 / 145,5–148,9 / 143,0–147,3 MiB. Camera probe 600 s đạt RGB 29,35 FPS, aligned depth 29,45 FPS. [Track B benchmark](../PERFORMANCE_BENCHMARK.md)

## Kiểm chứng R1 trên Jetson

| Lần chạy | Kết quả |
|---|---|
| Trước audit, overlay hiện hữu | `python3 scripts/test_offline.py` 41 passed, `colcon test --packages-select fr5_vision_bringup` và `colcon test-result --verbose` 41 tests, 0 errors/failures/skipped |
| Sau audit, build Vision trong overlay riêng | 5 packages build thành công trong 1 phút 6 giây. Gồm vision_msgs và 4 package perception. Kiểm thử colcon 41/41, 0 errors/failures/skipped. cv_bridge và OpenCV 4.5.4 import được |
| Camera-only, 12 s | Probe nhận 286 RGB, 287 raw depth, 273 aligned depth. Tốc độ theo cửa sổ nhận lần lượt 29,28 / 29,48 / 27,94 FPS |
| Full pipeline headless, 30 s | Probe nhận 854 aligned depth, 282 annotated và 290 localization, tương ứng 28,53 / 9,72 / 9,93 FPS. Localization diagnostic OK, 0 rejected frames |
| CPU/RAM/GPU/nhiệt, full pipeline | 29 mẫu tegrastats. CPU trung bình theo các lõi hoạt động 33,3%, RAM 2869–2883 MB, GR3D 0%, Tj 51,6–52,4 °C |
| Callback gap và latency | Pipeline probe thấy gap aligned 0,101 s, annotated 0,330 s, localization 0,268 s. Diagnostic cuối phiên detector 41,8 ms và localizer 54,9 ms. Đây là mẫu cuối, chưa có p95 |
| Bất thường | RGB trực tiếp ở probe đa subscription thấp 3,72 FPS, gap 2,271 s, trong khi annotated ở 9,72 FPS. Camera-only probe RGB đạt 29,28 FPS. Chưa xác định lý do chênh lệch đo. Không quy thành frame drops của driver |
| Shutdown | Sau SIGINT, localizer thoát code 1 với `RuntimeError: Unable to convert call argument to Python object` từ rclpy `take_message`. Camera và detector thoát sạch. Lỗi trên shutdown được giữ làm issue riêng, không sửa Vision trong R1 |

Dùng domain local 176, một acquisition mỗi lượt. Dừng pipeline trước camera-only. Không chạy robot node, RViz, YOLO hoặc MoveIt đồng thời trong phép đo. Raw logs `vision-build.log`, `vision-runtime.log`, `vision-performance/performance.json`, `vision-performance/tegrastats.txt`, `camera-only/camera_probe.json` trong audit workspace Jetson. Build và test cách ly dùng:

```bash
CMAKE_BUILD_PARALLEL_LEVEL=2 MAKEFLAGS=-j2 colcon --log-base "$audit/vision-log" build \
  --base-paths src vendor/vision_msgs_humble/vision_msgs \
  --build-base "$audit/vision-build" --install-base "$audit/vision-install" \
  --parallel-workers 2 --symlink-install
colcon --log-base "$audit/vision-log" test --build-base "$audit/vision-build" \
  --install-base "$audit/vision-install" --packages-select fr5_vision_bringup
colcon test-result --test-result-base "$audit/vision-build" --verbose
```

Runtime dùng `vision_pipeline.launch.py` hoặc `camera.launch.py` cùng `probe_camera.py --seconds 12` và `performance_probe.py --seconds 30`. Các kết quả nhiệt và tải là phép đo ngắn với scene hiện hữu.

## Budget và kế hoạch benchmark

- **R2:** Chạy MoveIt, JTC và GenericSystem headless riêng, rồi ghép Vision. Ghi baseline idle, RSS từng node, headroom RAM/swap, p50/p95/p99 planning và controller update jitter. Mốc đề xuất giữ tối thiểu 1 GiB MemAvailable sau warmup, tránh swap tăng liên tục.
- **R3:** Thêm perception/planning scene theo từng tiến trình. Đo tỷ lệ frame nhận, camera-only đối chứng, latency phân vị, backlog và hiệu quả khi chậm dữ liệu. Tracking và TensorRT đánh giá theo model thực tế. Duy trì giới hạn camera/subscriber theo yêu cầu đã chốt.
- **R6:** Chỉ sau khi được phép, lập kế hoạch đo độc lập với đúng deployment, ghi CPU per-core, RSS, GPU, nhiệt, telemetry freshness, controller jitter, cancel và stop latency. Tách counter drop từ driver khỏi subscriber gap. So sánh Vision-only, Motion-only và tải ghép với cùng scene/profile.
