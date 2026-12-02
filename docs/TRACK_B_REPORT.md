# Báo cáo Track B — FR5 Vision

**Kết luận ngày 02/12/2026:** Chủ dự án chấp nhận **B3** và **B4** cho demo vật đỏ trên D435 thật. Track B đã có baseline perception trong hệ camera. Hiệu chuẩn thực, độ chính xác theo thước, robot base và quy trình nghiệm thu hiệu năng đầy đủ còn mở. [Trạng thái B1–B10](PROJECT_STATUS.md)

## Quyết định kiến trúc và tính năng

- Jetson ARM64 chạy ROS 2 Humble native và dùng ROS wrapper của RealSense để thu RGB-D. USB 3 và profile 640 × 480 @ 30 FPS cung cấp baseline đo được.
- Tách detector khỏi localizer để tái sử dụng ROS messages và thử từng bước. Detector xử lý frame mới nhất ở nhịp mặc định 10 Hz. Hàng đợi đồng bộ có giới hạn.
- Dùng message chuẩn cho image, CameraInfo, detection, marker và diagnostics. Output 3D dùng JSON schema 1.0 trên `std_msgs/String` cùng dịch vụ `Trigger`.
- Cấu hình có launch cho camera riêng, pipeline cùng camera, pipeline dùng camera hiện hữu, replay và hiệu chuẩn. Có RViz2, snapshot, rosbag, probe tài nguyên và test offline.
- ROS time thống nhất timestamp trong pipeline. Replay dùng `/clock` và domain riêng để tái xử lý đầu vào. Hợp đồng Track C giữ lại frame, freshness và validity.

## ROS 2 node graph

```mermaid
flowchart LR
    Camera["/camera/camera"] --> Detector["/object_detection"]
    Camera --> Localizer["/depth_localization"]
    Detector --> Localizer
    Camera --> RViz["RViz2 (tùy chọn)"]
    Detector --> RViz
    Localizer --> RViz
    Client["ROS client"] <-->|"get_latest / get_health"| Localizer
    Calibration["Calibration publisher (tùy chọn)"] -.->|"TF khi hiệu chuẩn hợp lệ"| RViz
```

## Topic graph

```mermaid
flowchart LR
    C["RealSense driver"]
    D["Detector HSV"]
    L["Localizer RGB-D"]
    V["RViz2"]
    C -->|"/camera/camera/color/image_raw"| D
    C -->|"/camera/camera/aligned_depth_to_color/image_raw"| L
    C -->|"/camera/camera/color/camera_info"| L
    D -->|"/vision/detections_2d + /vision/object_labels"| L
    D -->|"/vision/debug/annotated_image"| V
    L -->|"/vision/object_markers"| V
    L --> J["/vision/detections_3d"]
    D --> G["/vision/diagnostics"]
    L --> G
    D --> M["/vision/detection_metadata"]
```

Driver còn phát raw depth tại `/camera/camera/depth/image_rect_raw` và CameraInfo tương ứng. Localizer dùng intrinsics của RGB vì depth đã được căn theo RGB. Image và output perception dùng QoS sensor data. Xem [tham chiếu ROS topics](ROS2_TOPIC_REFERENCE.md).

## TF tree

Các nhánh liên quan tới pipeline với camera mặc định:

```text
robot_base                       (tương lai, cần hiệu chuẩn thực đã xác thực)
└── camera_link                  (nhánh đang được driver phát độc lập)
    ├── camera_color_frame
    │   └── camera_color_optical_frame  (frame của output 3D hiện tại)
    └── camera_depth_frame
        └── camera_depth_optical_frame
```

RealSense sở hữu các cạnh từ `camera_link` trở xuống trên `/tf_static`. Publisher hiệu chuẩn chỉ thêm cạnh từ base tới `camera_link` khi dữ liệu hợp lệ. Với camera optical frame, trục X sang phải, Y hướng xuống và Z hướng ra trước camera.

## Thuật toán detection

OpenCV đổi ảnh BGR sang HSV rồi áp ngưỡng cho đỏ, xanh lá và xanh dương. Morphology opening giảm nhiễu nhỏ. Detector lọc contour theo diện tích và ROI, tạo bounding box, centroid, mask và ảnh annotated. Ảnh `mono16` gán nhãn pixel theo chỉ số detection trong cùng frame. Quality là tỷ lệ diện tích contour trên hộp bao. ID có phạm vi một frame.

## Thuật toán localization

Localizer ghép detection, mask, aligned depth và CameraInfo. Detection và mask phải cùng timestamp. Depth và CameraInfo được ghép gần đúng với slop mặc định 40 ms và giới hạn độ cũ 0,5 s. Sau kiểm tra frame, kích thước và encoding, localizer lấy các pixel bên trong mask, bỏ depth thiếu hoặc ngoài dải, rồi lọc ngoại lai theo median/MAD. Deprojection dùng intrinsics RGB để tính XYZ theo mét. Output chứa `depth_valid`, nguyên nhân khi dữ liệu thiếu và marker của mẫu bề mặt. Các dịch vụ kiểm tra độ mới trước khi trả kết quả.

