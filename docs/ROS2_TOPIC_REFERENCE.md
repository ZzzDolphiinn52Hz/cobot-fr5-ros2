# Topics & Messages

Camera topics **đã thấy trên hệ thống** qua graph inspector rclpy:

| Topic mặc định | Type | Ý nghĩa |
|---|---|---|
| /camera/camera/color/image_raw | sensor_msgs/Image | rgb8 640×480 |
| /camera/camera/color/camera_info | sensor_msgs/CameraInfo | color intrinsics |
| /camera/camera/depth/image_rect_raw | sensor_msgs/Image | 16UC1 raw depth, mm |
| /camera/camera/depth/camera_info | sensor_msgs/CameraInfo | depth intrinsics, không dùng cho aligned RGB |
| /camera/camera/aligned_depth_to_color/image_raw | sensor_msgs/Image | 16UC1 depth aligned RGB |
| /camera/camera/aligned_depth_to_color/camera_info | sensor_msgs/CameraInfo | giống color intrinsics trong probe |
| /tf_static | tf2_msgs/TFMessage | camera subtree static TF |

Các topic Vision mặc định của pipeline. Bản ghi rosbag đã xác nhận runtime của detection 2D, ảnh nhãn và kết quả 3D trên Jetson:

| Topic | Type | Notes |
|---|---|---|
| /vision/detections_2d | vision_msgs/Detection2DArray | bbox axis-aligned, score=HSV quality |
| /vision/object_labels | sensor_msgs/Image mono16 | label i ↔ detection i-1 |
| /vision/detection_metadata | std_msgs/String JSON | centroid, 2D angle, quality semantics |
| /vision/debug/annotated_image | sensor_msgs/Image bgr8 | chỉ publish khi frame mới hợp lệ |
| /vision/detections_3d | std_msgs/String JSON | position meters + explicit validity |
| /vision/object_markers | visualization_msgs/MarkerArray | surface spheres, NOT grasp pose |
| /vision/diagnostics | diagnostic_msgs/DiagnosticArray | stale/disconnect/latency |

Services implementation: /vision/get_latest, /vision/get_health (std_srvs/Trigger JSON).
On-demand fresh capture và calibration status typed services: thiết kế future, chưa triển khai.
Không gọi motion API. Marker expire sau 1s và DELETEALL khi stale.

```mermaid
flowchart LR
    C[RGB Image] --> D[Detector]
    D --> A[Detection2DArray]
    D --> M[Label Image]
    A --> L[Localization]
    M --> L
    Z[Aligned Depth] --> L
    I[Color CameraInfo] --> L
    L --> J[Perception JSON]
    L --> V[MarkerArray]
```
