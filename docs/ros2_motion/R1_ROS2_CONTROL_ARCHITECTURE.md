# R1.5 — ros2_control và lifecycle FAIRINO

Hardware Interface là plugin nối các joint interfaces của ROS với thiết bị. Controller Manager quản lý lifecycle và vòng read–update–write. Joint State Broadcaster phát joint state. Joint Trajectory Controller (JTC) nội suy trajectory theo thời gian và ghi position setpoint vào command interface. Config mock hiện có dùng `fairino5_controller`, position state/command, 100 Hz.

| Điểm source | Hành vi quan sát |
|---|---|
| `fairino_hardware.xml:1–8`, implementation dòng 217–218 | Plugin `fairino_hardware/FairinoHardwareInterface`, lớp C++ `fairino_hardware::FairinoHardwareInterface`, base `hardware_interface::SystemInterface`. |
| `on_init` 5–65 | Kiểm tra một position command và một position state mỗi joint. Vòng read/write dùng cố định sáu joint. Cần bảo đảm cấu hình và mảng đúng kích thước. |
| `on_configure` | Không thấy override trong implementation. |
| exports 69–101 | Chỉ export position, interface velocity/effort nằm trong comment. |
| `on_activate` 105–147 | Tạo FRRobot, gọi RPC, chờ 200 ms, đọc vị trí ban đầu để khởi tạo command. Trả lỗi khi RPC hoặc feedback đầu thất bại. Không thấy gọi RobotEnable, Mode hoặc ServoMoveStart trực tiếp tại callback. Side effect từ SDK/firmware chưa kiểm chứng. Khi loop chạy, `write` đi vào đường gửi position. |
| `read` 163–179 | `GetActualJointPosDegree(1)`, degree → radian. Ở nhánh lỗi có biểu thức ERROR nhưng thiếu return, nên hàm vẫn trả OK và giữ state cũ. Không thấy kiểm tra freshness. SDK source cùng tag đọc cached feedback `robot_state_pkg`. |
| `write` 182–211 | Position radians → degrees qua ServoJ. Giá trị thời gian truyền 0,008 s, còn YAML update_rate 100 Hz (0,010 s). Chưa xác định tần số vendor yêu cầu. Gọi SDK trong loop, blocking/timing chưa đo. Kiểm tra finite có biên cuối loại joint 6. Lỗi ServoJ được log rồi vẫn trả OK. |
| `on_deactivate` 151–159 | Gọi StopMotion rồi CloseRPC, release pointer và trả SUCCESS. Return code hai API không được kiểm tra, thiếu xác nhận dừng. `release()` nhả ownership mà không delete. |

Evidence source pin `eea6fb85`. Các phát hiện trên là SOURCE_REVIEW_ONLY. [Implementation](https://github.com/FAIR-INNOVATION/frcobot_ros2/blob/eea6fb85abd4f3d6beb5913eaab37bf2161a220b/fairino_hardware_v4_0_2/src/fairino_hardware_interface.cpp) · [SDK source](https://github.com/FAIR-INNOVATION/fairino-cpp-sdk/blob/24cb86bc1b5868357c6277761c48f21e3d87954b/libfairino/src/src/Robot/robot.cpp#L4045)

```mermaid
flowchart LR
    M["move_group"] -->|"FollowJointTrajectory"| J["JTC"]
    CM["Controller Manager"] --> J
    CM --> HW["SystemInterface"]
    HW --> JSB["Joint State Broadcaster"]
    JSB -->|"joint_states"| M
    HW -.->|"R2 mock thay thế plugin vật lý"| Fake["GenericSystem"]
    HW -.->|"plugin vật lý, chưa được cấp phép"| SDK["FAIRINO SDK"]
```

```mermaid
sequenceDiagram
    participant C as Controller Manager
    participant H as FAIRINO Interface
    participant S as SDK
    C->>H: on_init và export position interfaces
    C->>H: on_activate
    H->>S: RPC và đọc vị trí đầu
    loop Chu kỳ controller
        C->>H: read
        H->>S: lấy joint feedback
        C->>C: JTC update
        C->>H: write
        H->>S: ServoJ position
    end
    C->>H: on_deactivate
    H->>S: StopMotion và CloseRPC
    H-->>C: SUCCESS theo implementation
```