## Hiệu chuẩn camera–robot

Phương án eye-to-hand dùng cặp điểm 3D đo độc lập trong camera optical và robot base. CLI fit biến đổi rigid bằng SVD, rồi dùng tập held-out để kiểm tra RMS, sai số lớn nhất và metadata. ChArUco hỗ trợ ước lượng pose của board trong camera. Tọa độ board hoặc các điểm tham chiếu trong robot base phải được đo riêng. Publisher kiểm tra file đã xác thực và serial trước khi tính `T_base_link = T_base_optical × inverse(T_link_optical)`. [Quy trình hiệu chuẩn](CAMERA_ROBOT_CALIBRATION_GUIDE.md)

## Kiểm thử và xác minh phần cứng

| Hạng mục | Kết quả |
| --- | --- |
| Build Jetson | 5 package build thành công, gồm `vision_msgs` Humble 4.1.1 và 4 package perception. |
| Tự động | 41/41 qua suite offline và colcon. Phủ HSV/mask, depth thiếu, đổi đơn vị, deprojection, timestamp và toán học hiệu chuẩn. |
| Camera thật | D435 firmware 5.15.1.55 trên USB 3 SuperSpeed 5000 Mbps. RGB, raw depth, aligned depth và CameraInfo đều có bản tin trong probe. |
| B3 — ACCEPTED | Chủ dự án xác nhận vật mẫu đỏ trong lần chạy 19:51. B3 trả một vùng đỏ và hai vùng xanh dương. |
| B4 — ACCEPTED | Vùng đỏ có `depth_valid=true`, `[X,Y,Z]=[0.0259, 0.1077, 0.4110]` m trong `camera_color_optical_frame`. Một vùng xanh có depth hợp lệ và vùng còn lại thiếu depth. |
| Ghi và replay | Bag 10,97 s chứa 330 RGB, 328 aligned depth và 329 CameraInfo. Replay domain riêng tạo 100 bản tin localization mới. 289/361 lượt phát hiện có depth hợp lệ. Dịch vụ trả `no_fresh_data` sau khi kết thúc replay. |

Dữ liệu lần demo B3/B4 lưu trên Jetson tại `artifacts/b3-b4-20261202-195106-Y0PZbD/`, gồm `b3.yaml` và `b4.json`. Bản chạy này chưa có Z tham chiếu để tính sai số. Scope nghiệm thu của B3/B4 là demo chức năng trên vật đỏ. [Bảng trạng thái](PROJECT_STATUS.md)

## Hiệu năng

| Phép đo | Kết quả |
| --- | --- |
| Probe camera 600,07 s | RGB 29,35 FPS, raw depth 29,46 FPS, aligned depth 29,45 FPS. Không timestamp đi lùi. Callback gap lớn nhất của aligned depth 0,369 s. |
| Replay ngắn | Localizer tạo 100 bản tin, khoảng 9,90 FPS trong khoảng nhận dữ liệu. |
| 10 phút đầu của log tài nguyên pipeline | CPU trung bình 35,1% trên các lõi hoạt động, junction cao nhất 54,0 °C. RAM hệ thống 4388–4426 MB. RSS camera 96,9 MiB, detector 145,5–148,9 MiB, localizer 143,0–147,3 MiB. |

Phiên đo pipeline dừng trước thời lượng cấu hình nên chưa ghi bản tổng hợp FPS/latency cuối phiên. Callback gap đo ở subscriber. Chưa có counter cho số frame driver làm rơi. [Chi tiết phép đo](PERFORMANCE_BENCHMARK.md)

## Vấn đề và blocker

- HSV có thể nhận nền cùng màu. Cần cố định cảnh, ánh sáng và ROI để đo độ đúng trên bộ vật mẫu rộng hơn.
- Có cảnh báo khởi động depth trong lần smoke đầu và một lần `mask_detection_timestamp_mismatch` lúc bắt đầu benchmark. Cần test rút cáp và phục hồi trên phần cứng.
- CLI daemon từng có vấn đề discovery. Probe rclpy trực tiếp đã xác nhận dữ liệu. RViz có thể khựng tùy display và tải desktop.
- Chưa có đo sai số XYZ độc lập, mount/điểm chuẩn B5 hoặc output robot base B9. B7 thiếu tracking. B8 thiếu model và môi trường TensorRT đã kiểm chứng.

## Mức sẵn sàng cho Track C

Có thể bắt đầu Vision Bridge và TaskPlanner với rosbag hoặc dữ liệu giả lập, kiểm tra schema, đơn vị mét, frame, timeout và độ mới. Demo hiện đủ để đọc perception trong hệ camera. Khi tích hợp thực thi lấy–đặt với `cobot-fr5-ui`, cần hoàn tất B5/B9, xác nhận dung sai, định nghĩa điểm gắp và kiểm tra độc lập trên thiết bị. [Hợp đồng tích hợp](VISION_INTEGRATION_CONTRACT.md)
