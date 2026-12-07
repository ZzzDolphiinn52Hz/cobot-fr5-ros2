# B5 — Hướng dẫn chạy calibration (record, segment, solve, validate)

Tài liệu thao tác trực tiếp trên Jetson (màn hình, bàn phím, chuột). Không cần Gateway và không cần kết nối robot cho bước ghi dữ liệu. Branch: `feature/b5-calibration-capture`.

Board đã đo: 7 × 5, `DICT_4X4_50`, ô vuông 0,035 m, marker 0,026 m.
`record` và `segment` chỉ cho vị trí góc board trong camera frame. Chúng chưa phải calibration.

## 1. Lấy code và build

```bash
cd ~/fr5_vision_ws
git status -sb                       # kiểm tra thay đổi chưa commit trước khi chuyển branch
git fetch
git checkout feature/b5-calibration-capture
git pull
source /opt/ros/humble/setup.bash
colcon build --packages-select fr5_camera_calibration
source install/local_setup.bash
```

Nếu `git status` báo có file đã sửa, đừng bỏ chúng. Hỏi chủ dự án trước khi chuyển branch.

## 2. Bật camera (terminal 1)

```bash
source /opt/ros/humble/setup.bash
source ~/fr5_vision_ws/install/local_setup.bash
ros2 launch fr5_vision_bringup camera.launch.py
```

Kiểm tra ở terminal 2 (cần source như trên):

```bash
ros2 topic hz /camera/camera/color/image_raw
ros2 topic echo --once /camera/camera/color/camera_info
```

Không có dữ liệu thì dừng lại, không chạy record.

## 3. Ghi dữ liệu (terminal 2)

```bash
cd ~/fr5_vision_ws
mkdir -p calibration
ros2 run fr5_camera_calibration calibrate record \
  --output calibration/capture-01.jsonl --square-m 0.035 --marker-m 0.026
```

- Đặt board trong tầm nhìn camera, giữ yên mỗi vị trí **ít nhất 3 giây**, rồi đổi sang vị trí khác.
- Cần ít nhất 10 vị trí, phủ nhiều độ cao và nhiều chỗ trong workspace. Tránh các vị trí cùng nằm trên một đường thẳng hoặc một mặt phẳng.
- Nếu có tay hoặc cánh tay che board lâu hơn 1 giây rồi board vẫn ở chỗ cũ, `segment` sẽ gộp lại thành một vị trí.
- Dừng bằng **Ctrl+C**. Dữ liệu được flush liên tục nên không mất khi dừng.
- `--output` và thư mục ảnh `capture-01_images/` phải chưa tồn tại. Chạy lại thì đặt tên mới (`capture-02`...).
- Nên ghi thêm một phiên riêng cho tập held-out (ví dụ `capture-02`). Held-out không được trùng training.

## 4. Phân đoạn thành các vị trí (offline)

```bash
ros2 run fr5_camera_calibration calibrate segment \
  --capture calibration/capture-01.jsonl \
  --output calibration/placements-01.yaml --parent-frame base_link
```

- Bảng in ra có `start_offset_s`, `duration_s`, `frames`, `corners` cho mỗi vị trí.
- Mở các ảnh trong `calibration/placements-01_annotated/` để kiểm tra ID góc có đúng và đủ không.
- Mặc định: dung sai 3 mm, tối thiểu 3 s, tối thiểu 8 góc, RMS tối đa 1,5 px. Chủ dự án cần chốt các ngưỡng này theo yêu cầu độ chính xác.
- `duration_s` là thời gian quan sát được, không tính khoảng bị che.

## 5. Ghi tọa độ TCP và ghép với placement (pair)

`placements-NN.yaml` chỉ có XYZ camera frame của các góc. Cần thêm tọa độ robot base của chính các góc đó, **đo độc lập với camera**. Các bước dưới đây chỉ đọc số trên pendant; **không gửi lệnh nào tới robot hay gripper**. Robot thật chưa được ủy quyền cho pha physical (R6); chỉ dùng số mà người vận hành đọc ra.

Quy trình cho mỗi vị trí board (làm song song với bước 3):
1. Đặt board cố định, giữ yên **ít nhất 3 giây** trước khi chạm, để `record` có một placement ổn định. Không dịch board trong lúc chạm TCP.
2. Chạm đầu TCP (đầu nhọn) vào đỉnh góc **0, 5, 23, 18** theo đúng thứ tự này. Mỗi lần chạm, ghi X Y Z hiển thị trên pendant (mm, hệ `base_link`). Dùng cùng một hệ tọa độ cho mọi điểm.
3. Ghi vào sổ: số thứ tự vị trí, bốn bộ XYZ. Sau khi `segment`, đối chiếu thứ tự vị trí trong sổ với bảng `start_offset_s`; mở ảnh `*_annotated/` để xác định placement nào ứng với vị trí nào. Placement thừa (ví dụ do che khuất) thì bỏ qua.
4. Có thể thử trước: khoảng cách giữa các điểm TCP phải gần board (175 mm cho 0-5 và 23-18, 105 mm cho 5-23 và 18-0, đường chéo khoảng 204,1 mm). Lệch vài mm là sai số chạm tay; lệch lớn là sai thứ tự góc hoặc đơn vị.

Tạo file TCP, đơn vị **mm**, khóa `placement_N` là số `index` trong `placements-NN.yaml`:

```yaml
placement_5:
  corner_ids: [0, 5, 23, 18]
  tcp_xyz_mm: [[-150.388, -249.187, -9.559], [-319.969, -201.089, -9.358], [-347.363, -302.967, -9.109], [-178.214, -350.165, -9.212]]
```

