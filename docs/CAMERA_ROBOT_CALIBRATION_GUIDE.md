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
