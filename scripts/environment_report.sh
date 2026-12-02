#!/usr/bin/env bash
# Read-only inspection on Jetson. No sudo, installation or network changes.
set -u
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
mkdir -p "$root/artifacts"
report="$root/artifacts/environment-$(date -u +%Y%m%dT%H%M%SZ).txt"
exec > >(tee "$report") 2>&1
section() { printf '\n--- %s ---\n' "$1"; }
section 'Observation timestamp'; date -u --iso-8601=seconds
section 'Board/architecture'; tr -d '\0' < /proc/device-tree/model 2>/dev/null || true; printf '\n'; uname -m
section 'Ubuntu'; grep -E '^(NAME|VERSION|VERSION_ID|VERSION_CODENAME)=' /etc/os-release
section 'L4T'; if [[ -r /etc/nv_tegra_release ]]; then grep . /etc/nv_tegra_release; fi
section 'JetPack/CUDA/TensorRT/librealsense/ROS'; dpkg-query -W -f='${binary:Package} ${Version} ${Status}\n' 'nvidia-jetpack*' 'nvidia-l4t-core' 'cuda-*' 'libnvinfer*' '*realsense*' 'ros-humble-ros-base' 'ros-humble-cv-bridge' 'ros-humble-rviz2' 'python3-opencv' 2>/dev/null || true
section 'CUDA compiler'; command -v nvcc >/dev/null && nvcc --version || true
section 'Python capabilities'; python3 -c 'import importlib.util,sys; print(sys.version); print({n: importlib.util.find_spec(n) is not None for n in ["cv2","numpy","pyrealsense2","tensorrt"]})'
section 'ROS'; if [[ -r /opt/ros/humble/setup.bash ]]; then set +u; source /opt/ros/humble/setup.bash; set -u; printf 'ROS_DISTRO=%s\n' "${ROS_DISTRO:-}"; timeout 45s ros2 doctor --report || true; ros2 pkg list; ros2 launch realsense2_camera rs_launch.py --show-args; fi
section 'Existing workspace roots'; find "$HOME" -maxdepth 3 -type d \( -name src -o -name install \) -not -path "$HOME/snap/*" 2>/dev/null
section 'RAM'; free -h
section 'Storage'; df -h "$HOME"
section 'USB'; lsusb; lsusb -t
section 'Camera permissions'; id; ls -l /dev/video* /dev/bus/usb/*/* 2>/dev/null
section 'RealSense udev rules'; grep -l -i 'realsense\|8086' /etc/udev/rules.d/* /lib/udev/rules.d/* 2>/dev/null || true
section 'Existing camera process'; pgrep -af 'realsense2_camera|realsense-viewer|rs-enumerate' || true
section 'Device enumeration'; if command -v rs-enumerate-devices >/dev/null; then timeout 20s rs-enumerate-devices; else printf 'rs-enumerate-devices not installed; camera driver launch log needed for firmware/model.\n'; fi
section 'Resource sample'; command -v tegrastats >/dev/null && timeout 5s tegrastats --interval 1000 || true
printf '\nReport: %s\n' "$report"
