import asyncio
from unittest.mock import patch

from fastapi.testclient import TestClient

from fr5_gateway.server import create_app


def test_task_routes_and_authentication():
    app = create_app('/unused/socket', 'test-token', '/unused/motion')
    client = TestClient(app)
    assert client.post('/api/v1/tasks/plans', json={}).status_code == 401
    headers = {'Authorization': 'Bearer test-token'}
    calls = []

    async def backend(path, request, timeout=22):
        calls.append(request)
        return {'status': 'planned', 'stages': [], 'execution_id': 'test'}

    with patch('fr5_gateway.server.call_motion', backend):
        response = client.post('/api/v1/tasks/plans', headers=headers, json={
            'object_id': 'cube', 'pick_position_m': [.4,0,.2], 'place_position_m': [.3,0,.2]})
        assert response.status_code == 200 and response.json()['session_id']
        assert client.post('/api/v1/tasks/executions', headers=headers, json={
            'task_plan_id': 'test', 'request_id': 'test'}).status_code == 200
        assert client.get('/api/v1/tasks/executions/test', headers=headers).status_code == 200
        assert client.post('/api/v1/tasks/executions/test/cancel', headers=headers).status_code == 200
        assert [x['method'] for x in calls] == ['task_plan','task_execute','task_get','task_cancel']
        assert client.post('/api/v1/tasks/plans', headers=headers, json={
            'object_id': 'cube', 'pick_position_m': [1,2], 'place_position_m': [1,2,3]}).status_code == 422


def test_object_id_only_and_separate_simulated_vision():
    app = create_app('/unused/socket', 'test-token', '/unused/motion')
    client = TestClient(app)
    headers = {'Authorization': 'Bearer test-token'}
    calls = []

    async def backend(path, request, timeout=22):
        calls.append(request)
        return {'source': 'simulated', 'calibration_valid': False, 'objects': []}

    with patch('fr5_gateway.server.call_motion', backend):
        response = client.post('/api/v1/tasks/plans', headers=headers, json={
            'object_id': 'sim_red_01', 'place_position_m': [.35,-.2,.2]})
        assert response.status_code == 200
        assert 'pick_position_m' not in calls[-1]['body']
        sim = client.get('/api/v1/vision/objects?source=simulated', headers=headers)
        assert sim.json()['source'] == 'simulated'
        real = client.get('/api/v1/vision/objects', headers=headers)
        assert real.json()['source'] is None
        with client.websocket_connect('/ws/v1/vision?source=simulated', headers=headers) as ws:
            assert ws.receive_json()['source'] == 'simulated'
