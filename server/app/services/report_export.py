import base64
import html
import io
import json
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from shared.protocol.config_schema import MonkeyConfig, format_engine_command_preview
from shared.protocol.enums import EngineType


def _esc(val: Any) -> str:
    return html.escape("" if val is None else str(val), quote=True)


def _fmt_dt(val: Any) -> str:
    if val is None:
        return "-"
    if isinstance(val, datetime):
        return val.strftime("%Y-%m-%d %H:%M:%S UTC")
    return str(val)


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


def sanitize_filename_part(name: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\r\n]+', "_", name.strip())
    return cleaned[:80] or "report"


def _screenshot_data_uri(storage_dir: Path, sample_screenshot_url: Optional[str]) -> Optional[str]:
    if not sample_screenshot_url:
        return None
    # Expected format: /api/files/runs/{run_id}/screenshots/{filename}
    parts = sample_screenshot_url.strip("/").split("/")
    if len(parts) < 6:
        return None
    run_id = parts[3]
    filename = Path(parts[5]).name
    file_path = storage_dir / "runs" / run_id / filename
    if not file_path.is_file():
        return None
    b64 = base64.b64encode(file_path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def render_html_report(report: dict[str, Any], storage_dir: Path) -> str:
    task = report["task"]
    summary = report["summary"]
    device_runs = report["device_runs"]
    issues = report["aggregated_issues"]
    exported_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    issue_blocks: list[str] = []
    for idx, item in enumerate(issues, start=1):
        badge_cls = "badge-warn" if item["issue_type"] == "ANR" else "badge-danger"
        devices_html = " ".join(
            f'<span class="chip">{_esc(s)}</span>' for s in item.get("affected_devices", [])
        )
        data_uri = _screenshot_data_uri(storage_dir, item.get("sample_screenshot_url"))
        img_html = (
            f'<div class="sub-title">崩时现场截图</div>'
            f'<img class="screenshot" src="{data_uri}" alt="crash screenshot" />'
            if data_uri
            else ""
        )
        issue_blocks.append(
            f"""
            <div class="issue-card">
              <div class="issue-head">
                <div>
                  <span class="badge {badge_cls}">{_esc(item["issue_type"])}</span>
                  <strong>#{idx} {_esc(item["summary"])}</strong>
                </div>
                <div class="meta">出现 <strong>{item["count"]}</strong> 次 · 指纹 <code>{_esc(item["fingerprint"])}</code></div>
              </div>
              <div class="issue-meta">
                <span>影响设备：{devices_html or "-"}</span>
                <span>首次发生：{_esc(_fmt_dt(item.get("first_seen")))}</span>
                <span>最近发生：{_esc(_fmt_dt(item.get("last_seen")))}</span>
              </div>
              <div class="sub-title">异常堆栈</div>
              <pre class="code-box">{_esc(item.get("sample_stack_trace") or "-")}</pre>
              {img_html}
              <div class="sub-title">Logcat 上下文</div>
              <pre class="code-box">{_esc(item.get("sample_log_excerpt") or "-")}</pre>
            </div>
            """
        )

    issues_section = (
        "\n".join(issue_blocks)
        if issue_blocks
        else '<div class="empty-box">本次压测未捕获到 Crash 或 ANR，表现稳定。</div>'
    )

    run_rows: list[str] = []
    engine_enum = EngineType(task.get("engine_type") or EngineType.ADB_MONKEY.value)
    for r in device_runs:
        eff_cfg = MonkeyConfig.model_validate(r.get("effective_config") or {})
        cmd_preview = format_engine_command_preview(
            engine_enum, eff_cfg, serial=r["device_serial"], seed_override=r["seed_used"]
        )
        perf = r.get("perf_summary") or {}
        avg_cpu = f"{perf['avg_cpu_pct']}%" if perf.get("avg_cpu_pct") is not None else "-"
        max_pss = f"{perf['max_pss_mb']} MB" if perf.get("max_pss_mb") is not None else "-"
        max_temp = f"{perf['max_temp_c']} ℃" if perf.get("max_temp_c") is not None else "-"
        err_html = (
            f'<div style="color:#b91c1c;font-size:11.5px;margin-top:4px;white-space:pre-wrap;">{_esc(r["error_msg"])}</div>'
            if r.get("error_msg")
            else ""
        )
        run_rows.append(
            f"""
            <tr>
              <td class="mono">{_esc(r["device_serial"])}</td>
              <td>{_esc(r.get("device_model") or "-")}</td>
              <td>{_esc(r.get("android_version") or "-")}</td>
              <td><span class="chip">{_esc(r["status"])}</span>{err_html}</td>
              <td>{_esc(_fmt_duration(r.get("duration_sec")))}</td>
              <td class="mono">{_esc(r["seed_used"])}</td>
              <td>{r["crash_count"]} / {r["anr_count"]} / {r["native_crash_count"]}</td>
              <td class="mono">{_esc(avg_cpu)} / {_esc(max_pss)} / {_esc(max_temp)}</td>
              <td class="mono cmd-cell">{_esc(cmd_preview)}</td>
            </tr>
            """
        )

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <title>稳定性压测报告 · {_esc(task["name"])}</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; padding: 28px 32px; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "PingFang SC", "Microsoft YaHei", sans-serif; background: #f4f6f9; color: #1e293b; }}
    .container {{ max-width: 1200px; margin: 0 auto; }}
    .header {{ background: #ffffff; border: 1px solid #e2e8f0; border-radius: 12px; padding: 20px 24px; margin-bottom: 18px; }}
    .header h1 {{ margin: 0 0 8px; font-size: 22px; }}
    .meta-line {{ font-size: 13px; color: #64748b; display: flex; flex-wrap: wrap; gap: 16px; }}
    .kpi-grid {{ display: grid; grid-template-columns: repeat(6, 1fr); gap: 12px; margin-bottom: 18px; }}
    .kpi {{ background: #ffffff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 14px 16px; }}
    .kpi .label {{ font-size: 12px; color: #64748b; margin-bottom: 6px; }}
    .kpi .val {{ font-size: 24px; font-weight: 700; }}
    .section {{ background: #ffffff; border: 1px solid #e2e8f0; border-radius: 12px; padding: 18px 20px; margin-bottom: 18px; }}
    .section h2 {{ margin: 0 0 14px; font-size: 16px; }}
    .issue-card {{ border: 1px solid #e2e8f0; border-radius: 10px; padding: 14px 16px; margin-bottom: 12px; background: #fafbfc; }}
    .issue-head {{ display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 8px; }}
    .issue-meta {{ font-size: 12.5px; color: #475569; display: flex; flex-wrap: wrap; gap: 16px; margin-bottom: 10px; }}
    .sub-title {{ font-size: 12.5px; font-weight: 600; margin: 10px 0 6px; color: #334155; }}
    .code-box {{ background: #0f172a; color: #e2e8f0; padding: 10px 12px; border-radius: 6px; font-size: 12px; line-height: 1.5; overflow-x: auto; white-space: pre-wrap; word-break: break-all; margin: 0; }}
    .screenshot {{ max-height: 360px; border-radius: 8px; border: 1px solid #cbd5e1; }}
    .badge {{ display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 600; margin-right: 8px; }}
    .badge-danger {{ background: #fee2e2; color: #b91c1c; }}
    .badge-warn {{ background: #fef3c7; color: #b45309; }}
    .chip {{ display: inline-block; padding: 2px 8px; border-radius: 6px; background: #f1f5f9; border: 1px solid #e2e8f0; font-size: 12px; }}
    .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
    th, td {{ text-align: left; padding: 10px 8px; border-bottom: 1px solid #e2e8f0; vertical-align: top; }}
    th {{ color: #475569; font-weight: 600; background: #f8fafc; }}
    .cmd-cell {{ font-size: 11.5px; max-width: 320px; word-break: break-all; color: #334155; }}
    .empty-box {{ padding: 24px; text-align: center; color: #16a34a; background: #f0fdf4; border-radius: 8px; font-size: 14px; }}
    @media (max-width: 900px) {{ .kpi-grid {{ grid-template-columns: repeat(2, 1fr); }} }}
  </style>
</head>
<body>
  <div class="container">
    <div class="header">
      <h1>稳定性压测报告 · {_esc(task["name"])}</h1>
      <div class="meta-line">
        <span>任务 ID：<code class="mono">{_esc(task["id"])}</code></span>
        <span>状态：<strong>{_esc(task["status"])}</strong></span>
        <span>压测时长：<code class="mono">{_esc(_fmt_duration(task.get("duration_sec")))}</code></span>
        <span>目标包名：<code class="mono">{_esc(task.get("package_name") or "整机")}</code></span>
        <span>执行引擎：{_esc(task.get("engine_type"))}</span>
        <span>创建人：{_esc(task.get("created_by"))}</span>
        <span>创建时间：{_esc(_fmt_dt(task.get("created_at")))}</span>
        <span>结束时间：{_esc(_fmt_dt(task.get("finished_at")))}</span>
        <span>导出时间：{_esc(exported_at)}</span>
      </div>
    </div>

    <div class="kpi-grid">
      <div class="kpi"><div class="label">参测设备</div><div class="val">{summary["total_devices"]}</div></div>
      <div class="kpi"><div class="label">正常完成</div><div class="val" style="color:#16a34a">{summary["completed_devices"]}</div></div>
      <div class="kpi"><div class="label">Java Crash</div><div class="val" style="color:#dc2626">{summary["total_crash"]}</div></div>
      <div class="kpi"><div class="label">ANR</div><div class="val" style="color:#d97706">{summary["total_anr"]}</div></div>
      <div class="kpi"><div class="label">Native Crash</div><div class="val" style="color:#9333ea">{summary["total_native_crash"]}</div></div>
      <div class="kpi"><div class="label">指纹归并问题数</div><div class="val" style="color:#2563eb">{summary["unique_issue_count"]}</div></div>
    </div>

    <div class="section">
      <h2>聚合异常问题列表（按堆栈 MD5 指纹自动去重）</h2>
      {issues_section}
    </div>

    <div class="section">
      <h2>单设备执行明细</h2>
      <table>
        <thead>
          <tr>
            <th>设备 Serial</th>
            <th>机型</th>
            <th>系统</th>
            <th>状态</th>
            <th>耗时</th>
            <th>复现 Seed</th>
            <th>Crash / ANR / Native</th>
            <th>平均CPU / 峰值PSS / 最高温</th>
            <th>执行命令快照</th>
          </tr>
        </thead>
        <tbody>
          {"".join(run_rows)}
        </tbody>
      </table>
    </div>
  </div>
</body>
</html>
"""


def build_zip_report(
    report: dict[str, Any],
    storage_dir: Path,
    run_artifacts: list[tuple[str, str, Optional[str], Optional[str]]],
) -> bytes:
    """Create ZIP containing report.html, report.json, logs/, and screenshots/."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("report.html", render_html_report(report, storage_dir).encode("utf-8"))
        zf.writestr(
            "report.json",
            json.dumps(report, ensure_ascii=False, indent=2, default=str).encode("utf-8"),
        )

        for run_id, serial, monkey_rel, logcat_rel in run_artifacts:
            safe_serial = sanitize_filename_part(serial)
            if monkey_rel:
                p = storage_dir / monkey_rel
                if p.is_file():
                    zf.write(p, f"logs/{safe_serial}_{run_id}_monkey.log")
            if logcat_rel:
                p = storage_dir / logcat_rel
                if p.is_file():
                    zf.write(p, f"logs/{safe_serial}_{run_id}_logcat.log")

            run_dir = storage_dir / "runs" / run_id
            if run_dir.is_dir():
                for png in sorted(run_dir.glob("*.png")):
                    zf.write(png, f"screenshots/{safe_serial}_{png.name}")

    return buf.getvalue()
