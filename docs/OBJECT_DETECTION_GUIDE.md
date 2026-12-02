# B3 — OpenCV Detection

DetectorInterface tách thuật toán khỏi ROS. OpenCVColorDetector:
BGR → HSV → configurable ranges → morphology opening → contours → min area/ROI.
Default red (hai hue ranges), green, blue. Đây là segmentation màu, không object classifier tổng quát.

Quality là contour area / axis-aligned bbox area; không là probability, contract confidence=null.
Centroid tính image moments. minAreaRect angle chỉ 2D image-plane angle (radians), không full 3D orientation.
Bbox message dùng axis-aligned center/theta=0, không ghép centroid với sai bbox convention.
Mask giữ holes bằng AND với threshold mask. Depth sampling dựa trên labels, không chỉ bbox center.

IDs dạng session:frame:index, frame-local, KHÔNG consistent tracking ID giữa các frame.
Không dùng làm identity dài hạn ở robot task planner. Muốn tracking phải thêm associator và tests.

```bash
ros2 run fr5_object_detection detect --ros-args -p processing_hz:=10.0 -p min_area:=300.0
ros2 param get /object_detection colors_json
```
Parameters ROI/colors đọc khi khởi động; thay runtime cần restart node.
ROI [x,y,width,height], [0,0,0,0] nghĩa full frame. HSV ranges cấu hình qua colors_json.

41 synthetic tests và real snapshot đã chạy. Snapshot có các vùng xanh nhưng không chứng minh vật thể demo.
Cần owner đặt vật thể màu đơn giản trên bàn, camera cố định, lighting ổn định; điều chỉnh thresholds theo ảnh thật.
Không vẽ kết quả giả khi disconnect; diagnostic báo ERROR khi không có frame mới.

AI: PENDING hardware versions/model license/classes/data. Không cài PyTorch/CUDA/TensorRT hàng loạt.
