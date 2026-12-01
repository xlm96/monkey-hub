import hmac
import json
import logging
from typing import Optional

import anyio
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect, status

from shared.protocol.enums import DeviceStatus

from ..config import settings
from ..db.models import Device, TaskDeviceRun
from ..db.session import AsyncSessionLocal
from ..services.auth import decode_access_token
from .manager import ws_manager
from .screen_hub import screen_hub

logger = logging.getLogger("monkeyhub.ws.routes")
router = APIRouter(tags=["ws"])


@router.websocket("/ws/agent")
async def agent_ws_endpoint(
    websocket: WebSocket,
    token: Optional[str] = Query(default=None),
):
    auth_token = token
    if not auth_token:
        header_auth = websocket.headers.get("authorization", "")
        if header_auth.lower().startswith("bearer "):
            auth_token = header_auth.split(" ", 1)[1].strip()

    if not auth_token or not hmac.compare_digest(auth_token, settings.agent_token):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Invalid agent token")
        return

    await websocket.accept()
    current_agent_id: Optional[str] = None
    try:
        while True:
            raw_text = await websocket.receive_text()
            new_agent_id = await ws_manager.handle_agent_message(current_agent_id, raw_text)
            if new_agent_id and new_agent_id != current_agent_id:
                current_agent_id = new_agent_id
                await ws_manager.register_agent_ws(current_agent_id, websocket)
    except WebSocketDisconnect:
        logger.info("Agent disconnected: %s", current_agent_id)
    except Exception as exc:
        logger.exception("Agent WS error (%s): %s", current_agent_id, exc)
    finally:
        with anyio.CancelScope(shield=True):
            await ws_manager.unregister_agent(current_agent_id, websocket)


@router.websocket("/ws/runs/{run_id}/logs")
async def web_run_logs_ws(
    websocket: WebSocket,
    run_id: str,
    token: Optional[str] = Query(default=None),
):
    if not token or not decode_access_token(token):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Unauthorized")
        return

    factory = ws_manager._get_session_factory()
    async with factory() as db:
        run = await db.get(TaskDeviceRun, run_id)
        if not run:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Run not found")
            return
        agent_id = run.agent_id

    await websocket.accept()
    await ws_manager.subscribe_run_logs(run_id, agent_id, websocket)
    try:
        while True:
            # Keep connection alive; ignore ping frames/messages from browser
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        with anyio.CancelScope(shield=True):
            await ws_manager.unsubscribe_run_logs(run_id, websocket)


@router.websocket("/ws/devices/{serial}/screen")
async def web_device_screen_ws(
    websocket: WebSocket,
    serial: str,
    token: Optional[str] = Query(default=None),
    max_size: int = Query(default=720),
    max_fps: int = Query(default=15),
    bit_rate: int = Query(default=2_000_000),
):
    if not token or not decode_access_token(token):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Unauthorized")
        return

    factory = ws_manager._get_session_factory()
    async with factory() as db:
        dev = await db.get(Device, serial)
        if not dev:
            await websocket.accept()
            await websocket.send_text(
                json.dumps({"type": "screen.status", "state": "error", "message": "设备不存在"}, ensure_ascii=False)
            )
            await websocket.close()
            return
        agent_id = dev.agent_id
        dev_status = dev.status

    await websocket.accept()
    if not ws_manager.is_agent_online(agent_id):
        await websocket.send_text(
            json.dumps(
                {"type": "screen.status", "state": "error", "message": "设备所属宿主机 Agent 不在线"},
                ensure_ascii=False,
            )
        )
        await websocket.close()
        return

    if dev_status in (DeviceStatus.OFFLINE.value, DeviceStatus.UNAUTHORIZED.value):
        await websocket.send_text(
            json.dumps(
                {
                    "type": "screen.status",
                    "state": "error",
                    "message": f"设备当前不可用 ({dev_status})，请检查 USB 连接或授权",
                },
                ensure_ascii=False,
            )
        )
        await websocket.close()
        return

    await screen_hub.add_viewer(
        serial=serial,
        agent_id=agent_id,
        ws=websocket,
        max_size=max_size,
        max_fps=max_fps,
        bit_rate=bit_rate,
        send_to_agent=ws_manager.send_to_agent,
    )
    try:
        while True:
            raw_text = await websocket.receive_text()
            try:
                msg = json.loads(raw_text)
            except Exception:
                continue
            if msg.get("type") == "screen.config":
                await screen_hub.update_config(
                    serial=serial,
                    max_size=msg.get("max_size", max_size),
                    max_fps=msg.get("max_fps", max_fps),
                    bit_rate=msg.get("bit_rate", bit_rate),
                    send_to_agent=ws_manager.send_to_agent,
                )
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        with anyio.CancelScope(shield=True):
            await screen_hub.remove_viewer(serial, websocket, ws_manager.send_to_agent)


@router.websocket("/ws/agent/screen/{serial}")
async def agent_screen_ws(
    websocket: WebSocket,
    serial: str,
    session_id: str = Query(...),
    token: Optional[str] = Query(default=None),
):
    auth_token = token
    if not auth_token:
        header_auth = websocket.headers.get("authorization", "")
        if header_auth.lower().startswith("bearer "):
            auth_token = header_auth.split(" ", 1)[1].strip()

    if not auth_token or not hmac.compare_digest(auth_token, settings.agent_token):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Invalid agent token")
        return

    await websocket.accept()
    session = await screen_hub.attach_agent_stream(serial, session_id, websocket)
    if session is None:
        await websocket.close(code=status.WS_1000_NORMAL_CLOSURE, reason="Session closed")
        return

    try:
        while True:
            msg = await websocket.receive()
            if msg.get("type") == "websocket.disconnect":
                break
            data_bytes = msg.get("bytes")
            if data_bytes is not None:
                await screen_hub.handle_agent_binary(
                    serial, session_id, data_bytes, ws_manager.send_to_agent
                )
            else:
                text = msg.get("text")
                if text is not None:
                    await screen_hub.handle_agent_text(
                        serial, session_id, text, ws_manager.send_to_agent
                    )
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.debug("Agent screen WS error (%s/%s): %s", serial, session_id, exc)
    finally:
        with anyio.CancelScope(shield=True):
            await screen_hub.detach_agent_stream(serial, session_id, websocket)
