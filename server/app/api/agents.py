from urllib.parse import urlencode, urlparse

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..db.models import Agent
from ..db.session import get_db
from ..services.auth import get_current_user_payload

router = APIRouter(prefix="/api/agents", tags=["agents"])


@router.get("")
async def list_agents(
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user_payload),
):
    res = await db.execute(select(Agent).order_by(Agent.status.desc(), Agent.name))
    agents = res.scalars().all()
    return [
        {
            "id": a.id,
            "name": a.name,
            "host_ip": a.host_ip,
            "os_info": a.os_info,
            "version": a.version,
            "supported_engines": a.supported_engines_json or [],
            "status": a.status,
            "last_heartbeat_at": a.last_heartbeat_at,
            "created_at": a.created_at,
        }
        for a in agents
    ]


@router.get("/connect-info")
async def agent_connect_info(
    request: Request,
    _: dict = Depends(get_current_user_payload),
):
    forwarded_proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    is_https = forwarded_proto == "https" or request.url.scheme == "https"
    scheme = "wss" if is_https else "ws"

    host = (
        request.headers.get("x-forwarded-host", "").split(",")[0].strip()
        or request.headers.get("host", "").strip()
        or f"127.0.0.1:{settings.port}"
    )
    if ":" not in host:
        pub = urlparse(settings.public_base_url)
        if pub.port and (not pub.hostname or pub.hostname == host):
            host = f"{host}:{pub.port}"

    ws_url = f"{scheme}://{host}/ws/agent"
    protocol_uri = f"monkeyhub://connect?{urlencode({'server': ws_url, 'token': settings.agent_token})}"
    return {
        "ws_url": ws_url,
        "agent_token": settings.agent_token,
        "command_example": f'python agent/run.py --server "{ws_url}" --token "{settings.agent_token}" --name "office-pc-01"',
        "protocol_uri": protocol_uri,
        "protocol_install_command": "python agent/run.py --install-protocol",
    }
