"""Expose the shared pure-Python acceptance suite to colcon's pytest runner."""
from pathlib import Path
import runpy

workspace = Path(__file__).resolve().parents[3]
# Source-only tests use the same suite locally and on Jetson, avoiding drift.
globals().update({name: value for name, value in runpy.run_path(str(workspace/'tests'/'test_baseline.py')).items()
                  if name.startswith('test_')})
