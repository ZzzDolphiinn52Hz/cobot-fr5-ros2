# Performance Benchmark

## Thực đo camera 60.07 s

| Stream | FPS | Payload MiB/s | max callback gap s |
|---|---:|---:|---:|
| RGB | 29.960 | 25.751 | 0.077 |
| Raw depth | 29.811 | 17.216 | 0.260 |
| Aligned depth | 29.741 | 17.041 | 0.104 |

Không timestamp regressions trong probe. Color/aligned nearest timestamp max delta ~33.36 ms.
Snapshot valid-depth ratio raw ~0.834, aligned ~0.823. Không đại diện mọi frame hoặc mọi bề mặt.
Sensor FPS setpoint 30 không thay thế đo thực. Bytes là uncompressed payload, không toàn network overhead.

## Probe camera 600,07 s

| Stream | FPS | Max callback gap (s) | Timestamp đi lùi |
|---|---:|---:|---:|
| RGB | 29,35 | 0,370 | 0 |
| Raw depth | 29,46 | 0,370 | 0 |
| Aligned depth | 29,45 | 0,369 | 0 |

Hai stream RGB và aligned depth đều có frame trong 9 ms cuối của phép đo.
Dữ liệu: [camera-10min.json](../artifacts/camera-10min.json).

## Tài nguyên pipeline trong 10 phút đầu

Phiên đo dừng sau khoảng 14 phút khi thời lượng được rút xuống 10 phút. Số liệu
`tegrastats` lấy 600 mẫu đầu, mỗi giây một mẫu. RSS lấy từ giây 30 đến trước giây 600.

| Chỉ số | Kết quả |
|---|---:|
| CPU trung bình trên các lõi hoạt động | 35,1% |
| GR3D theo tegrastats | 0% |
| Nhiệt độ junction cao nhất | 54,0 °C |
| RAM toàn hệ thống | 4388–4426 MB |
| RSS camera | 96,9 MiB |
| RSS detector | 145,5–148,9 MiB |
| RSS localizer | 143,0–147,3 MiB |

Pipeline ghi một cảnh báo `mask_detection_timestamp_mismatch` lúc khởi động.
Hai node kết thúc sạch khi dừng phép đo. Camera riêng tiếp tục chạy.
Probe chưa ghi JSON tổng hợp FPS và latency vì dừng trước thời lượng đã cấu hình.
Xem [log tài nguyên](../artifacts/jetson-runtime/benchmark/probe/resources.jsonl),
[tegrastats](../artifacts/jetson-runtime/benchmark/probe/tegrastats.txt) và
[log pipeline](../artifacts/jetson-runtime/benchmark/pipeline.log).

Để chạy phép đo có báo cáo đầy đủ với thời lượng 10 phút:

```bash
python3 scripts/performance_probe.py --seconds 600 --output artifacts/performance-NEW
```

Probe bounded, resources.jsonl mỗi 5s (RSS process), tegrastats mỗi 1s.
Giữ một camera process, không bật RViz/pointcloud/AI. Analyze memory sau warm-up,
peak temperature, FPS/gaps và diagnostic errors; tránh chỉ nhìn RSS first/last rồi kết luận leak.
Exact sensor frame drops chưa có counter, không đổi callback gaps thành fake dropped-frame count.
