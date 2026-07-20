from __future__ import annotations

import json
import re
import threading
import time
import traceback
from typing import Any

from backend.app.core.config import settings
from backend.app.core.database import connect, json_dumps, json_loads, now_iso, row_to_dict, rows_to_dicts
from backend.app.schemas.analysis_schema import validate_analysis_result
from backend.app.services.llm_client import (
    CORE_FIELDS,
    GOVERNANCE_FIELDS,
    analyze_core_with_llm,
    analyze_governance_with_llm,
    analyze_with_llm,
    repair_analysis_result,
    structured_mode,
)
from backend.app.services.mock_llm import analyze_mock
from backend.app.services.intelligence_service import (
    sync_project_intelligence_with_connection,
)

PHASE_CORE = "core"
PHASE_GOVERNANCE = "governance"


def _meeting(meeting_id: int) -> dict[str, Any]:
    with connect() as conn:
        row = conn.execute("SELECT * FROM meetings WHERE id = ?", (meeting_id,)).fetchone()
    if not row:
        raise ValueError("会议不存在")
    data = row_to_dict(row) or {}
    data["speaker_mapping_json"] = json_loads(data.get("speaker_mapping_json"), {})
    return data


def latest_baseline(project_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM project_baselines WHERE project_id = ? ORDER BY id DESC LIMIT 1",
            (project_id,),
        ).fetchone()
    if not row:
        return None
    baseline = row_to_dict(row) or {}
    snapshot = json_loads(baseline.get("snapshot_json"), {})
    snapshot["version"] = baseline.get("version")
    snapshot["created_at"] = baseline.get("created_at")
    return snapshot


def _phase_rows(analysis_id: int) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT phase, status, result_json, error_message, created_at, updated_at
            FROM analysis_phases
            WHERE analysis_run_id = ?
            ORDER BY CASE phase WHEN 'core' THEN 1 WHEN 'governance' THEN 2 ELSE 3 END
            """,
            (analysis_id,),
        ).fetchall()
    return rows_to_dicts(rows)


def _phase_summaries(analysis_id: int) -> list[dict[str, Any]]:
    summaries = []
    for row in _phase_rows(analysis_id):
        summaries.append(
            {
                "phase": row["phase"],
                "status": row["status"],
                "has_result": bool(row.get("result_json")),
                "error_message": row.get("error_message"),
                "updated_at": row.get("updated_at"),
            }
        )
    return summaries


def _phase_result(analysis_id: int, phase: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            """
            SELECT result_json
            FROM analysis_phases
            WHERE analysis_run_id = ? AND phase = ? AND status = 'succeeded'
            """,
            (analysis_id, phase),
        ).fetchone()
    return json_loads(row["result_json"], None) if row else None


def _set_phase(
    analysis_id: int,
    phase: str,
    status: str,
    *,
    result: dict[str, Any] | None = None,
    raw: str | None = None,
    error: str | None = None,
) -> None:
    now = now_iso()
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO analysis_phases
            (analysis_run_id, phase, status, result_json, raw_model_output,
             error_message, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(analysis_run_id, phase) DO UPDATE SET
              status = excluded.status,
              result_json = COALESCE(excluded.result_json, analysis_phases.result_json),
              raw_model_output = COALESCE(excluded.raw_model_output, analysis_phases.raw_model_output),
              error_message = excluded.error_message,
              updated_at = excluded.updated_at
            """,
            (
                analysis_id,
                phase,
                status,
                json_dumps(result) if result is not None else None,
                raw,
                error,
                now,
                now,
            ),
        )


