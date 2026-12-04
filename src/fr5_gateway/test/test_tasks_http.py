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
