# M4.1 — Task Planner, checkpoint offline

Trạng thái hiện tại là **IN PROGRESS**. Package `fr5_task_planner` có GraspPlanner, TaskPlanner, TaskExecutor và simulated gripper. Fixture dùng vật ảo trong base_link. Test mock xác nhận tám stage theo thứ tự, state và scene được truyền qua các lần planning, trajectory rỗng ở gripper stages, và simulated gripper thực hiện đóng/mở.

```bash
PYTHONPATH=src/fr5_task_planner python3 -m pytest -q src/fr5_task_planner/test
```

Kết quả 2/2 trên môi trường local ngày 04/12/2026. Bộ khung yêu cầu motion adapter với `scene`, `attach`, `detach`, `plan_pose`, `add_object`, `attach_object`, `detach_object`, `execute_trajectory` và `cancel`. Các mock test không thực hiện ROS calls.

Chưa có MoveIt adapter cho Cartesian path/pose, TCP/gripper collision geometry, planning scene diff thực, task registry hoặc các endpoint Gateway v0.4. Chưa có cơ chế task execution ownership, freshness, expiry, start-state validation và idempotency dùng chung M2. Chưa thể chạy live demo hoặc tuyên bố contract v0.4 hoạt động. Chưa có ROS 2 runtime và Jetson để kiểm tra các thành phần này. Cần hoàn thiện adapter và integration, sau đó chạy tests mock đầy đủ và live GenericSystem trước khi nghiệm thu.
