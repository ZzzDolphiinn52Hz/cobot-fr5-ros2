# B4 — RGB-D 3D Localization

16UC1 từ ROS RealSense quy ước millimeters → ×0.001 meters. 32FC1 nhận meters.
Không dùng SDK depth scale vào ROS image lần nữa. Encoding khác bị reject.
Dimensions phải khớp color CameraInfo; tất cả inputs ở color optical frame.

Segmentation mask → erosion 3×3 → bỏ 0/NaN/Inf/out-of-range → median depth → MAD outlier filter.
Min samples 20, valid fraction 0.35, depth 0.1..3.0 m, max spread 0.05 m.
Median robust khi hơn 50% samples thuộc object surface; không giải quyết mọi reflective/transparent object.

Vị trí là ray qua median pixel của samples valid và median Z; visible surface sample,
không biết geometric object center/TCP/grasp. Deprojection:
X=(u-cx)Z/fx, Y=(v-cy)Z/fy khi D=0. Với distortion hỗ trợ,
OpenCV undistortPoints (plumb_bob/rational) hoặc fisheye (equidistant).
Model unsupported bị reject. optical axes X-right, Y-down, Z-forward.

Timestamp RGB detection/mask exact match. Approximate sync slop 40 ms với depth/info;
mọi timestamp >0, không tương lai, age <=0.5 s, invalid data không giữ latest thành fresh.
use_sim_time được bật khi rosbag replay. QoS sensor-data cho inputs và outputs.

Contract orientation=null, orientation_valid=false; grasp_candidate=null/false.
Sphere quaternion identity chỉ để RViz vẽ sphere, không object orientation.

Tests synthetic: units, NaN/Inf/0, outliers, partial occlusion, deprojection center/edges,
distortion, timestamp mismatch/stale. Physical accuracy PENDING: đo khoảng cách bằng thước
ở nhiều pixel và nhiều bề mặt, lưu reference/estimated/error từng điểm.
Không tuyên bố mm-level accuracy hoặc verified grasp pose.