def _combined_phase_raw(analysis_id: int) -> str:
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT phase, raw_model_output
            FROM analysis_phases
            WHERE analysis_run_id = ? AND raw_model_output IS NOT NULL
            ORDER BY CASE phase WHEN 'core' THEN 1 WHEN 'governance' THEN 2 ELSE 3 END
            """,
            (analysis_id,),
        ).fetchall()
    return "\n\n".join(
        f"--- phase: {row['phase']} ---\n{row['raw_model_output']}"
        for row in rows
    )


def _split_result(result: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    return (
        {key: result[key] for key in CORE_FIELDS},
        {key: result[key] for key in GOVERNANCE_FIELDS},
    )


def _validate_core(core: dict[str, Any]) -> dict[str, Any]:
    candidate = {
        **core,
        "open_questions": [],
        "risks": [],
        "action_items": [],
        "implementation_recommendations": [],
    }
    validated = validate_analysis_result(candidate)
    return {key: validated[key] for key in CORE_FIELDS}


def _validate_full(
    core: dict[str, Any],
    governance: dict[str, Any],
) -> dict[str, Any]:
    return validate_analysis_result({**core, **governance})


def start_analysis(meeting_id: int) -> dict[str, Any]:
    meeting = _meeting(meeting_id)
    now = now_iso()
    model_name = "mock" if settings.mock_llm else settings.llm_model
    active_analysis_id: int | None = None
    analysis_id: int | None = None
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        active = conn.execute(
            """
            SELECT id
            FROM analysis_runs
            WHERE meeting_id = ? AND status IN ('queued', 'running')
            ORDER BY id DESC
            LIMIT 1
            """,
            (meeting_id,),
        ).fetchone()
        if active:
            active_analysis_id = int(active["id"])
        else:
            resumable = conn.execute(
                """
                SELECT ar.id
                FROM analysis_runs ar
                JOIN analysis_phases phase
                  ON phase.analysis_run_id = ar.id
                 AND phase.phase = 'core'
                 AND phase.status = 'succeeded'
                WHERE ar.meeting_id = ? AND ar.status = 'failed'
                ORDER BY ar.id DESC
                LIMIT 1
                """,
                (meeting_id,),
            ).fetchone()
            if resumable:
                analysis_id = int(resumable["id"])
                conn.execute(
                    """
                    UPDATE analysis_runs
                    SET status = 'queued', error_message = NULL, updated_at = ?
                    WHERE id = ?
                    """,
                    (now, analysis_id),
                )
            else:
                cur = conn.execute(
                    """
                    INSERT INTO analysis_runs
                    (meeting_id, prompt_version, model_name, status, created_at, updated_at)
                    VALUES (?, 'mvp-v2-phased', ?, 'queued', ?, ?)
                    """,
                    (meeting_id, model_name, now, now),
                )
                analysis_id = int(cur.lastrowid)
            conn.execute(
                "UPDATE meetings SET analysis_status = 'queued' WHERE id = ?",
                (meeting_id,),
            )
    if active_analysis_id is not None:
        return get_analysis_run(active_analysis_id)
    if analysis_id is None:
        raise RuntimeError("无法创建分析任务")
    thread = threading.Thread(target=_run_analysis, args=(analysis_id, meeting), daemon=True)
    thread.start()
    return get_analysis_run(analysis_id)


def _run_analysis(analysis_id: int, meeting: dict[str, Any]) -> None:
    time.sleep(0.5)
    with connect() as conn:
        conn.execute(
            "UPDATE analysis_runs SET status = 'running', updated_at = ? WHERE id = ?",
            (now_iso(), analysis_id),
        )
        conn.execute(
            "UPDATE meetings SET analysis_status = 'running' WHERE id = ?",
            (meeting["id"],),
        )

    current_phase: str | None = None
    try:
        baseline = latest_baseline(int(meeting["project_id"]))
        mode = "mock" if settings.mock_llm else structured_mode()

        if mode == "json_object":
            current_phase = PHASE_CORE
            _set_phase(analysis_id, PHASE_CORE, "running")
            result, raw = analyze_with_llm(meeting, baseline)
            try:
                result = validate_analysis_result(result)
            except Exception as validation_exc:
                result, repaired_raw = repair_analysis_result(
                    result,
                    str(validation_exc),
                )
                raw += "\n\n--- schema repaired ---\n" + repaired_raw
                result = validate_analysis_result(result)
            core, governance = _split_result(result)
            _set_phase(
                analysis_id,
                PHASE_CORE,
                "succeeded",
                result=core,
                raw=raw,
            )
            _set_phase(
                analysis_id,
                PHASE_GOVERNANCE,
                "succeeded",
                result=governance,
                raw="由 json_object 单次兼容调用生成。",
            )
        else:
            core = _phase_result(analysis_id, PHASE_CORE)
            mock_result: dict[str, Any] | None = None
            if core is None:
                current_phase = PHASE_CORE
                _set_phase(analysis_id, PHASE_CORE, "running")
                if mode == "mock":
                    mock_result = validate_analysis_result(
                        analyze_mock(meeting, baseline)
                    )
                    core, _ = _split_result(mock_result)
                    core_raw = json.dumps(core, ensure_ascii=False, indent=2)
                else:
                    core, core_raw = analyze_core_with_llm(meeting, baseline)
                    core = _validate_core(core)
                _set_phase(
                    analysis_id,
                    PHASE_CORE,
                    "succeeded",
                    result=core,
                    raw=core_raw,
                )
                partial_result = _validate_full(
                    core,
                    {
                        "open_questions": [],
                        "risks": [],
                        "action_items": [],
                        "implementation_recommendations": [],
                    },
                )
                with connect() as conn:
                    conn.execute(
                        """
                        UPDATE analysis_runs
                        SET result_json = ?, raw_model_output = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (
                            json_dumps(partial_result),
                            _combined_phase_raw(analysis_id),
                            now_iso(),
                            analysis_id,
                        ),
                    )

            governance = _phase_result(analysis_id, PHASE_GOVERNANCE)
            if governance is None:
                current_phase = PHASE_GOVERNANCE
                _set_phase(analysis_id, PHASE_GOVERNANCE, "running")
                if mode == "mock":
                    if mock_result is None:
                        mock_result = validate_analysis_result(
                            analyze_mock(meeting, baseline)
                        )
                    _, governance = _split_result(mock_result)
                    governance_raw = json.dumps(
                        governance,
                        ensure_ascii=False,
                        indent=2,
                    )
                else:
                    governance, governance_raw = analyze_governance_with_llm(
                        meeting,
                        baseline,
                        core,
                    )
                result = _validate_full(core, governance)
                governance = {
                    key: result[key]
                    for key in GOVERNANCE_FIELDS
                }
                _set_phase(
                    analysis_id,
                    PHASE_GOVERNANCE,
                    "succeeded",
                    result=governance,
                    raw=governance_raw,
                )
            result = _validate_full(core, governance)
        raw = _combined_phase_raw(analysis_id)
        with connect() as conn:
            conn.execute(
                """
                UPDATE analysis_runs
                SET status = 'succeeded', result_json = ?, raw_model_output = ?, error_message = NULL, updated_at = ?
                WHERE id = ?
                """,
                (json_dumps(result), raw, now_iso(), analysis_id),
            )
            conn.execute(
                "UPDATE meetings SET analysis_status = 'succeeded' WHERE id = ?",
                (meeting["id"],),
            )
    except Exception as exc:  # pragma: no cover - surfaced through API.
        error = f"{exc}\n{traceback.format_exc()}"
        failure_raw = getattr(exc, "raw_output", None)
        if current_phase:
            _set_phase(
                analysis_id,
                current_phase,
                "failed",
                raw=failure_raw,
                error=error,
            )
        combined_raw = _combined_phase_raw(analysis_id)
        with connect() as conn:
            conn.execute(
                """
                UPDATE analysis_runs
                SET status = 'failed', error_message = ?,
                    raw_model_output = COALESCE(?, raw_model_output), updated_at = ?
                WHERE id = ?
                """,
                (error, combined_raw or failure_raw, now_iso(), analysis_id),
            )
            conn.execute(
                "UPDATE meetings SET analysis_status = 'failed' WHERE id = ?",
                (meeting["id"],),
            )


