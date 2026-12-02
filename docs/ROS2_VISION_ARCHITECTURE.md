# Kiến trúc ROS 2 Vision

```mermaid
flowchart TD
    USB[RealSense D435 / USB3] --> DRIVER[realsense2_camera]
    DRIVER -->|RGB Image| DET[fr5_object_detection / detect]
    DRIVER -->|Aligned Depth + Color CameraInfo| LOC[fr5_depth_localization / localize]
    DET -->|Detection2DArray + mono16 labels| LOC
    DET -->|Annotated Image| RV[RViz camera-only]
    LOC -->|JSON perception + MarkerArray| RV
    LOC --> FUTURE[Future Track C bridge — not implemented]
    CAL[Measured calibration + held-out validation] -->|optional verified static TF| TF[TF2]
    DRIVER -->|camera subtree TF| TF
```

Publisher gửi message vào topic. Subscriber nhận theo message type và QoS tương thích.
Node detection giữ một pending image, timer xử lý mới nhất 10 Hz, không accumulate unbounded.
Node localization dùng ApproximateTimeSynchronizer queue 5 cho detection/mask/depth/info.
Mask và detections phải cùng exact RGB timestamp; depth/info trong slop 40 ms.

QoS sensor data: best-effort, volatile, bounded depth 5. Camera hiện publish reliable,
transient-local image; subscriber best-effort volatile tương thích nhưng không yêu cầu historic data.
Diagnostics reliable depth 10; TF static do driver publish transient-local.

Launch mô tả process và parameter startup. Bringup giữ camera namespace configurable;
node topics có parameters và YAML, camera acquisition chỉ một process.

Không cần fr5_vision_interfaces custom package khi dùng chuẩn Detection2DArray, Image,
MarkerArray, DiagnosticArray và std_srvs/Trigger. 3D validity-rich contract dùng String JSON
có schema riêng thay vì giả vờ Detection3D pose orientation đã biết.
Visualization configs nằm trong bringup, không thêm package trống để đủ tên.

Giới hạn baseline: frame-local detection IDs, không tracking; JSON chưa là typed custom interface;
không YOLO, không full orientation, không robot-base coordinate output trước calibration.
