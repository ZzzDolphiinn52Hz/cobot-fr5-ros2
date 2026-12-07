# Kết quả calibration camera → robot (B5), 2026-12-07

Ghi lại phiên calibration đầu tiên bằng quy trình `record` → `segment` → `pair` → `solve` → `validate`. Mọi số liệu do người vận hành đo trên robot thật; tài liệu này không chứa token hay khóa nào.

## 1. Kết luận

- Kết quả `validate`: **đạt** (`passed=true`, `valid=true`) với dung sai do chủ dự án chốt: `--max-rms-m 0.005`, `--max-error-m 0.008`.
- Sai số trên held-out: RMS **3,88 mm**, lớn nhất **6,07 mm**, 12 điểm.
- Điều kiện đã được người vận hành xác nhận: tọa độ TCP đọc từ pendant của robot thật, đo độc lập với camera, thuộc hệ `base_link`, đầu TCP chạm đúng đỉnh góc ChArUco. Các số đo này không thể kiểm chứng lại từ dữ liệu, nên kết quả chỉ đúng khi điều kiện trên đúng.
- Calibration **chưa được nạp** vào Gateway hay ROS. `calibration_id` vẫn là `None`.

## 2. Thiết bị và board

| Mục | Giá trị |
|---|---|
| Camera | Intel RealSense D435, serial `348522075049` |
| Frame camera | `camera_color_optical_frame` |
| Frame robot (parent) | `base_link` |
| Board | ChArUco 7×5, `DICT_4X4_50`, ô vuông 0,035 m, marker 0,026 m (đo bằng thước) |
| Góc trong | 24 góc, ID 0 đến 23, mỗi hàng 6 góc, cách nhau 35 mm |
| Thứ tự chạm | góc 0, 5, 23, 18 |
| Khoảng cách kỳ vọng | 175 mm (0-5, 23-18), 105 mm (5-23, 18-0), đường chéo khoảng 204,1 mm |

## 3. Phép biến đổi (`T_base_optical`, sau `solve`)

- Phương pháp: `measured_3d_correspondences_svd` (đăng ký cứng bằng SVD).
- translation_m: `[-0.34518, 0.06929, 0.71183]`
- rotation_xyzw: `[-0.00780, 0.98787, -0.15467, 0.01118]` (xoay khoảng 178,7° quanh trục gần Y)
- training fingerprint: `10d494fb40678d08b5df01280909f069684084dd42cee73a41e0f6d27db82453`
- validation fingerprint: `590e56d2bda06f590752989e0bcdb350691d89cef78581653ef2a5bf137d69d0`
- Sai số trên chính tập training (chỉ để tham khảo, không chứng minh độ chính xác): RMS 1,88 mm, lớn nhất 3,32 mm.

## 4. Dữ liệu đã thu

| Phiên | Nội dung | Vai trò |
|---|---|---|
| capture-01 | Chạy thử, chưa có TCP: 489 frame, 11 placement, std 0,09 đến 0,79 mm | Không dùng |
| capture-02 | 11 placement; dùng 1, 4, 5, 7, 9, 11 | **Training** (6 vị trí, 24 cặp điểm) |
| capture-03 | 5 placement; dùng 3, 4, 5 (1 và 2 là cùng một vị trí bị tách do che khuất, bỏ) | **Held-out** (3 vị trí, 12 cặp điểm) |

Training và held-out dùng hai phiên khác nhau, không có placement chung. Capture-02 placement 5 và 6 cùng một pose nhưng `segment` không gộp (xem mục 8); placement 5 chỉ có 20 frame và dịch 3 đến 5 mm về sau, nên là điểm yếu của training.

### 4.1 Training (TCP mm, thứ tự góc 0, 5, 23, 18)

| Placement (capture-02) | Góc 0 | Góc 5 | Góc 23 | Góc 18 |
|---|---|---|---|---|
| 1 | -433.323, -354.727, -7.887 | -607.212, -356.608, -7.209 | -605.946, -462.598, -5.378 | -430.372, -460.189, -7.429 |
| 4 | -363.526, -181.668, -9.986 | -539.803, -183.756, -8.195 | -539.074, -288.378, -8.479 | -364.115, -286.269, -10.418 |
| 5 | -150.388, -249.187, -9.559 | -319.969, -201.089, -9.358 | -347.363, -302.967, -9.109 | -178.214, -350.165, -9.212 |
| 7 | -116.948, -366.179, -8.529 | -292.087, -368.054, -8.379 | -290.695, -474.879, -8.489 | -116.175, -470.618, -7.869 |
| 9 | -288.456, -344.147, 55.764 | -414.314, -223.787, 53.138 | -488.993, -300.509, 51.864 | -360.019, -420.156, 53.682 |
| 11 | -275.728, -163.589, 94.778 | -431.357, -244.577, 95.936 | -381.595, -337.939, 94.292 | -226.368, -257.238, 94.459 |

### 4.2 Held-out (TCP mm, thứ tự góc 0, 5, 23, 18)

| Placement (capture-03) | Góc 0 | Góc 5 | Góc 23 | Góc 18 |
|---|---|---|---|---|
| 3 | -248.175, -107.387, 95.057 | -424.592, -109.279, 97.293 | -422.578, -215.264, 95.179 | -247.005, -212.009, 92.937 |
| 4 | -523.233, -174.859, 94.499 | -596.685, -336.378, 96.416 | -499.538, -378.057, 96.381 | -428.161, -218.948, 93.699 |
| 5 | -62.738, -328.542, -9.379 | -209.498, -231.115, -10.059 | -267.014, -319.355, -10.682 | -121.108, -416.199, -9.104 |

