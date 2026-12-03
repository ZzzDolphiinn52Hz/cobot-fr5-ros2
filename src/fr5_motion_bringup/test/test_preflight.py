import pytest

from fr5_motion_bringup import preflight


def test_rejects_external_interface(monkeypatch):
    monkeypatch.setattr(preflight.socket, 'if_nameindex', lambda: [(1, 'lo'), (2, 'eth0')])
    with pytest.raises(RuntimeError, match='loopback-only'):
        preflight.require_isolated_network()


def test_rejects_physical_plugin():
    robot = """<robot><ros2_control type="system"><hardware>
        <plugin>fairino_hardware/FairinoHardwareInterface</plugin>
        </hardware></ros2_control></robot>"""
    with pytest.raises(ValueError, match='only mock_components'):
        preflight.validate_description(robot)
