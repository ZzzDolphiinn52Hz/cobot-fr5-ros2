"""Authenticated HTTP/WS process, independent of ROS imports or execution."""
import asyncio
import hmac
import ipaddress
import json
import os
import socket
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect

from .telemetry import Telemetry, VERSION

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


def create_app(path, token):
    if not token.strip() or any(character.isspace() for character in token):
        raise ValueError('FR5_GATEWAY_TOKEN must be a nonempty bearer token without whitespace')
    expected = f'Bearer {token}'.encode()
    state = Telemetry()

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
        try:
            yield
        finally:
            transport.close()
            Path(path).unlink(missing_ok=True)

    app = FastAPI(version=VERSION, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.get('/api/v1/health', dependencies=[Depends(verify_rest)])
    async def health():
        return {'status': 'ok', 'version': VERSION}

    @app.get('/api/v1/capabilities', dependencies=[Depends(verify_rest)])
    async def capabilities():
        return {'schema_version': VERSION, 'telemetry': True, 'planning': False, 'execution': False}

    @app.get('/api/v1/robot/state', dependencies=[Depends(verify_rest)])
    async def robot_state():
        return state.snapshot()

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
    app = create_app(os.environ['FR5_GATEWAY_SOCKET'], os.environ['FR5_GATEWAY_TOKEN'])
    uvicorn.run(app, host=str(host), port=8081, proxy_headers=False, ws='websockets')