Tâm camera (m) của các placement held-out: 3 `[0.008, -0.032, 0.659]`, 4 `[0.185, -0.140, 0.684]`, 5 `[-0.157, -0.156, 0.809]`.

### 4.3 Kiểm tra hình học trước khi solve

Khoảng cách giữa các điểm TCP so với board lệch từ -0,6 đến +2,4 mm (sai số chạm tay); khoảng cách camera lệch dưới 0,3 mm. Điều này xác nhận thứ tự góc và đơn vị mm. Nó **không** chứng minh TCP đúng hệ `base_link`.

## 5. Kết quả `validate` theo từng điểm held-out

| Placement | Góc 0 | Góc 5 | Góc 23 | Góc 18 |
|---|---|---|---|---|
| 3 | 2,73 | 3,60 | 2,91 | 2,63 |
| 4 | 6,07 | 5,21 | 3,49 | 5,53 |
| 5 | 4,68 | 2,21 | 1,62 | 2,88 |

(Sai số 3D, mm.)

| | Đo được | Cho phép |
|---|---|---|
| RMS | 3,88 mm | 5 mm |
| Lớn nhất | 6,07 mm | 8 mm |

Placement 4 sát ngưỡng nhất; nó nằm xa vùng training theo trục y của robot (khoảng -0,34 đến -0,38 m).

## 6. Lệnh đã dùng

```bash
calibrate record  --output capture-NN.jsonl --square-m 0.035 --marker-m 0.026
calibrate segment --capture capture-NN.jsonl --output placements-NN.yaml --parent-frame base_link
calibrate pair    --placements placements-02.yaml --tcp tcp-train.yaml --output training.yaml
calibrate pair    --placements placements-03.yaml --tcp tcp-held.yaml  --output heldout.yaml
calibrate solve   --points training.yaml --output candidate.yaml --parent-frame base_link \
                  --optical-frame camera_color_optical_frame --camera-serial 348522075049 --physical-measurements
calibrate validate --candidate candidate.yaml --heldout-points heldout.yaml --output validated.yaml \
                  --max-rms-m 0.005 --max-error-m 0.008
```

## 7. Vị trí các file

Trên Jetson (không đưa vào git): `~/fr5_vision_ws/calibration/`
- `capture-01..03.jsonl`, `capture-0N_images/`, `placements-01..03.yaml`, `placements-0N_annotated/`
- `pair-01/`: `training.yaml`, `heldout.yaml`, `candidate.yaml`, `validated.yaml`, `tcp-train.yaml`, `tcp-held.yaml`, `placements-02.yaml`, `placements-03.yaml`

Bản sao trên máy phát triển: `/tmp/b5pair/` (tạm thời, có thể bị xóa).

## 8. Giới hạn đã biết

- Held-out chỉ 12 điểm trên 3 vị trí. Vùng ngoài các điểm đã đo chưa được kiểm chứng.
- Độ sâu training chỉ từ z 0,65 đến 0,83 m. Không dùng cho vật ngoài khoảng này khi chưa kiểm tra.
- Phép đo TCP dựa trên xác nhận của người vận hành về hệ `base_link`; một hệ sai vẫn cho RMS nhỏ.
- Dung sai 5 mm / 8 mm là lựa chọn của chủ dự án, không suy ra từ dữ liệu. Với vật gắp nhỏ, sai số 4 đến 6 mm có thể không đủ.
- `segment` không gộp hai run cùng pose khi giữa chúng có một run 1 frame (capture-02 placement 5 và 6). Chưa sửa.
- Khoảng 57 frame của capture-02 có reprojection RMS cực lớn do `solvePnP` suy biến; `segment` loại chúng nhưng chúng vẫn nằm trong file `.jsonl`.
- Các bài test chỉ dùng board render tổng hợp, chứng minh logic, không chứng minh độ chính xác vật lý.

## 9. Bước tiếp theo

1. **Chọn nơi nạp** `validated.yaml` (file YAML của overlay hoặc tham số của node/Gateway) và đặt `calibration_id`. Cần xác định consumer trước khi làm.
2. **Kiểm tra vật lý độc lập** sau khi nạp: đặt vật hoặc board ở vị trí mới, đọc điểm bằng camera qua phép biến đổi, so với tọa độ TCP chạm thật. Chọn thêm điểm ngoài vùng training, gồm độ cao z lớn hơn và y xa hơn.
3. **Mở rộng vùng**: nếu cần gắp ở vùng khác, đo thêm training và held-out ở vùng đó rồi `solve` và `validate` lại.
4. **Chốt dung sai** theo kích thước vật và độ mở kẹp. Nếu không đạt, giảm sai số bằng thêm điểm hoặc đo TCP bằng dụng cụ chạm chính xác hơn.
5. **Chỉ dùng với GenericSystem trước.** Không nối robot thật hay gripper thật khi chưa có bước kiểm tra riêng và phê duyệt của chủ dự án.
6. Tùy chọn: sửa `segment` để loại run quá ngắn trước khi gộp; thêm hướng dẫn ghi TCP vào `B5_CALIBRATION_RUNBOOK.md`.
