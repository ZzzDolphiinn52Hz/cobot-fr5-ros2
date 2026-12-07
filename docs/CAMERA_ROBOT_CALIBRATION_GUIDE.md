# B5 — Eye-to-Hand Calibration Foundation

**Physical calibration: PENDING.** Camera cố định bên ngoài là giả định thiết kế,
owner cần xác nhận mounting. Không điều khiển FR5 hoặc gripper để thu dữ liệu.

## Thu dữ liệu

Cần >=4 correspondences không collinear, tốt hơn >=10 điểm phủ workspace nhiều độ cao.
Mỗi điểm phải có XYZ camera optical (m) và XYZ robot base (m) đo độc lập.
ChArUco target có kích thước square/marker đo thật; charuco.detect_board hỗ trợ OpenCV aruco.
Target pose từ solvePnP chưa cho robot-base pose: phải biết target position trong base.
Không tự tạo robot reference hoặc identity transform.

```bash
ros2 run fr5_camera_calibration calibrate collect --output calibration/training-NEW.yaml
ros2 run fr5_camera_calibration calibrate solve --points calibration/training-NEW.yaml \
 --output calibration/candidate-NEW.yaml --parent-frame robot_base \
 --optical-frame camera_color_optical_frame --camera-serial OBSERVED_SERIAL --physical-measurements
ros2 run fr5_camera_calibration calibrate validate --candidate calibration/candidate-NEW.yaml \
 --heldout-points calibration/heldout-NEW.yaml --output calibration/validated-NEW.yaml \
 --max-rms-m OWNER_DEFINED_TOLERANCE --max-error-m OWNER_DEFINED_TOLERANCE
```

Tolerances phải finite positive theo risk/accuracy requirements của demo, không chọn để ép PASS.
Held-out points không được trùng training; residual RMS và max error phải nằm threshold.
CLI tạo file exclusive, không ghi đè measured data. Synthetic test data không gắn physical flag.

## Transform convention

T_base_optical ánh xạ P_base = T_base_optical × P_optical.
SVD rigid registration, proper rotation, translation m, quaternion xyzw normalized.
Driver sở hữu camera_link→camera_color_optical_frame. Publisher mới chỉ thêm base→camera_link:
T_base_link = T_base_optical × inverse(T_link_optical), T_link_optical lookup từ driver TF.
Thiếu TF hoặc có path base↔camera trước đó thì reject; không publish duplicate optical child.

```bash
ros2 launch fr5_vision_bringup calibration.launch.py \
 calibration_file:=PATH_VALIDATED expected_camera_serial:=OBSERVED_SERIAL
```

File YAML: schema/version, parent/optical frames, translation/quaternion, method,
serial, UTC timestamp, training fingerprint, held-out residuals, physical_measurements, valid.
example_pending.yaml dùng null transform và valid=false; không publish được.
Không thể chứng minh thao tác đo vật lý chỉ bằng flag; owner chịu trách nhiệm provenance.
Synthetic tests chứng minh toán học, không chứng minh calibration thực tế.

Camera-only RViz dùng optical frame. Robot calibrated mode chỉ có base khi validated publisher chạy.
Perception JSON hiện vẫn camera frame/calibration_valid=false, chưa transform output sang base.

## Ghi và phân đoạn ChArUco tự động (record, segment)

Hai lệnh này chỉ thu thập và thống kê vị trí góc ChArUco trong camera optical frame.
`record` chỉ subscribe image và CameraInfo, không publish, không kết nối hay điều khiển FR5.
Kết quả chưa phải calibration: vị trí các góc trong robot base vẫn phải đo độc lập.
`solve` và `validate` không đổi.

Board đã đo: 7 × 5, `DICT_4X4_50`, ô vuông 0,035 m, marker 0,026 m. Thanh chuẩn 100 mm đo đúng 100 mm.

```bash
# 1. Camera chạy sẵn. Đặt board, chạy record, di chuyển board giữa các vị trí, giữ yên mỗi vị trí >= 3 s.
ros2 run fr5_camera_calibration calibrate record --output calibration/capture-NEW.jsonl \
 --square-m 0.035 --marker-m 0.026
# Dừng bằng Ctrl+C. Mặc định topic: /camera/camera/color/image_raw và /camera/camera/color/camera_info.

# 2. Offline: gom thành các placement.
ros2 run fr5_camera_calibration calibrate segment --capture calibration/capture-NEW.jsonl \
 --output calibration/placements-NEW.yaml --parent-frame base_link
```

