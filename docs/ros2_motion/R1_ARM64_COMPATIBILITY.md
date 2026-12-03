# R1.3 — ARM64, ABI và compile-only

**Kết quả:** wrapper nguyên bản `BLOCKED` khi link trên Jetson; bản sao audit kết hợp SDK AArch64 chính thức cùng mốc `COMPILE_VERIFIED`. Dùng archive SDK `arm3588.zip` để kiểm tra ABI, chưa có chứng nhận Jetson hoặc bằng chứng tương thích controller.

| SDK artifact | Machine | SONAME | Symbol versions tối đa thấy |
|---|---|---|---|
| ROS wrapper `fairino_hardware_v4_0_2/libfairino/lib/libfairino.so.2.4.2` | x86-64 | libfairino.so.2 | GLIBC_2.34, GLIBCXX_3.4.29, CXXABI_1.3.9 |
| SDK `x86.zip` | x86-64 | libfairino.so.2 | GLIBC_2.34, GLIBCXX_3.4.29, CXXABI_1.3.9 |
| SDK `arm3399.zip` | AArch64 | libfairino.so.2 | GLIBC_2.17, GLIBCXX_3.4.21, CXXABI_1.3.9 |
| SDK `arm3568.zip` | AArch64 | libfairino.so.2 | GLIBC_2.25, không thấy GLIBCXX/CXXABI version requirements trong ELF |
| SDK `arm3588.zip` | AArch64 | libfairino.so.2 | GLIBC_2.25, GLIBCXX_3.4.22, CXXABI_1.3.9 |

Dùng `file`, `readelf -h/-d/-V` trên các ELF và `sha256sum`. NEEDED gồm `libstdc++.so.6`, `libm.so.6`, `libgcc_s.so.1`, `libc.so.6`. Các alias trong ROS trỏ tới file versioned, CMake link trực tiếp file versioned. Không thấy archive tĩnh trong các package ROS đã xét. Các file versioned khác dưới `fairino_hardware_v3_8_2_11` đến `fairino_hardware_v4_0_1` cũng là x86-64 theo `file`. Driver header có API C++ `FRRobot` và struct SDK. Header ROS và header SDK tag không byte-identical. Thành công ở link xác nhận resolve symbol, còn layout và semantics runtime cần xác minh. SDK repo có source C++, build SDK từ source chưa thử. [Wrapper CMake:67–68,108–121](https://github.com/FAIR-INNOVATION/frcobot_ros2/blob/eea6fb85abd4f3d6beb5913eaab37bf2161a220b/fairino_hardware_v4_0_2/CMakeLists.txt#L64-L121) · [SDK Linux archives](https://github.com/FAIR-INNOVATION/fairino-cpp-sdk/tree/24cb86bc1b5868357c6277761c48f21e3d87954b/linux/libfairino/lib)

Đo bằng GCC/G++ 11.4.0, CMake 3.22.1, glibc 2.35 và libstdc++ 12.3.0 cung cấp tới GLIBCXX_3.4.30. Humble underlay có ros2_control 2.54.4. Các lệnh chạy trong workspace audit riêng trên Jetson sau khi source Humble.

```bash
CMAKE_BUILD_PARALLEL_LEVEL=2 MAKEFLAGS=-j2 colcon build \
  --base-paths fairino_msgs fairino_hardware_v4_0_2 fairino_description fairino5_v6_moveit2_config \
  --parallel-workers 1 --cmake-args -DBUILD_TESTING=OFF
```

Ba package description/messages/config build được. Hardware package dừng ở link, exit 2 sau 2 phút 27 giây toàn lượt:

```text
/usr/bin/ld: .../libfairino.so.2.4.2: error adding symbols: file in wrong format
collect2: error: ld returned 1 exit status
Summary: 3 packages finished
  1 package failed: fairino_hardware_v4_0_2
```

Lượt hai dùng bản sao `arm64/fairino_hardware_v4_0_2` và cài đúng artifact AArch64 2.4.2 vào vị trí CMake yêu cầu. SHA-256 `383a6e399818d363e1b553e965ad3e6939b6716110a422014083b13ab4711ac7`. Không patch CMake hay wrapper.

```bash
CMAKE_BUILD_PARALLEL_LEVEL=2 MAKEFLAGS=-j2 colcon --log-base log-arm64 build \
  --base-paths fairino_msgs arm64/fairino_hardware_v4_0_2 \
  --build-base build-arm64 --install-base install-arm64 --parallel-workers 1 \
  --cmake-args -DBUILD_TESTING=OFF '-DCMAKE_SHARED_LINKER_FLAGS=-Wl,--no-undefined'
```

```text
Finished <<< fairino_hardware_v4_0_2 [2min 0s]
Summary: 2 packages finished [2min 19s]
libfairino_hardware.so: ELF 64-bit LSB shared object, ARM aarch64
ros2_cmd_server: ELF 64-bit LSB pie executable, ARM aarch64
NEEDED: libfairino.so.2
```

Warnings chính gồm `statement has no effect` ở nhánh read, `control reaches end of non-void function`, VLA, unused parameter, string literal → `char*` và biến `speed` có thể chưa khởi tạo. Log gốc `vendor-build.log`, `arm64-build.log` trong workspace audit bên Jetson. Build không chạy plugin/executable đã sinh. Cần xác nhận SDK target, license và ABI với vendor trước R6. R2 fake có thể chỉ dùng description/config, không cần link SDK.
