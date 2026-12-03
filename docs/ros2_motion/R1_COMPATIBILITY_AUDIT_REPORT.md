# R1 — FAIRINO ROS 2 và MoveIt 2 Compatibility Audit

Ngày 03/12/2026, TeleKin Jetson ARM64. Baseline Vision `3de5b27`. Audit ở nhánh `feature/r1-ros2-compatibility-audit`.

## Kết luận điều hành

- **R2 FAKE HARDWARE READINESS — CONDITIONAL GO.** Humble ARM64 có thư viện MoveIt 2 và ros2_control phù hợp để chuẩn bị mock. Xacro xác nhận GenericSystem và cấu hình j1–j6 khớp. Điều kiện gồm duyệt R1, chuẩn hóa config/manifest, dùng overlay mock cô lập và kiểm plugin trước launch.
- **R6 PHYSICAL HARDWARE READINESS — NOT AUTHORIZED.** Chưa biết firmware thực tế, chưa xác minh stop/freshness và variant vật lý. Wrapper nguyên bản link thất bại với ELF x86. Bản sao audit link được với SDK AArch64 cùng mốc. Cần xác minh ABI/runtime và khắc phục lỗi lifecycle trước khi xem xét test thiết bị.

## Kết quả và evidence

| Phạm vi | Verification status | Kết luận | Evidence |
|---|---|---|---|
| Jetson baseline và dependency | VERIFIED | Ubuntu 22.04.5 aarch64, Humble, MoveIt 2.5.10, ros2_control 2.54.4, controllers 2.54.1 | [Environment, phiên bản và lệnh](R1_ENVIRONMENT_AUDIT.md) |
| FAIRINO chính thức | SOURCE_REVIEW_ONLY | ROS tag 4.0.2 commit `eea6fb85abd4f3d6beb5913eaab37bf2161a220b`. SDK tag 2.4.2 commit `24cb86bc1b5868357c6277761c48f21e3d87954b` | [Nguồn chính thức, branch/tag và license](R1_FAIRINO_DRIVER_REVIEW.md) |
| Firmware | UNKNOWN / BLOCKED | Ma trận mapping theo tag đã lập. Controller TeleKin chưa có About record | [Firmware matrix](R1_FIRMWARE_COMPATIBILITY.md) |
| Native ELF và build/link | BLOCKED upstream, COMPILE_VERIFIED ở bản sao ARM64 | x86 lỗi `file in wrong format`. AArch64 package build qua GNU linker với no-undefined | [ABI, lệnh, log và warnings](R1_ARM64_COMPATIBILITY.md) |
| Lifecycle ros2_control | SOURCE_REVIEW_ONLY | Position-only. read/write che lỗi SDK. Deactivate thiếu xác nhận dừng | [Source lines, sequence và component diagram](R1_ROS2_CONTROL_ARCHITECTURE.md) |
| Model và joint mapping | VERIFIED ở mức file, NOT_TESTED vật lý | URDF UI/vendor trùng SHA-256, SRDF/JTC j1–j6 trùng. Cần xác minh sign, offset, TCP và giới hạn controller | [Origin, axes, giới hạn và mapping](R1_ROBOT_MODEL_MAPPING.md) |
| MoveIt | VERIFIED tĩnh, NOT_TESTED runtime | Build config, expand Xacro mock, import Action, parse OMPL qua config builder. Warehouse Mongo chưa cài | [MoveIt 2 và lựa chọn R4](R1_MOVEIT2_COMPATIBILITY.md) |
| Motion/gripper | SOURCE_REVIEW_ONLY | Có SDK paths và action interfaces. Còn việc adapter, feedback và đối chiếu capability thật | [Capability matrix](R1_MOTION_CAPABILITY_MATRIX.md) |
| Stop, cancel, disconnect | BLOCKED physical | Goal cancel, SDK stop và hardware safety có bằng chứng riêng cần thu. OOB legacy chưa xác nhận dùng trong ROS mode | [Failure matrix](R1_STOP_AND_FAILURE_AUDIT.md) |
| Command authority | SOURCE_REVIEW_ONLY và thiết kế | Jetson thực thi ROS 2 mode. Lease độc quyền, operator transition, cô lập action graph | [Authority design](R1_COMMAND_AUTHORITY_DESIGN.md) |
| Gateway | NOT_TESTED, đề xuất | HTTPS versioned, plan/execute tách, execution ownership và unknown outcome | [Yêu cầu cho A1/R4](R1_GATEWAY_REQUIREMENTS.md) |
| Tài nguyên và Vision regression | VERIFIED trong phép đo R1 | Test 41/41 trước/sau, build 5 package, camera-only và pipeline live. Có bất thường RGB probe và lỗi race khi shutdown localizer | [Số đo và log](R1_RESOURCE_ASSESSMENT.md) |
| R2 | NOT_TESTED | Kế hoạch 10 bước, không cần hardware SDK cho mock | [Kế hoạch R2](R2_IMPLEMENTATION_PLAN.md) |

## ROS 2 architecture dự kiến

```mermaid
flowchart LR
    subgraph Win["Windows · cobot-fr5-ui"]
      React["React / FastAPI"] --> MM["RobotService / MotionManager"]
      MM --> Adapter["ROS2Driver"]
    end
    subgraph Jetson["Jetson · cobot-fr5-ros2"]
      Gateway["Restricted Gateway · tương lai"] --> Executor["Planner / Executor"]
      Executor --> M["MoveIt 2"]
      M --> J["Joint Trajectory Controller"]
      J --> Control["Controller Manager / ros2_control"]
      Vision["RGB-D → detection → localization"] -.-> Scene["Planning Scene · tương lai"]
      Scene -.-> M
      Control --> Mock["GenericSystem · R2"]
      Control -.-> Hardware["FAIRINO Hardware Interface · physical mode"]
    end
    Adapter -.-> Gateway
    Hardware -.-> FR5["Controller Box / FR5"]
```

## Blocker và bàn giao

Trước R2, duyệt R1 và thực hiện preflight mock. Mongo là optional nếu bỏ warehouse, moveit_py/MTC chưa cần cho baseline. Trước R6, cần vendor xác nhận version/ABI/firmware, model/mapping và semantics stop, xử lý lỗi read/write/deactivate, đo timeout và stationary evidence, review quyền điều khiển và chấp thuận test riêng. Build/link chưa chứng minh packet compatibility, dừng vật lý hay động lực học.

R1 chỉ chạy build, phân tích tĩnh và camera Vision. Không có kết nối tới FR5, không launch controller manager hoặc MoveIt runtime, không có robot motion hay nâng cấp hệ thống. Các package Vision và UI không bị chỉnh source. Không có Gateway hoặc ROS2Driver mới. Bàn giao R1 để System Architect và Project Owner nghiệm thu. [Trạng thái dự án](../PROJECT_STATUS.md)
