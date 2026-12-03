# R1.4 — Controller software, firmware và SDK

| Controller software | ROS tag/commit | SDK Linux | Kết luận |
|---|---|---|---|
| 4.0.2 (target được ghi trên tag) | `V3.0.0_RobotV4.0.2` / `eea6fb85` | `v2.4.2-robot4.0.2` / `24cb86bc`, SONAME 2 | SOURCE_REVIEW_ONLY, tag và CMake tương ứng. Chưa xác nhận patch firmware từng thiết bị |
| 4.0.1 | `V3.0.0_RobotV4.0.1` / `e37ccd63` | 2.4.1 `v2.4.1-robot4.0.1` | SOURCE_REVIEW_ONLY, candidate nếu About khớp |
| 3.9.9 | `V3.0.0_RobotV3.9.9` / `3df2c4fd` | 2.3.9 `v2.3.9-robot3.9.9` | SOURCE_REVIEW_ONLY, không ngoại suy sang 4.x |
| FR5 TeleKin | UNKNOWN | SDK Windows có trong source UI, phiên bản controller lắp đặt UNKNOWN | BLOCKED với physical. Tài liệu UI `README.md:79,156` yêu cầu kiểm tra phiên bản, không cung cấp số phiên bản đang chạy |

Plugin mở SDK RPC trong activation. Feedback đọc qua API SDK và trạng thái cached, khác với contract Gateway dự kiến. Cần xác nhận với vendor protocol, option TLS, phiên bản software/control box/firmware, model/variant, hỗ trợ ARM64 và hành vi mất kết nối/stop của đúng cặp phiên bản. Project Owner đọc **System Settings → About** trên WebApp hoặc teach pendant, ghi model, Web version, control-box software, firmware và hardware revision. Không cần thử kết nối RPC để lấy các thông tin này. [Vendor About](https://fairino-doc-en.readthedocs.io/4.0.1/CobotsManual/system.html#about) · [ROS tags](https://github.com/FAIR-INNOVATION/frcobot_ros2/tags) · [SDK tags](https://github.com/FAIR-INNOVATION/fairino-cpp-sdk/tags)
