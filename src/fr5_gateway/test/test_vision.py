import json
from pathlib import Path

import pytest

from fr5_gateway import vision


def fixture():
    return json.loads((Path(__file__).parent / 'vision_fixture.json').read_text())


def test_mock_snapshot_never_invents_calibration(monkeypatch):
    reg = vision.VisionRegistry()
    data = fixture()
    data.update(calibration_valid=True, calibration_id='invented')
    data['objects'][0]['base_position_m'] = [1, 2, 3]
    reg.update(data)
    snapshot = reg.snapshot()
    assert snapshot['source'] == 'mock'
    assert snapshot['objects'][0]['base_position_m'] is None
    assert not snapshot['calibration_valid']
    stamp = snapshot['timestamp']
    reg.update(data)
    monkeypatch.setattr(vision.time, 'monotonic', lambda: reg.received + 2)
    assert reg.snapshot()['stale']
    assert reg.snapshot()['timestamp'] == stamp
    assert reg.snapshot()['sequence'] == 1


def test_rejects_bad_object():
    data = fixture()
    data['objects'][0]['position_m'] = [1, 2, float('nan')]
    with pytest.raises(ValueError):
        vision.VisionRegistry().update(data)