Ghép để ra file điểm cho `solve` hoặc `validate` (chạy offline, ghi bằng exclusive create):

```bash
ros2 run fr5_camera_calibration calibrate pair \
  --placements calibration/placements-02.yaml --tcp calibration/tcp-train.yaml --output calibration/training.yaml
ros2 run fr5_camera_calibration calibrate pair \
  --placements calibration/placements-03.yaml --tcp calibration/tcp-held.yaml --output calibration/heldout.yaml
```

- `pair` kiểm tra mã góc có trong placement và so khoảng cách TCP với board (mặc định cho lệch 5 mm, `--max-geometry-error-m`). Nếu báo lỗi, kiểm tra thứ tự góc và đơn vị trước.
- Training và held-out phải từ hai phiên capture khác nhau, không dùng chung placement.
- Cần ít nhất 4 điểm không thẳng hàng; nên có từ 6 vị trí trở lên, phủ nhiều độ cao.
- `pair` không chứng minh TCP đang ở đúng hệ `base_link`. Người vận hành phải xác nhận điều đó.
- Không tạo tọa độ robot giả hay dùng phép biến đổi đơn vị.

## 6. Solve và validate

Lấy serial camera:

```bash
rs-enumerate-devices | grep -i serial
```

```bash
ros2 run fr5_camera_calibration calibrate solve \
  --points calibration/training.yaml --output calibration/candidate-01.yaml \
  --parent-frame base_link --optical-frame camera_color_optical_frame \
  --camera-serial <SERIAL> --physical-measurements

ros2 run fr5_camera_calibration calibrate validate \
  --candidate calibration/candidate-01.yaml --heldout-points calibration/heldout.yaml \
  --output calibration/validated-01.yaml \
  --max-rms-m <DUNG_SAI> --max-error-m <DUNG_SAI>   # ví dụ phiên 2026-12-07: 0.005 và 0.008, do chủ dự án chốt
```

- Chỉ dùng `--physical-measurements` khi dữ liệu thật sự đo độc lập.
- Dung sai do chủ dự án chốt theo yêu cầu demo, không chọn để ép PASS.
- Chỉ khi `validate` in `physical valid=True` thì `validated-01.yaml` mới dùng được.
- Dùng `--parent-frame base_link` cho cả segment và solve để khớp URDF.

## 7. Publish TF sau khi validate đạt

```bash
ros2 launch fr5_vision_bringup calibration.launch.py \
  calibration_file:=$HOME/fr5_vision_ws/calibration/validated-01.yaml \
  expected_camera_serial:=<SERIAL>
```

## 8. Kiểm tra sống: base_position_m so với TCP (check)

Sau khi publish TF, kiểm tra độc lập ở vị trí mới (nên ngoài vùng training, thêm độ cao và trục y xa hơn). `check` chỉ subscribe ảnh, không gửi lệnh nào. Đặt board cố định, chạm TCP vào một góc, rồi chạy:

```bash
ros2 run fr5_camera_calibration calibrate check \
  --calibration $HOME/fr5_vision_ws/calibration/validated-01.yaml --camera-serial <SERIAL> \
  --corner-id 0 5 23 18 --square-m 0.035 --marker-m 0.026
```

- Lệnh lấy trung bình 15 frame sạch cho mỗi góc, tính `base_position_m` bằng đúng phép biến đổi mà `vision_relay` dùng, rồi hỏi TCP x y z (mm) cho từng góc và in bảng: base_position_m, TCP, delta (base trừ TCP), `error_mm` và `std_mm`.
- Với một góc, có thể đưa thẳng giá trị: `--corner-id 0 --tcp-mm -433.3 -354.7 -7.9`.
- Nếu `std_mm` lớn hơn 1, board đã dịch trong lúc đo; chạy lại. Lệnh chỉ in sai số để so với dung sai của chủ dự án và không tự kết luận đạt hay không.
- Lệnh từ chối chạy nếu serial không khớp calibration hoặc calibration chưa `valid`.

## 9. Xác minh trong pipeline (không sửa Gateway)

Sau khi `calibration.launch.py` chạy, kiểm tra:
- Log của `publish_calibration` có dòng `Published validated calibration 590e56d2bda06f59: base_link -> camera_link` (với calibration của phiên 2026-12-07).
- `ros2 run tf2_ros tf2_echo base_link camera_link` cho transform tĩnh. Chỉ được có một đường tới camera; node sẽ từ chối nếu đã có đường khác.
- Đầu ra `vision_relay`/Gateway: `calibration_valid: true`, `calibration_id: 590e56d2bda06f59` và `base_position_m` khác `null` cho vật có `depth_valid`. Khi calibration hoặc TF sai, relay đặt `calibration_valid: false` và `base_position_m: null`.

## 10. Xử lý sự cố nhanh

| Hiện tượng | Cách xử lý |
| --- | --- |
| `FileExistsError` | File hoặc thư mục đầu ra đã có. Đặt tên mới, không xóa dữ liệu cũ. |
| Không ghi được dòng nào | Kiểm tra topic ở bước 2. Cần CameraInfo đến trước ảnh. Kiểm tra board đủ sáng, không chói. |
| `OpenCV aruco module missing` | Cần gói OpenCV có module aruco (opencv-contrib). |
| Ít vị trí hơn mong đợi | Giữ board yên lâu hơn, hoặc nới `--tolerance-m`, `--min-duration-s` sau khi chủ dự án đồng ý. |
| Một vị trí bị tách làm hai | Hai lần giữ lệch nhau hơn dung sai. Ghi lại hoặc kiểm tra board có bị rung. |

Test offline của record/segment dùng board tổng hợp, chỉ chứng minh logic, không chứng minh độ chính xác vật lý.
