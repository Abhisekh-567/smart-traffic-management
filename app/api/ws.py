"""WebSocket endpoint broadcasting live traffic & ambulance state."""

import asyncio
from typing import Set

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.api.routes import engine

ws_router = APIRouter()
connected_clients: Set[WebSocket] = set()


@ws_router.websocket("/ws/live")
async def live_traffic_stream(websocket: WebSocket) -> None:
    await websocket.accept()
    connected_clients.add(websocket)
    try:
        await websocket.send_json(engine.get_state())
        while True:
            # Keep connection alive and listen for optional ping/commands
            await asyncio.sleep(1.0)
            await websocket.send_json(engine.get_state())
    except WebSocketDisconnect:
        connected_clients.discard(websocket)
    except Exception:
        connected_clients.discard(websocket)
