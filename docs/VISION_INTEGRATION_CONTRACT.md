# Track C Interface Preparation — chưa triển khai bridge

Perception topic String chứa JSON version 1.0; không public REST endpoints.

```json
{
  "schema_version": "1.0",
  "source": "fr5_vision/opencv",
  "frame_id": "camera_color_optical_frame",
  "timestamp": 0.0,
  "timestamp_clock": "ros",
  "calibration_id": null,
  "calibration_valid": false,
  "objects": []
}
```

Ví dụ trên là schema illustration, timestamp=0 không hợp lệ ở runtime. Runtime dùng actual RGB stamp.
Object: object_id frame-local, class_name màu, confidence=null, detection_quality,
position_m nullable, position_semantics=visible_surface_sample, orientation=null,
orientation_valid=false, depth_valid, valid_depth_samples, localization_quality,
reason, grasp_candidate=null, grasp_candidate_valid=false.

Future bridge phải reject stale/invalid/calibration thiếu. SI meters chỉ đổi mm tại FAIRINO boundary,
không cho vision gửi MoveJ/MoveL/Jog/gripper. Không coi surface sample là TCP goal.
ROS timestamp theo /clock khi replay, không mặc định là UTC wall-clock trên Windows.

Services đã có code: get_latest trả success=false khi stale; get_health báo lý do/calibration=false.
Future typed get_calibration_status và detect_on_demand cần semantics freshness/request ID/timeouts;
chưa có actual implementation, không giả thành đã sẵn sàng.

Integration tương lai: Jetson → Vision Bridge → FastAPI → TaskPlanner → RobotService
→ MotionManager → FairinoSDKDriver. Owner approval, validation và independent safety không bị bỏ qua.
