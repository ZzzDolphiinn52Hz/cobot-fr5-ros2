import time

import pytest

from fr5_gateway import telemetry


def test_reorders_joint_names_and_rejects_bad_state():
    assert telemetry.ordered_positions(
        ['j6', 'j3', 'j2', 'j1', 'j4', 'j5'], [6, 3, 2, 1, 4, 5]
    ) == [1, 2, 3, 4, 5, 6]
    with pytest.raises(KeyError):
        telemetry.ordered_positions(['j1'], [0.0])
    with pytest.raises(ValueError):
        telemetry.ordered_positions(telemetry.JOINTS, [float('nan')] * 6)


def test_timestamp_and_sequence_survive_stale_transition(monkeypatch):
    state = telemetry.Telemetry()
    assert state.snapshot()['timestamp'] is None
    assert state.snapshot()['stale']
    stamp = time.time_ns() - 10**7
    packet = {'stamp_ns': stamp, 'positions': [0.25] * 6}
    state.update(packet)
    fresh = state.snapshot()
    assert fresh['connected'] and fresh['sequence'] == 1
    state.update(packet)
    monkeypatch.setattr(telemetry.time, 'monotonic_ns',
                        lambda: state.received_ns + telemetry.MAX_AGE_NS)
    stale = state.snapshot()
    assert stale['timestamp'] == fresh['timestamp']
    assert stale['sequence'] == fresh['sequence']
    assert stale['stale'] and not stale['connected']