def fail_interrupted_analyses() -> int:
    """Mark jobs from a previous server process as failed on startup."""
    now = now_iso()
    message = "服务在分析完成前已停止，任务无法自动恢复；请重新发起分析。"
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, meeting_id FROM analysis_runs WHERE status IN ('queued', 'running')"
        ).fetchall()
        if not rows:
            return 0
        analysis_ids = [int(row["id"]) for row in rows]
        meeting_ids = sorted({int(row["meeting_id"]) for row in rows})
        conn.executemany(
            """
            UPDATE analysis_runs
            SET status = 'failed', error_message = ?, updated_at = ?
            WHERE id = ?
            """,
            [(message, now, analysis_id) for analysis_id in analysis_ids],
        )
        conn.executemany(
            """
            UPDATE analysis_phases
            SET status = 'failed', error_message = ?, updated_at = ?
            WHERE analysis_run_id = ? AND status IN ('queued', 'running')
            """,
            [(message, now, analysis_id) for analysis_id in analysis_ids],
        )
        conn.executemany(
            "UPDATE meetings SET analysis_status = 'failed' WHERE id = ?",
            [(meeting_id,) for meeting_id in meeting_ids],
        )
    return len(analysis_ids)


def get_analysis_run(analysis_id: int) -> dict[str, Any]:
    with connect() as conn:
        row = conn.execute("SELECT * FROM analysis_runs WHERE id = ?", (analysis_id,)).fetchone()
    if not row:
        raise ValueError("分析任务不存在")
    data = row_to_dict(row) or {}
    data["result"] = json_loads(data.get("result_json"), None)
    data["phases"] = _phase_summaries(analysis_id)
    return data


