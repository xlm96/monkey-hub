import asyncio
import html
import logging
import smtplib
import time
import uuid
from abc import ABC, abstractmethod
from email.header import Header
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from shared.protocol.enums import TaskStatus

from ..config import settings
from ..db.models import AlertConfig, AlertLog, StressTask
from .task_service import build_task_report

logger = logging.getLogger("monkeyhub.notifier")


def _esc(val: Any) -> str:
    return html.escape("" if val is None else str(val), quote=True)


def _fmt_duration(sec: Optional[int]) -> str:
    if sec is None:
        return "-"
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if h > 0:
        return f"{h}h {m}m {s}s"
    if m > 0:
        return f"{m}m {s}s"
    return f"{s}s"


def _send_smtp_sync(
    *,
    smtp_host: str,
    smtp_port: int,
    use_ssl: bool,
    use_starttls: bool,
    smtp_username: str,
    smtp_password: str,
    from_email: str,
    from_name: str,
    recipients: list[str],
    subject: str,
    html_body: str,
    text_body: str,
) -> None:
    msg = MIMEMultipart("alternative")
    sender_addr = from_email or smtp_username
    msg["From"] = formataddr((str(Header(from_name or "MonkeyHub", "utf-8")), sender_addr))
    msg["To"] = ", ".join(recipients)
    msg["Subject"] = str(Header(subject, "utf-8"))

    msg.attach(MIMEText(text_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    if use_ssl:
        with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=15) as server:
            if smtp_username:
                server.login(smtp_username, smtp_password)
            server.sendmail(sender_addr, recipients, msg.as_string())
    else:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
            server.ehlo()
            if use_starttls:
                server.starttls()
                server.ehlo()
            if smtp_username:
                server.login(smtp_username, smtp_password)
            server.sendmail(sender_addr, recipients, msg.as_string())


class BaseNotifier(ABC):
    @abstractmethod
    async def send(
        self,
        *,
        cfg: AlertConfig,
        recipients: list[str],
        subject: str,
        html_body: str,
        text_body: str,
    ) -> None:
        """Send an alert notification via this channel."""


class EmailNotifier(BaseNotifier):
    async def send(
        self,
        *,
        cfg: AlertConfig,
        recipients: list[str],
        subject: str,
        html_body: str,
        text_body: str,
    ) -> None:
        if not cfg.smtp_host.strip():
            raise ValueError("SMTP 服务器地址未配置")
        sender = (cfg.from_email or cfg.smtp_username).strip()
        if not sender:
            raise ValueError("发件人邮箱或 SMTP 用户名未配置")
        if not recipients:
            raise ValueError("未指定收件人邮箱")

        await asyncio.to_thread(
            _send_smtp_sync,
            smtp_host=cfg.smtp_host.strip(),
            smtp_port=cfg.smtp_port,
            use_ssl=cfg.use_ssl,
            use_starttls=cfg.use_starttls,
            smtp_username=cfg.smtp_username.strip(),
            smtp_password=cfg.smtp_password,
            from_email=sender,
            from_name=cfg.from_name or "MonkeyHub",
            recipients=recipients,
            subject=subject,
            html_body=html_body,
            text_body=text_body,
        )


def render_task_summary_email(
    report: dict[str, Any], public_base_url: str
) -> tuple[str, str, str]:
    task = report["task"]
    summary = report["summary"]
    runs = report["device_runs"]
    issues = report["aggregated_issues"]

    total_err = (
        summary["total_crash"] + summary["total_anr"] + summary["total_native_crash"]
    )
    status_badge = "异常" if total_err > 0 or task["status"] != TaskStatus.COMPLETED.value else "稳定通过"
    subject = f"[MonkeyHub][{status_badge}] 压测任务完成: {task['name']} (Crash:{summary['total_crash']} ANR:{summary['total_anr']})"

    base = public_base_url.rstrip("/")
    report_url = f"{base}/tasks/{task['id']}/report"

    run_rows = []
    for r in runs:
        perf = r.get("perf_summary") or {}
        max_pss = f"{perf['max_pss_mb']} MB" if perf.get("max_pss_mb") is not None else "-"
        max_temp = f"{perf['max_temp_c']} ℃" if perf.get("max_temp_c") is not None else "-"
        avg_cpu = f"{perf['avg_cpu_pct']}%" if perf.get("avg_cpu_pct") is not None else "-"
        run_rows.append(
            f"<tr>"
            f"<td><code>{_esc(r['device_serial'])}</code></td>"
            f"<td>{_esc(r.get('device_model') or '-')}</td>"
            f"<td>{_esc(r['status'])}</td>"
            f"<td>{_esc(_fmt_duration(r.get('duration_sec')))}</td>"
            f"<td>{r['crash_count']} / {r['anr_count']} / {r['native_crash_count']}</td>"
            f"<td>{avg_cpu} / {max_pss} / {max_temp}</td>"
            f"<td><code>{_esc(r['seed_used'])}</code></td>"
            f"</tr>"
        )

    issue_rows = []
    for idx, item in enumerate(issues[:8], start=1):
        issue_rows.append(
            f"<li style='margin-bottom:6px'>"
            f"<strong>[{_esc(item['issue_type'])}]</strong> #{idx} {_esc(item['summary'])} "
            f"(出现 <strong>{item['count']}</strong> 次 · 影响设备: {_esc(', '.join(item.get('affected_devices', [])))})"
            f"</li>"
        )

    issues_html = (
        f"<ul>{''.join(issue_rows)}</ul>"
        if issue_rows
        else "<p style='color:#16a34a'>本次压测未捕获到 Crash 或 ANR，运行表现稳定。</p>"
    )

    html_body = f"""<!doctype html>
<html>
<body style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'PingFang SC','Microsoft YaHei',sans-serif;background:#f8fafc;padding:20px;color:#1e293b;">
  <div style="max-width:780px;margin:0 auto;background:#ffffff;border:1px solid #e2e8f0;border-radius:10px;padding:22px;">
    <h2 style="margin:0 0 8px;">MonkeyHub 稳定性压测完成报告</h2>
    <p style="margin:0 0 16px;color:#475569;font-size:13.5px;">
      任务名称：<strong>{_esc(task['name'])}</strong> · 状态：<strong>{_esc(task['status'])}</strong> ·
      包名：<code>{_esc(task.get('package_name') or '整机')}</code> · 耗时：{_esc(_fmt_duration(task.get('duration_sec')))}
    </p>
    <table style="width:100%;border-collapse:collapse;margin-bottom:16px;font-size:13px;">
      <tr>
        <td style="padding:10px;background:#f1f5f9;border:1px solid #e2e8f0;">参测设备：<strong>{summary['total_devices']}</strong></td>
        <td style="padding:10px;background:#f0fdf4;border:1px solid #bbf7d0;">正常完成：<strong>{summary['completed_devices']}</strong></td>
        <td style="padding:10px;background:#fef2f2;border:1px solid #fecaca;">Java Crash：<strong>{summary['total_crash']}</strong></td>
        <td style="padding:10px;background:#fffbeb;border:1px solid #fde68a;">ANR：<strong>{summary['total_anr']}</strong></td>
        <td style="padding:10px;background:#faf5ff;border:1px solid #e9d5ff;">Native Crash：<strong>{summary['total_native_crash']}</strong></td>
        <td style="padding:10px;background:#eff6ff;border:1px solid #bfdbfe;">归并问题：<strong>{summary['unique_issue_count']}</strong></td>
      </tr>
    </table>
    <h3 style="font-size:15px;margin:14px 0 8px;">Top 异常聚合</h3>
    {issues_html}
    <h3 style="font-size:15px;margin:14px 0 8px;">设备执行与性能摘要</h3>
    <table style="width:100%;border-collapse:collapse;font-size:12.5px;border:1px solid #e2e8f0;">
      <thead>
        <tr style="background:#f8fafc;text-align:left;">
          <th style="padding:8px;border-bottom:1px solid #e2e8f0;">设备 SN</th>
          <th style="padding:8px;border-bottom:1px solid #e2e8f0;">机型</th>
          <th style="padding:8px;border-bottom:1px solid #e2e8f0;">状态</th>
          <th style="padding:8px;border-bottom:1px solid #e2e8f0;">耗时</th>
          <th style="padding:8px;border-bottom:1px solid #e2e8f0;">C/A/N</th>
          <th style="padding:8px;border-bottom:1px solid #e2e8f0;">CPU/峰值PSS/最高温</th>
          <th style="padding:8px;border-bottom:1px solid #e2e8f0;">Seed</th>
        </tr>
      </thead>
      <tbody>{''.join(run_rows)}</tbody>
    </table>
    <p style="margin-top:18px;">
      <a href="{_esc(report_url)}" style="display:inline-block;padding:10px 18px;background:#2563eb;color:#ffffff;text-decoration:none;border-radius:6px;font-size:13.5px;">查看完整图文与性能曲线报告</a>
    </p>
  </div>
</body>
</html>"""

    text_body = (
        f"MonkeyHub 压测完成: {task['name']}\n"
        f"状态: {task['status']}, 包名: {task.get('package_name') or '整机'}, "
        f"耗时: {_fmt_duration(task.get('duration_sec'))}\n"
        f"Crash: {summary['total_crash']}, ANR: {summary['total_anr']}, "
        f"Native: {summary['total_native_crash']}, 归并问题数: {summary['unique_issue_count']}\n"
        f"报告地址: {report_url}\n"
    )
    return subject, html_body, text_body


def render_realtime_alert_email(
    *,
    badge: str,
    title: str,
    fields: list[tuple[str, str]],
    code_block: str = "",
    task_id: Optional[str] = None,
    public_base_url: str = "",
) -> tuple[str, str, str]:
    subject = f"[MonkeyHub 告警][{badge}] {title}"
    rows_html = "".join(
        f"<tr><td style='padding:6px 10px;color:#475569;width:130px;border-bottom:1px solid #e2e8f0;'>{_esc(k)}</td>"
        f"<td style='padding:6px 10px;border-bottom:1px solid #e2e8f0;'><code>{_esc(v)}</code></td></tr>"
        for k, v in fields
    )
    code_html = (
        f"<pre style='background:#0f172a;color:#e2e8f0;padding:12px;border-radius:6px;font-size:12px;overflow:auto;white-space:pre-wrap;'>{_esc(code_block[:3000])}</pre>"
        if code_block
        else ""
    )
    link_html = ""
    if task_id and public_base_url:
        detail_url = f"{public_base_url.rstrip('/')}/tasks/{task_id}"
        link_html = f"<p style='margin-top:14px;'><a href='{_esc(detail_url)}' style='color:#2563eb;'>进入任务监控详情</a></p>"

    html_body = f"""<!doctype html>
<html>
<body style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'PingFang SC','Microsoft YaHei',sans-serif;background:#f8fafc;padding:20px;color:#1e293b;">
  <div style="max-width:700px;margin:0 auto;background:#ffffff;border:1px solid #fecaca;border-radius:10px;padding:20px;">
    <h2 style="margin:0 0 12px;color:#dc2626;">[{_esc(badge)}] {_esc(title)}</h2>
    <table style="width:100%;border-collapse:collapse;margin-bottom:12px;font-size:13px;">{rows_html}</table>
    {code_html}
    {link_html}
  </div>
</body>
</html>"""

    text_lines = [f"[{badge}] {title}"] + [f"{k}: {v}" for k, v in fields]
    if code_block:
        text_lines.append(code_block[:1500])
    return subject, html_body, "\n".join(text_lines)


class AlertService:
    def __init__(self, session_factory: Optional[async_sessionmaker[AsyncSession]] = None):
        self._session_factory = session_factory
        self.notifier: BaseNotifier = EmailNotifier()
        self._sent_issue_keys: set[tuple[str, str]] = set()
        self._last_temp_alert: dict[str, float] = {}
        self._pending_tasks: set[asyncio.Task] = set()

    def set_session_factory(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    def _get_session_factory(self) -> async_sessionmaker[AsyncSession]:
        if self._session_factory is not None:
            return self._session_factory
        from ..db.session import AsyncSessionLocal
        return AsyncSessionLocal

    def spawn_background(self, coro: Any) -> asyncio.Task:
        task = asyncio.create_task(coro)
        self._pending_tasks.add(task)
        task.add_done_callback(self._pending_tasks.discard)
        return task

    async def flush_pending(self) -> None:
        if self._pending_tasks:
            await asyncio.gather(*list(self._pending_tasks), return_exceptions=True)

    @staticmethod
    def resolve_recipients(
        cfg: AlertConfig, task_notify_cfg: Optional[dict[str, Any]] = None
    ) -> list[str]:
        if task_notify_cfg and task_notify_cfg.get("email_enabled") is False:
            return []
        raw: list[str] = []
        if task_notify_cfg and isinstance(task_notify_cfg.get("email_recipients"), list):
            extra = [str(x).strip() for x in task_notify_cfg["email_recipients"] if str(x).strip()]
            if extra:
                raw = extra
        if not raw:
            raw = [str(x).strip() for x in (cfg.default_recipients_json or []) if str(x).strip()]
        seen: set[str] = set()
        deduped: list[str] = []
        for email in raw:
            if email not in seen:
                seen.add(email)
                deduped.append(email)
        return deduped

    async def _send_and_log(
        self,
        db: AsyncSession,
        *,
        cfg: AlertConfig,
        event_type: str,
        recipients: list[str],
        subject: str,
        html_body: str,
        text_body: str,
        task_id: Optional[str] = None,
        device_serial: Optional[str] = None,
    ) -> AlertLog:
        status_str = "SENT"
        error_msg: Optional[str] = None
        try:
            await self.notifier.send(
                cfg=cfg,
                recipients=recipients,
                subject=subject,
                html_body=html_body,
                text_body=text_body,
            )
        except Exception as exc:
            status_str = "FAILED"
            error_msg = str(exc)
            logger.warning("Email alert failed (%s): %s", event_type, exc)

        log_row = AlertLog(
            id=f"alert-{uuid.uuid4().hex[:12]}",
            channel="email",
            event_type=event_type,
            task_id=task_id,
            device_serial=device_serial,
            recipients_json=recipients,
            subject=subject[:512],
            status=status_str,
            error_msg=error_msg,
        )
        db.add(log_row)
        await db.commit()
        return log_row

    async def send_test_email(
        self, db: AsyncSession, recipients_override: Optional[list[str]] = None
    ) -> AlertLog:
        cfg = await db.get(AlertConfig, "default")
        if not cfg:
            raise ValueError("告警配置尚未初始化")
        recipients = (
            [r.strip() for r in recipients_override if r.strip()]
            if recipients_override
            else self.resolve_recipients(cfg)
        )
        subject, html_body, text_body = render_realtime_alert_email(
            badge="测试邮件",
            title="MonkeyHub SMTP 邮件告警通路测试成功",
            fields=[
                ("SMTP 服务器", f"{cfg.smtp_host}:{cfg.smtp_port}"),
                ("发件人", cfg.from_email or cfg.smtp_username),
                ("收件人", ", ".join(recipients)),
            ],
            public_base_url=settings.public_base_url,
        )
        return await self._send_and_log(
            db,
            cfg=cfg,
            event_type="TEST_EMAIL",
            recipients=recipients,
            subject=subject,
            html_body=html_body,
            text_body=text_body,
        )

    async def notify_task_completed(self, task_id: str) -> None:
        factory = self._get_session_factory()
        async with factory() as db:
            cfg = await db.get(AlertConfig, "default")
            if not cfg or not cfg.enabled or not cfg.notify_on_task_complete:
                return
            task = await db.get(StressTask, task_id)
            if not task:
                return
            recipients = self.resolve_recipients(cfg, task.notify_config_json)
            if not recipients:
                return
            report = await build_task_report(db, task_id)
            summary = report["summary"]
            has_err = (
                summary["total_crash"] + summary["total_anr"] + summary["total_native_crash"]
            ) > 0 or task.status in (TaskStatus.FAILED.value, TaskStatus.PARTIAL_FAILED.value)
            if cfg.notify_only_on_issue and not has_err:
                return

            subject, html_body, text_body = render_task_summary_email(
                report, settings.public_base_url
            )
            await self._send_and_log(
                db,
                cfg=cfg,
                event_type="TASK_COMPLETE",
                recipients=recipients,
                subject=subject,
                html_body=html_body,
                text_body=text_body,
                task_id=task_id,
            )

    async def notify_first_issue(
        self,
        *,
        task_id: str,
        run_id: str,
        serial: str,
        issue_type: str,
        fingerprint: str,
        summary: str,
        stack_trace: str,
    ) -> None:
        dedup_key = (task_id, fingerprint)
        if dedup_key in self._sent_issue_keys:
            return
        factory = self._get_session_factory()
        async with factory() as db:
            cfg = await db.get(AlertConfig, "default")
            if not cfg or not cfg.enabled or not cfg.notify_on_first_crash:
                return
            task = await db.get(StressTask, task_id)
            if not task:
                return
            recipients = self.resolve_recipients(cfg, task.notify_config_json)
            if not recipients:
                return

            self._sent_issue_keys.add(dedup_key)
            subject, html_body, text_body = render_realtime_alert_email(
                badge=f"首次 {issue_type}",
                title=f"{task.name} · {summary}",
                fields=[
                    ("任务名称", task.name),
                    ("设备序列号", serial),
                    ("异常类型", issue_type),
                    ("异常指纹", fingerprint),
                    ("Run ID", run_id),
                ],
                code_block=stack_trace,
                task_id=task_id,
                public_base_url=settings.public_base_url,
            )
            await self._send_and_log(
                db,
                cfg=cfg,
                event_type=f"FIRST_{issue_type}",
                recipients=recipients,
                subject=subject,
                html_body=html_body,
                text_body=text_body,
                task_id=task_id,
                device_serial=serial,
            )

    async def notify_high_temp(
        self,
        *,
        task_id: str,
        run_id: str,
        serial: str,
        temp_c: float,
        battery_pct: Optional[int],
    ) -> None:
        now = time.monotonic()
        last = self._last_temp_alert.get(run_id, 0.0)
        if now - last < 600.0:
            return

        factory = self._get_session_factory()
        async with factory() as db:
            cfg = await db.get(AlertConfig, "default")
            if not cfg or not cfg.enabled or not cfg.notify_on_high_temp:
                return
            if temp_c < cfg.temp_threshold_c:
                return
            task = await db.get(StressTask, task_id)
            if not task:
                return
            recipients = self.resolve_recipients(cfg, task.notify_config_json)
            if not recipients:
                return

            self._last_temp_alert[run_id] = now
            subject, html_body, text_body = render_realtime_alert_email(
                badge="设备过温",
                title=f"设备 {serial} 电池温度 {temp_c}℃ (阈值 {cfg.temp_threshold_c}℃)",
                fields=[
                    ("任务名称", task.name),
                    ("设备序列号", serial),
                    ("当前温度", f"{temp_c} ℃"),
                    ("当前电量", f"{battery_pct}%" if battery_pct is not None else "-"),
                    ("告警阈值", f"{cfg.temp_threshold_c} ℃"),
                ],
                task_id=task_id,
                public_base_url=settings.public_base_url,
            )
            await self._send_and_log(
                db,
                cfg=cfg,
                event_type="HIGH_TEMP",
                recipients=recipients,
                subject=subject,
                html_body=html_body,
                text_body=text_body,
                task_id=task_id,
                device_serial=serial,
            )

    async def notify_device_offline(
        self,
        *,
        task_id: str,
        run_id: str,
        serial: str,
        reason: str,
    ) -> None:
        factory = self._get_session_factory()
        async with factory() as db:
            cfg = await db.get(AlertConfig, "default")
            if not cfg or not cfg.enabled or not cfg.notify_on_device_offline:
                return
            task = await db.get(StressTask, task_id)
            if not task:
                return
            recipients = self.resolve_recipients(cfg, task.notify_config_json)
            if not recipients:
                return

            subject, html_body, text_body = render_realtime_alert_email(
                badge="设备掉线",
                title=f"压测中设备 {serial} 离线/失联",
                fields=[
                    ("任务名称", task.name),
                    ("设备序列号", serial),
                    ("Run ID", run_id),
                    ("原因", reason),
                ],
                task_id=task_id,
                public_base_url=settings.public_base_url,
            )
            await self._send_and_log(
                db,
                cfg=cfg,
                event_type="DEVICE_OFFLINE",
                recipients=recipients,
                subject=subject,
                html_body=html_body,
                text_body=text_body,
                task_id=task_id,
                device_serial=serial,
            )


alert_service = AlertService()
