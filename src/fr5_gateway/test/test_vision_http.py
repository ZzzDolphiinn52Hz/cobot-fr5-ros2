from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from fr5_gateway.server import create_app


def test_vision_endpoints_require_bearer_and_share_initial_snapshot():
    client = TestClient(create_app('/unused/socket', 'test-token', '/unused/motion', '/unused/vision'))
    assert client.get('/api/v1/vision/objects').status_code == 401
    headers = {'Authorization': 'Bearer test-token'}
    response = client.get('/api/v1/vision/objects', headers=headers)
    assert response.status_code == 200
    assert response.json()['stale'] is True
    with client.websocket_connect('/ws/v1/vision', headers=headers) as ws:
        assert ws.receive_json() == response.json()
    try:
        with client.websocket_connect('/ws/v1/vision'):
            raise AssertionError('unauthorized websocket accepted')
    except WebSocketDisconnect:
        pass