def latest_analysis_for_meeting(meeting_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM analysis_runs WHERE meeting_id = ? ORDER BY id DESC LIMIT 1",
            (meeting_id,),
        ).fetchone()
    if not row:
        return None
    data = row_to_dict(row) or {}
    data["result"] = json_loads(data.get("result_json"), None)
    data["phases"] = _phase_summaries(int(data["id"]))
    return data


def update_analysis_run(analysis_id: int, result: dict[str, Any]) -> dict[str, Any]:
    result = validate_analysis_result(result)
    with connect() as conn:
        conn.execute(
            """
            UPDATE analysis_runs
            SET result_json = ?, status = 'succeeded', updated_at = ?
            WHERE id = ?
            """,
            (json_dumps(result), now_iso(), analysis_id),
        )
    return get_analysis_run(analysis_id)


def _next_baseline_version(conn, project_id: int) -> str:
    rows = conn.execute(
        "SELECT version FROM project_baselines WHERE project_id = ?",
        (project_id,),
    ).fetchall()
    max_version = 0
    for row in rows:
        match = re.match(r"V(\d+)", row["version"] or "")
        if match:
            max_version = max(max_version, int(match.group(1)))
    return f"V{max_version + 1}"


def _norm(text: str) -> str:
    return re.sub(r"\s+", "", text or "").lower()


def _keywords(text: str) -> set[str]:
    known = [
        "基金推荐助手",
        "推荐能力",
        "使用对象",
        "客户经理",
        "产品数据",
        "统一产品库",
        "数据来源",
        "更新频率",
        "风险等级",
        "人工确认",
        "对客",
        "客户查看",
        "结构化查询",
        "大模型",
        "推荐结果",
    ]
    return {keyword for keyword in known if keyword in (text or "")}


