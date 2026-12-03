# R2 — Benchmark trên Jetson

Hai lần chạy headless trên Jetson trong network namespace chỉ có loopback. `tegrastats --interval 1000` chạy bên ngoài namespace và đo tải toàn Jetson, gồm startup và shutdown. Motion-only có 14 mẫu, Motion + Vision có 30 mẫu. Camera pipeline dùng các tham số Track B hiện có. Cửa sổ subscriber Vision dài 22 s.

| Metric | Motion-only | Motion + Vision |
|---|---:|---:|
| CPU trung bình / đỉnh trên các lõi hoạt động | 15,5% / 45,7% | 33,0% / 70,3% |
| RAM hệ thống trung bình / đỉnh | 2775 / 2791 MB | 2981 / 3053 MB |
| Junction nhiệt độ đỉnh | 51,4 °C | 51,9 °C |
| GR3D theo tegrastats | 0% | 0% |
| Planning latency client, 1 pose + 5 joint plans, median / max | 37,3 / 66,3 ms | 37,6 / 78,4 ms |
| Chu kỳ timestamp `/joint_states`, median / p95 | 10,000 / 10,011 ms | 9,998 / 10,050 ms |
| Sample joint states (gồm giai đoạn nhiều bước test) | 825 | 821 |
| RGB trực tiếp ở probe đa subscription | — | 5,76 FPS |
| Aligned depth ở probe | — | 27,55 FPS |
| Annotated RGB / localization | — | 9,86 / 9,95 FPS |
| Diagnostic latency detector / localizer, mẫu cuối | — | 18,3 / 9,6 ms |

Timestamp giữa các bản tin là proxy quan sát cho controller period 100 Hz. Chưa instrument vòng `read-update-write` nên chưa đo trực tiếp jitter nội bộ. Thống kê loại đoạn cố ý ngắt broadcaster để thử stale state. Planning latency là wall-clock ở client, gồm gửi action và nhận result. Số mẫu nhỏ và hai cửa sổ dài khác nhau, phù hợp smoke benchmark hơn phép đo capacity.

R1 đo Motion-free Vision 30 s với CPU 33,3%, RAM 2869–2883 MB, Tj tối đa 52,4 °C, aligned 28,53 FPS, annotated 9,72 FPS và localization 9,93 FPS. RGB trực tiếp ở probe R1 là 3,72 FPS trong khi latency và annotated vẫn có dữ liệu. R2 lặp lại chênh lệch RGB subscriber. Không có counter frame drops để quy nguyên nhân cho camera. [Baseline R1](R1_RESOURCE_ASSESSMENT.md)

Log gốc trên Jetson: `~/telekin-r2/results/{motion,combined}.host.log`, `{motion-measured,combined-measured}/smoke.log` và `combined-measured/vision/performance.json`. [Cách chạy lại](R2_QUICK_START.md)
