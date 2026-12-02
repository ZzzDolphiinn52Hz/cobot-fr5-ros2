"""Run ROS-independent tests only; does not certify Jetson hardware."""
from pathlib import Path
import sys
import pytest

root = Path(__file__).resolve().parents[1]
for path in (root/'src').iterdir():
    sys.path.insert(0, str(path))
raise SystemExit(pytest.main([str(root/'tests'), '-q', '--junitxml='+str(root/'tests'/'offline-results.xml')]))