def _find_requirement_match(
    req: dict[str, Any],
    existing: list[dict[str, Any]],
    changes: list[dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    title = _norm(req.get("title", ""))
    req_text = " ".join([req.get("title", ""), req.get("description", "")])

    if "更新频率" in req_text and "责任人" in req_text:
        return None

    for change in changes or []:
        if change.get("type") == "new" or not str(change.get("baseline_requirement_id", "")).isdigit():
            continue
        target_id = int(change["baseline_requirement_id"])
        match = next((item for item in existing if int(item.get("id")) == target_id), None)
        if not match:
            continue
        if match.get("category") != req.get("category"):
            continue
        change_text = " ".join(
            [
                change.get("previous_content", ""),
                change.get("current_content", ""),
                change.get("reason", ""),
            ]
        )
        if _keywords(req_text) & _keywords(change_text):
            return match

    for item in existing:
        if _norm(item.get("title", "")) == title:
            return item

    for item in existing:
        if item.get("category") == req.get("category"):
            old_title = _norm(item.get("title", ""))
            old_desc = _norm(item.get("description", ""))
            if title and (title in old_desc or old_title in title or title in old_title):
                return item
            old_text = " ".join([item.get("title", ""), item.get("description", "")])
            if _keywords(req_text) & _keywords(old_text):
                return item
    return None


def _question_matches_change(question: str, change: dict[str, Any]) -> bool:
    evidence_text = " ".join(ev.get("quote", "") for ev in change.get("evidence", []) or [])
    haystack = _norm(
        " ".join(
            [
                change.get("previous_content", ""),
                change.get("current_content", ""),
                change.get("reason", ""),
                evidence_text,
            ]
        )
    )
    for keyword in ["使用对象", "客户经理", "对客", "数据来源", "产品数据", "风险等级", "直接给客户"]:
        if keyword in question and _norm(keyword) in haystack:
            return True
    return False


def _insert_evidence_refs(
    conn,
    project_id: int,
    meeting_id: int,
    target_type: str,
    target_id: str,
    evidences: list[dict[str, Any]],
) -> None:
    for ev in evidences or []:
        conn.execute(
            """
            INSERT INTO evidence_refs
            (project_id, meeting_id, target_type, target_id, speaker, timestamp, quote,
             paragraph_no, context_before, context_after, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                project_id,
                meeting_id,
                target_type,
                target_id,
                ev.get("speaker", ""),
                ev.get("timestamp", ""),
                ev.get("quote", ""),
                ev.get("paragraph_no"),
                ev.get("context_before", ""),
                ev.get("context_after", ""),
                now_iso(),
            ),
        )


def current_requirements(project_id: int) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM requirement_items WHERE project_id = ? ORDER BY category, id",
            (project_id,),
        ).fetchall()
    items = rows_to_dicts(rows)
    for item in items:
        item["evidence"] = json_loads(item.get("evidence_json"), [])
        item["is_ai_inference"] = bool(item.get("is_ai_inference"))
    return items


def baseline_versions(project_id: int) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, project_id, version, meeting_id, created_at FROM project_baselines WHERE project_id = ? ORDER BY id",
            (project_id,),
        ).fetchall()
    return rows_to_dicts(rows)


def get_baseline_version(project_id: int, version: str) -> dict[str, Any]:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM project_baselines WHERE project_id = ? AND version = ?",
            (project_id, version),
        ).fetchone()
    if not row:
        raise ValueError("基线版本不存在")
    data = row_to_dict(row) or {}
    data["snapshot"] = json_loads(data.get("snapshot_json"), {})
    return data


def confirm_analysis(analysis_id: int) -> dict[str, Any]:
    run = get_analysis_run(analysis_id)
    if run.get("status") != "succeeded" or not run.get("result"):
        raise ValueError("只有分析成功后才能确认更新基线")

    result = run["result"]
    with connect() as conn:
        meeting = conn.execute(
            "SELECT * FROM meetings WHERE id = ?",
            (run["meeting_id"],),
        ).fetchone()
        if not meeting:
            raise ValueError("会议不存在")
        meeting_data = row_to_dict(meeting) or {}
        if meeting_data.get("baseline_updated"):
            raise ValueError("该会议已经更新过需求基线")

        project_id = int(meeting_data["project_id"])
        version = _next_baseline_version(conn, project_id)
        now = now_iso()

        existing_rows = conn.execute(
            "SELECT * FROM requirement_items WHERE project_id = ? ORDER BY id",
            (project_id,),
        ).fetchall()
        existing = rows_to_dicts(existing_rows)

        for question_row in conn.execute(
            "SELECT * FROM open_questions WHERE project_id = ? AND status = 'open'",
            (project_id,),
        ).fetchall():
            question = question_row["question"] or ""
            if any(
                change.get("type") in {"resolved", "confirmed", "modified"}
                and _question_matches_change(question, change)
                for change in result.get("changes", [])
            ):
                conn.execute(
                    "UPDATE open_questions SET status = 'resolved', resolved_at = ? WHERE id = ?",
                    (now, question_row["id"]),
                )

        for req in result.get("requirements", []):
            match = _find_requirement_match(req, existing, result.get("changes", []))
            evidence_json = json_dumps(req.get("evidence", []))
            if match:
                requirement_id = int(match["id"])
                conn.execute(
                    """
                    UPDATE requirement_items
                    SET category = ?, title = ?, description = ?, status = ?, confidence = ?,
                        is_ai_inference = ?, current_version = ?, source_meeting_id = ?,
                        evidence_json = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        req.get("category"),
                        req.get("title"),
                        req.get("description", ""),
                        req.get("status", "proposed"),
                        req.get("confidence", "medium"),
                        1 if req.get("is_ai_inference") else 0,
                        version,
                        meeting_data["id"],
                        evidence_json,
                        now,
                        requirement_id,
                    ),
                )
            else:
                cur = conn.execute(
                    """
                    INSERT INTO requirement_items
                    (project_id, category, title, description, status, confidence,
                     is_ai_inference, current_version, source_meeting_id, evidence_json,
                     created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        project_id,
                        req.get("category"),
                        req.get("title"),
                        req.get("description", ""),
                        req.get("status", "proposed"),
                        req.get("confidence", "medium"),
                        1 if req.get("is_ai_inference") else 0,
                        version,
                        meeting_data["id"],
                        evidence_json,
                        now,
                        now,
                    ),
                )
                requirement_id = int(cur.lastrowid)
                existing.append(
                    {
                        "id": requirement_id,
                        "category": req.get("category"),
                        "title": req.get("title"),
                        "description": req.get("description", ""),
                    }
                )

            conn.execute(
                """
                INSERT INTO requirement_versions
                (requirement_id, project_id, baseline_version, category, title, description,
                 status, confidence, is_ai_inference, evidence_json, source_meeting_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    requirement_id,
                    project_id,
                    version,
                    req.get("category"),
                    req.get("title"),
                    req.get("description", ""),
                    req.get("status", "proposed"),
                    req.get("confidence", "medium"),
                    1 if req.get("is_ai_inference") else 0,
                    evidence_json,
                    meeting_data["id"],
                    now,
                ),
            )
            _insert_evidence_refs(
                conn,
                project_id,
                int(meeting_data["id"]),
                "requirement",
                str(requirement_id),
                req.get("evidence", []),
            )

        for question in result.get("open_questions", []):
            cur = conn.execute(
                """
                INSERT INTO open_questions
                (project_id, source_meeting_id, question, reason, target_role, priority,
                 status, evidence_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 'open', ?, ?)
                """,
                (
                    project_id,
                    meeting_data["id"],
                    question.get("question"),
                    question.get("reason", ""),
                    question.get("target_role", ""),
                    question.get("priority", "medium"),
                    json_dumps(question.get("evidence", [])),
                    now,
                ),
            )
            _insert_evidence_refs(
                conn,
                project_id,
                int(meeting_data["id"]),
                "question",
                str(cur.lastrowid),
                question.get("evidence", []),
            )

        for action in result.get("action_items", []):
            cur = conn.execute(
                """
                INSERT INTO action_items
                (project_id, source_meeting_id, content, owner, due_date, deliverable,
                 dependencies_json, status, evidence_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'open', ?, ?, ?)
                """,
                (
                    project_id,
                    meeting_data["id"],
                    action.get("content"),
                    action.get("owner", "待补充"),
                    action.get("due_date", "待补充"),
                    action.get("deliverable", ""),
                    json_dumps(action.get("dependencies", [])),
                    json_dumps(action.get("evidence", [])),
                    now,
                    now,
                ),
            )
            _insert_evidence_refs(
                conn,
                project_id,
                int(meeting_data["id"]),
                "action_item",
                str(cur.lastrowid),
                action.get("evidence", []),
            )

        current_rows = conn.execute(
            "SELECT * FROM requirement_items WHERE project_id = ? ORDER BY category, id",
            (project_id,),
        ).fetchall()
        requirements = rows_to_dicts(current_rows)
        for item in requirements:
            item["evidence"] = json_loads(item.get("evidence_json"), [])
            item["is_ai_inference"] = bool(item.get("is_ai_inference"))

        snapshot = {
            "version": version,
            "meeting_id": meeting_data["id"],
            "analysis_run_id": analysis_id,
            "overview": result.get("meeting_overview", {}),
            "requirements": requirements,
            "changes": result.get("changes", []),
            "decisions": result.get("decisions", []),
            "open_questions": result.get("open_questions", []),
            "risks": result.get("risks", []),
            "action_items": result.get("action_items", []),
            "implementation_recommendations": result.get("implementation_recommendations", []),
            "dimension_coverage": result.get("dimension_coverage", []),
        }
        conn.execute(
            """
            INSERT INTO project_baselines
            (project_id, version, meeting_id, snapshot_json, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (project_id, version, meeting_data["id"], json_dumps(snapshot), now),
        )
        conn.execute(
            "UPDATE meetings SET baseline_updated = 1 WHERE id = ?",
            (meeting_data["id"],),
        )
        conn.execute(
            "UPDATE projects SET updated_at = ? WHERE id = ?",
            (now, project_id),
        )
        sync_project_intelligence_with_connection(conn, project_id)

    return {"version": version, "snapshot": snapshot}
