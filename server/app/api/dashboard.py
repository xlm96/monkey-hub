from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.protocol.enums import AgentStatus, DeviceStatus, TaskStatus

from ..db.models import Agent, Device, IssueEvent, StressTask, TaskDeviceRun
from ..db.session import get_db
from ..services.auth import get_current_user_payload
from ..services.task_service import collect_task_failure_reasons, compute_task_duration_sec

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/summary")
async def dashboard_summary(
    db: AsyncSession = Depends(get_db),
    _: dict = Depends(get_current_user_payload),
):
    online_agents = (
        await db.scalar(
            select(func.count()).select_from(Agent).where(Agent.status == AgentStatus.ONLINE.value)
        )
    ) or 0
    total_agents = (await db.scalar(select(func.count()).select_from(Agent))) or 0

    idle_devices = (
        await db.scalar(
            select(func.count()).select_from(Device).where(Device.status == DeviceStatus.IDLE.value)
        )
    ) or 0
    busy_devices = (
        await db.scalar(
            select(func.count()).select_from(Device).where(Device.status == DeviceStatus.BUSY.value)
        )
    ) or 0
    total_devices = (await db.scalar(select(func.count()).select_from(Device))) or 0

    running_tasks = (
        await db.scalar(
            select(func.count())
            .select_from(StressTask)
            .where(StressTask.status == TaskStatus.RUNNING.value)
        )
    ) or 0
    total_tasks = (await db.scalar(select(func.count()).select_from(StressTask))) or 0
    total_issues = (await db.scalar(select(func.count()).select_from(IssueEvent))) or 0

    recent_res = await db.execute(
        select(StressTask).order_by(StressTask.created_at.desc()).limit(8)
    )
    recent_list = list(recent_res.scalars().all())
    recent_ids = [t.id for t in recent_list]
    runs_by_task: dict[str, list[TaskDeviceRun]] = {tid: [] for tid in recent_ids}
    if recent_ids:
        runs_res = await db.execute(
            select(TaskDeviceRun).where(TaskDeviceRun.task_id.in_(recent_ids))
        )
        for r in runs_res.scalars().all():
            runs_by_task[r.task_id].append(r)

    recent_tasks = []
    for t in recent_list:
        t_runs = runs_by_task.get(t.id, [])
        failure_reasons, error_summary = collect_task_failure_reasons(t_runs)
        recent_tasks.append(
            {
                "id": t.id,
                "name": t.name,
                "package_name": t.package_name,
                "engine_type": t.engine_type,
                "status": t.status,
                "created_by": t.created_by,
                "created_at": t.created_at,
                "finished_at": t.finished_at,
                "duration_sec": compute_task_duration_sec(t, t_runs),
                "error_summary": error_summary,
                "failure_reasons": failure_reasons,
            }
        )

    return {
        "agents": {"online": online_agents, "total": total_agents},
        "devices": {"idle": idle_devices, "busy": busy_devices, "total": total_devices},
        "tasks": {"running": running_tasks, "total": total_tasks},
        "issues": {"total": total_issues},
        "recent_tasks": recent_tasks,
    }