**record**
- Chạy `detect_board` mỗi frame, giới hạn khoảng 5 Hz (`--rate-hz`). Frame không thấy board bị bỏ.
- Tạo file mới bằng exclusive create và thư mục ảnh `capture-NEW_images/` (đã tồn tại thì lỗi, không ghi đè). Flush mỗi dòng, fsync khoảng 1 s một lần.
- Dòng đầu là header (board, intrinsics lấy từ CameraInfo đầu tiên). Mỗi dòng sau có `timestamp`, `corner_ids`, `camera_points_m`, `reprojection_rms_px`.
- Ảnh cho bước annotate: **record lưu một JPEG cho mỗi vị trí ổn định mới** (3 frame liên tiếp lệch dưới 3 mm, `--stable-frames`, `--stable-tolerance-m`), tên ảnh ghi trong dòng frame. Chọn cách này thay vì lưu chuỗi ảnh vì nhẹ hơn nhiều: vài ảnh mỗi phiên thay vì 5 ảnh mỗi giây.
- Ảnh phải là `bgr8`, `rgb8` hoặc `mono8`. CameraInfo phải đến trước thì frame mới được xử lý.

**segment**
- Gom frame liên tiếp có mọi góc chung lệch không quá `--tolerance-m` (mặc định 3 mm) so với trung bình hiện tại, kéo dài ít nhất `--min-duration-s` (3 s), khoảng trống giữa frame không quá `--max-gap-s` (1 s).
- Bỏ frame có ít hơn `--min-corners` góc (8) hoặc RMS lớn hơn `--max-rms-px` (1,5 px).
- Mỗi placement (theo thứ tự thời gian) có mean XYZ theo corner ID, std theo mm, số frame. YAML ghi cả `parent_frame` và `robot_calibration_valid: false`.
- Ảnh annotate `placements-NEW_annotated/placement_NN.jpg` vẽ ID góc, lấy từ ảnh ổn định đầu tiên của placement. Placement không có ảnh thì `annotated_image: null`.
- Tolerance, thời lượng và ngưỡng RMS là giá trị mặc định để bắt đầu; chủ dự án cần xác nhận theo yêu cầu độ chính xác.

Test dùng board OpenCV render tổng hợp với intrinsics đã biết, nên chỉ chứng minh logic, không chứng minh độ chính xác vật lý.

## Ghép placement với điểm TCP (pair)

`pair` chạy offline, không kết nối robot. Lệnh đọc `placements-NN.yaml` và một file TCP do người đo cung cấp, đổi mm sang m rồi ghi file điểm cho `solve` hoặc `validate`.

File TCP (mm, đọc từ pendant, cùng hệ với `--parent-frame`, thứ tự `corner_ids` đúng thứ tự đã chạm):

```yaml
placement_5:
  corner_ids: [0, 5, 23, 18]
  tcp_xyz_mm: [[-150.388, -249.187, -9.559], [-319.969, -201.089, -9.358], [-347.363, -302.967, -9.109], [-178.214, -350.165, -9.212]]
```

```bash
calibrate pair --placements placements-02.yaml --tcp tcp-train.yaml --output training.yaml
calibrate pair --placements placements-03.yaml --tcp tcp-held.yaml --output heldout.yaml
```

- Mỗi placement cần ít nhất 3 góc khác nhau, và mã góc phải có trong placement.
- Lệnh so khoảng cách giữa các điểm TCP với hình học board (mặc định cho phép lệch 5 mm, `--max-geometry-error-m`). Lệch nhiều thường do sai thứ tự góc hoặc nhập nhầm đơn vị.
- File đầu ra tạo bằng exclusive create, không ghi đè. Tập training và held-out phải dùng placement khác nhau, ưu tiên capture riêng.
- Kiểm tra hình học chỉ bắt lỗi nhập liệu. Nó không chứng minh TCP đang ở đúng hệ `base_link`.
