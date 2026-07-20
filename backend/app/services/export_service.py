from __future__ import annotations

from typing import Any

from backend.app.core.database import connect, json_loads, row_to_dict
from backend.app.schemas.analysis_schema import DIMENSION_LABELS, IMPLEMENTATION_LABELS, STATUS_LABELS
from backend.app.services.analysis_service import latest_analysis_for_meeting, latest_baseline


def _line(text: str = "") -> str:
    return text.rstrip() + "\n"


def _evidence_lines(evidences: list[dict[str, Any]]) -> list[str]:
    rows = []
    for ev in evidences or []:
        speaker = ev.get("speaker") or "未知说话人"
        timestamp = ev.get("timestamp") or f"段落 {ev.get('paragraph_no', '-')}"
        quote = ev.get("quote", "")
        rows.append(f"  - {speaker} {timestamp}：{quote}")
    return rows


def export_meeting_markdown(meeting_id: int) -> tuple[str, str]:
    with connect() as conn:
        meeting_row = conn.execute("SELECT * FROM meetings WHERE id = ?", (meeting_id,)).fetchone()
        if not meeting_row:
            raise ValueError("会议不存在")
        meeting = row_to_dict(meeting_row) or {}
        project_row = conn.execute(
            "SELECT * FROM projects WHERE id = ?",
            (meeting["project_id"],),
        ).fetchone()
        project = row_to_dict(project_row) or {}

    run = latest_analysis_for_meeting(meeting_id)
    result = (run or {}).get("result") or {}
    baseline = latest_baseline(int(meeting["project_id"])) or {}
    date_token = (meeting.get("meeting_date") or meeting.get("created_at") or "")[:10].replace("-", "")
    filename = f"{project.get('name','项目')}_第{meeting.get('meeting_no')}轮需求分析_{date_token}.md"

    parts: list[str] = []
    parts.append(_line(f"# {project.get('name')} 第{meeting.get('meeting_no')}轮需求分析报告"))
    parts.append(_line())
    parts.append(_line("## 1. 项目概况"))
    parts.append(_line(f"- 项目简介：{project.get('description') or '未填写'}"))
    parts.append(_line(f"- 业务负责人：{project.get('business_owner') or '未填写'}"))
    parts.append(_line(f"- 科技负责人：{project.get('tech_owner') or '未填写'}"))
    parts.append(_line(f"- 当前基线版本：{baseline.get('version') or '尚未确认'}"))
    parts.append(_line())

    overview = result.get("meeting_overview", {})
    parts.append(_line("## 2. 本轮会议摘要"))
    parts.append(_line(f"- 会议标题：{meeting.get('title')}"))
    parts.append(_line(f"- 会议日期：{meeting.get('meeting_date') or '未填写'}"))
    parts.append(_line(f"- 本轮目的：{overview.get('purpose','')}"))
    parts.append(_line(f"- 摘要：{overview.get('summary','')}"))
    parts.append(_line())

    parts.append(_line("## 3. 本轮关键结论"))
    for item in result.get("requirements", []):
        status = STATUS_LABELS.get(item.get("status"), item.get("status"))
        inference = "AI 建议/推断" if item.get("is_ai_inference") else "会议事实"
        parts.append(_line(f"- [{status}] {item.get('title')}（{inference}）：{item.get('description')}"))
    parts.append(_line())

    parts.append(_line("## 4. 需求变更"))
    for change in result.get("changes", []):
        parts.append(_line(f"- {change.get('type')}：{change.get('current_content')}"))
        if change.get("previous_content"):
            parts.append(_line(f"  - 原基线：{change.get('previous_content')}"))
        if change.get("reason"):
            parts.append(_line(f"  - 原因：{change.get('reason')}"))
    parts.append(_line())

    parts.append(_line("## 5. 当前需求基线"))
    for item in baseline.get("requirements", []):
        category = DIMENSION_LABELS.get(item.get("category"), item.get("category"))
        status = STATUS_LABELS.get(item.get("status"), item.get("status"))
        parts.append(_line(f"- {category} / {status}：{item.get('title')} - {item.get('description')}"))
    parts.append(_line())

    parts.append(_line("## 6. AI 适用性建议"))
    for rec in result.get("implementation_recommendations", []):
        rec_type = IMPLEMENTATION_LABELS.get(rec.get("recommended_type"), rec.get("recommended_type"))
        parts.append(_line(f"- {rec.get('requirement_title') or rec.get('requirement_temp_id')}：{rec_type}"))
        parts.append(_line(f"  - 理由：{rec.get('reason','')}"))
        parts.append(_line(f"  - 不建议：{rec.get('not_recommended','')}"))
        parts.append(_line(f"  - 建议架构：{rec.get('architecture_suggestion','')}"))
    parts.append(_line())

    parts.append(_line("## 7. 风险与待确认事项"))
    for risk in result.get("risks", []):
        parts.append(_line(f"- 风险：{risk.get('title')}（{risk.get('severity')}）{risk.get('description')}"))
    for q in result.get("open_questions", []):
        parts.append(_line(f"- 待确认：{q.get('question')}，建议确认对象：{q.get('target_role') or '待补充'}"))
    parts.append(_line())

    parts.append(_line("## 8. 下一步待办"))
    for action in result.get("action_items", []):
        parts.append(
            _line(
                f"- {action.get('content')}；负责人：{action.get('owner','待补充')}；截止时间：{action.get('due_date','待补充')}；交付物：{action.get('deliverable','')}"
            )
        )
    parts.append(_line())

    parts.append(_line("## 9. 原文证据索引"))
    index = 1
    for section in ["requirements", "decisions", "changes", "open_questions", "risks", "action_items"]:
        for item in result.get(section, []):
            evidences = item.get("evidence", [])
            if not evidences:
                continue
            title = item.get("title") or item.get("question") or item.get("content") or item.get("current_content")
            parts.append(_line(f"{index}. {title}"))
            parts.extend(_line(row) for row in _evidence_lines(evidences))
            index += 1
    return filename, "".join(parts)
