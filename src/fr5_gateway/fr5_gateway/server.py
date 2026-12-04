"""Authenticated HTTP/WS process, independent of ROS imports or execution."""
import asyncio
import hmac
import ipaddress
import json
import math
import os
import socket
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, ConfigDict, field_validator
from typing import Literal

from .telemetry import Telemetry, VERSION
from .vision import VisionRegistry

PRIVATE_NETWORKS = tuple(ipaddress.ip_network(network)
                         for network in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'))


class LocalReceiver(asyncio.DatagramProtocol):
    def __init__(self, state):
        self.state = state

    def datagram_received(self, data, _address):
        if len(data) > 1024:
            return
        try:
            self.state.update(json.loads(data))
        except (ValueError, KeyError, TypeError, OverflowError):
            return


class PlanRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    joint_positions_rad: list[float]
    velocity_scaling: float

    @field_validator('joint_positions_rad')
    @classmethod
    def validate_joints(cls, values):
        if len(values) != 6 or not all(math.isfinite(value) for value in values):
            raise ValueError('Six finite joint positions required')
        return values

    @field_validator('velocity_scaling')
    @classmethod
    def validate_scale(cls, value):
        if not math.isfinite(value) or not 0 < value <= 1:
            raise ValueError('velocity_scaling must be in (0, 1]')
        return value


class TaskPlanRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    object_id: str
    pick_position_m: list[float] | None = None
    place_position_m: list[float]

    @field_validator('object_id')
    @classmethod
    def validate_object(cls, value):
        if not value.strip() or len(value) > 80:
            raise ValueError('object_id must have 1–80 characters')
        return value

    @field_validator('pick_position_m', 'place_position_m')
    @classmethod
    def validate_position(cls, value):
        if value is None:
            return value
        if len(value) != 3 or not all(math.isfinite(v) for v in value):
            raise ValueError('Three finite coordinates required')
        return value


class TaskExecutionRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    task_plan_id: str
    request_id: str


class ExecutionRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    plan_id: str
    request_id: str


async def call_motion(path, request, timeout=22):
    writer = None
    try:
        reader, writer = await asyncio.wait_for(asyncio.open_unix_connection(path, limit=4 * 1024 * 1024), 2)
        writer.write((json.dumps(request, allow_nan=False) + '\n').encode())
        await writer.drain()
        data = await asyncio.wait_for(reader.readline(), timeout)
        result = json.loads(data)
    except (OSError, asyncio.TimeoutError, ValueError):
        raise HTTPException(503, 'Motion backend unavailable or outcome unknown')
    finally:
        if writer:
            writer.close()
            await writer.wait_closed()
    if result['status'] != 200:
        raise HTTPException(result['status'], result['error'])
    return result['data']


class VisionReceiver(asyncio.DatagramProtocol):
    def __init__(self, state):
        self.state = state

    def datagram_received(self, data, _address):
        if len(data) > 65507:
            return
        try:
            self.state.update(json.loads(data))
        except (ValueError, KeyError, TypeError, OverflowError):
            return


def create_app(path, token, motion_path=None, vision_path=None):
    if not token.strip() or any(character.isspace() for character in token):
        raise ValueError('FR5_GATEWAY_TOKEN must be a nonempty bearer token without whitespace')
    expected = f'Bearer {token}'.encode()
    state = Telemetry()
    vision = VisionRegistry()

    def authorized(header):
        return hmac.compare_digest((header or '').encode(), expected)

    def verify_rest(authorization: str = Header(default='')):
        if not authorized(authorization):
            raise HTTPException(401, 'Unauthorized', headers={'WWW-Authenticate': 'Bearer'})

    @asynccontextmanager
    async def lifespan(_app):
        directory = Path(path).parent
        if directory.stat().st_uid != os.getuid() or directory.stat().st_mode & 0o077:
            raise RuntimeError('Gateway socket directory must be private and owned by this user')
        if os.path.lexists(path):
            raise RuntimeError('Gateway socket path already exists')
        loop = asyncio.get_running_loop()
        transport, _ = await loop.create_datagram_endpoint(
            lambda: LocalReceiver(state), local_addr=path, family=socket.AF_UNIX)
        vision_transport = None
        try:
            if vision_path:
                if Path(vision_path).parent != directory or os.path.lexists(vision_path):
                    raise RuntimeError('Invalid vision socket path')
                vision_transport, _ = await loop.create_datagram_endpoint(
                    lambda: VisionReceiver(vision), local_addr=vision_path, family=socket.AF_UNIX)
            yield
        finally:
            if vision_transport:
                vision_transport.close()
                Path(vision_path).unlink(missing_ok=True)
            transport.close()
            Path(path).unlink(missing_ok=True)

    app = FastAPI(version=VERSION, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.get('/api/v1/health', dependencies=[Depends(verify_rest)])
    async def health():
        return {'status': 'ok', 'version': '0.5'}

    @app.get('/api/v1/capabilities', dependencies=[Depends(verify_rest)])
    async def capabilities():
        return {'schema_version': '0.5', 'hardware_mode': 'fake', 'telemetry': True, 'planning': True, 'execution': True}

    @app.get('/api/v1/robot/state', dependencies=[Depends(verify_rest)])
    async def robot_state():
        return state.snapshot()

    @app.post('/api/v1/plans', dependencies=[Depends(verify_rest)])
    async def create_plan(body: PlanRequest):
        result = await call_motion(motion_path, {'method': 'plan', 'body': body.model_dump()})
        result['session_id'] = state.session
        return result

    @app.post('/api/v1/executions', dependencies=[Depends(verify_rest)])
    async def create_execution(body: ExecutionRequest):
        return await call_motion(motion_path, {'method': 'execute', 'body': body.model_dump()})

    @app.get('/api/v1/executions/{execution_id}', dependencies=[Depends(verify_rest)])
    async def execution_status(execution_id: str):
        return await call_motion(motion_path, {'method': 'get', 'id': execution_id})

    @app.post('/api/v1/executions/{execution_id}/cancel', dependencies=[Depends(verify_rest)])
    async def cancel_execution(execution_id: str):
        return await call_motion(motion_path, {'method': 'cancel', 'id': execution_id})

    @app.post('/api/v1/tasks/plans', dependencies=[Depends(verify_rest)])
    async def create_task_plan(body: TaskPlanRequest):
        result = await call_motion(motion_path, {'method': 'task_plan', 'body': body.model_dump(exclude_none=True)}, timeout=140)
        result['session_id'] = state.session
        return result

    @app.post('/api/v1/tasks/executions', dependencies=[Depends(verify_rest)])
    async def execute_task(body: TaskExecutionRequest):
        return await call_motion(motion_path, {'method': 'task_execute', 'body': body.model_dump()})

    @app.get('/api/v1/tasks/executions/{execution_id}', dependencies=[Depends(verify_rest)])
    async def task_status(execution_id: str):
        return await call_motion(motion_path, {'method': 'task_get', 'id': execution_id})

    @app.post('/api/v1/tasks/executions/{execution_id}/cancel', dependencies=[Depends(verify_rest)])
    async def task_cancel(execution_id: str):
        return await call_motion(motion_path, {'method': 'task_cancel', 'id': execution_id})

    @app.get('/api/v1/vision/objects', dependencies=[Depends(verify_rest)])
    async def vision_objects(source: Literal['real', 'simulated'] = 'real'):
        if source == 'simulated':
            return await call_motion(motion_path, {'method': 'simulated_objects'})
        return vision.snapshot()

    @app.websocket('/ws/v1/vision')
    async def vision_stream(websocket: WebSocket, source: Literal['real', 'simulated'] = 'real'):
        if not authorized(websocket.headers.get('authorization')):
            await websocket.close(code=1008)
            return
        await websocket.accept()
        try:
            while True:
                if source == 'simulated':
                    try:
                        snapshot = await call_motion(motion_path, {'method': 'simulated_objects'})
                    except HTTPException as error:
                        await websocket.close(code=1013, reason=error.detail)
                        return
                else:
                    snapshot = vision.snapshot()
                await websocket.send_json(snapshot)
                await asyncio.sleep(0.2)
        except (WebSocketDisconnect, OSError):
            pass

    @app.websocket('/ws/v1/telemetry')
    async def telemetry(websocket: WebSocket):
        if not authorized(websocket.headers.get('authorization')):
            await websocket.close(code=1008)
            return
        await websocket.accept()
        try:
            while True:
                await websocket.send_json(state.snapshot())
                await asyncio.sleep(0.1)
        except (WebSocketDisconnect, OSError):
            pass

    return app


def main():
    host = ipaddress.IPv4Address(os.environ['FR5_GATEWAY_BIND'])
    if not any(host in network for network in PRIVATE_NETWORKS):
        raise ValueError('FR5_GATEWAY_BIND must be the IPv4 address of the private development LAN')
    app = create_app(os.environ['FR5_GATEWAY_SOCKET'], os.environ['FR5_GATEWAY_TOKEN'], os.environ['FR5_MOTION_SOCKET'], os.environ['FR5_VISION_SOCKET'])
    uvicorn.run(app, host=str(host), port=8081, proxy_headers=False, ws='websockets')
