from __future__ import annotations

import json
import mimetypes
import re
import socket
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, urlparse

from backend.app.core.config import FRONTEND_DIR, settings
from backend.app.core.database import (
    connect,
    init_db,
    json_dumps,
    json_loads,
    now_iso,
    row_to_dict,
    rows_to_dicts,
)
from backend.app.schemas.analysis_schema import DIMENSION_LABELS, IMPLEMENTATION_LABELS, STATUS_LABELS
from backend.app.services.analysis_service import (
    baseline_versions,
    confirm_analysis,
    current_requirements,
    fail_interrupted_analyses,
    get_analysis_run,
    get_baseline_version,
    latest_analysis_for_meeting,
    latest_baseline,
    start_analysis,
    update_analysis_run,
)
from backend.app.services.demo_seed import reset_demo, seed_demo_if_empty
from backend.app.services.export_service import export_meeting_markdown
from backend.app.services.intelligence_service import (
    get_project_intelligence,
    sync_all_project_intelligence,
    sync_project_intelligence_with_connection,
)
from backend.app.services.llm_client import structured_mode, test_llm_connection
from backend.app.services.transcript_parser import parse_transcript


class ApiError(Exception):
    def __init__(self, message: str, status: int = 400, code: str = "bad_request") -> None:
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code


def _project_metrics(conn, project_id: int) -> dict[str, Any]:
    meetings_count = conn.execute(
        "SELECT COUNT(*) AS c FROM meetings WHERE project_id = ?",
        (project_id,),
    ).fetchone()["c"]
    latest_meeting = conn.execute(
        "SELECT meeting_date, created_at FROM meetings WHERE project_id = ? ORDER BY meeting_no DESC LIMIT 1",
        (project_id,),
    ).fetchone()
    pending_questions = conn.execute(
        "SELECT COUNT(*) AS c FROM open_questions WHERE project_id = ? AND status = 'open'",
        (project_id,),
    ).fetchone()["c"]
    open_actions = conn.execute(
        "SELECT COUNT(*) AS c FROM action_items WHERE project_id = ? AND status = 'open'",
        (project_id,),
    ).fetchone()["c"]
    confirmed_requirements = conn.execute(
        "SELECT COUNT(*) AS c FROM requirement_items WHERE project_id = ? AND status = 'confirmed'",
        (project_id,),
    ).fetchone()["c"]
    baseline = conn.execute(
        "SELECT snapshot_json, version FROM project_baselines WHERE project_id = ? ORDER BY id DESC LIMIT 1",
        (project_id,),
    ).fetchone()
    coverage = 0
    baseline_version = ""
    if baseline:
        snapshot = json_loads(baseline["snapshot_json"], {})
        baseline_version = baseline["version"]
        scores = [float(item.get("score", 0)) for item in snapshot.get("dimension_coverage", [])]
        coverage = round(sum(scores) / 12 * 100) if scores else 0
    return {
        "meetings_count": meetings_count,
        "latest_meeting_date": (latest_meeting["meeting_date"] or latest_meeting["created_at"]) if latest_meeting else "",
        "pending_questions": pending_questions,
        "open_actions": open_actions,
        "confirmed_requirements": confirmed_requirements,
        "coverage": coverage,
        "baseline_version": baseline_version,
    }


def _project_with_metrics(project: dict[str, Any], conn) -> dict[str, Any]:
    project["is_demo"] = bool(project.get("is_demo"))
    project["metrics"] = _project_metrics(conn, int(project["id"]))
    return project


def _serialize_meeting(row: dict[str, Any]) -> dict[str, Any]:
    row["baseline_updated"] = bool(row.get("baseline_updated"))
    row["speaker_mapping"] = json_loads(row.pop("speaker_mapping_json", None), {})
    parsed = parse_transcript(row.get("normalized_text") or row.get("raw_text") or "")
    row["speakers"] = parsed["speakers"]
    row["segments"] = parsed["segments"]
    return row


def _read_requirement(requirement_id: int) -> dict[str, Any]:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM requirement_items WHERE id = ?",
            (requirement_id,),
        ).fetchone()
    if not row:
        raise ApiError("需求项不存在", 404, "not_found")
    data = row_to_dict(row) or {}
    data["evidence"] = json_loads(data.get("evidence_json"), [])
    data["is_ai_inference"] = bool(data.get("is_ai_inference"))
    return data


class Handler(BaseHTTPRequestHandler):
    server_version = "RequirementCopilotMVP/0.1"

    def log_message(self, fmt: str, *args: Any) -> None:
        sys.stderr.write("%s - - [%s] %s\n" % (self.address_string(), self.log_date_time_string(), fmt % args))

    def _send(self, status: int, body: bytes, content_type: str, headers: dict[str, str] | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,PATCH,DELETE,OPTIONS")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data: Any, status: int = 200) -> None:
        self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _error(self, exc: Exception) -> None:
        if isinstance(exc, ApiError):
            self._json({"error": {"code": exc.code, "message": exc.message}}, exc.status)
        elif isinstance(exc, ValueError):
            self._json({"error": {"code": "bad_request", "message": str(exc)}}, 400)
        else:
            self._json({"error": {"code": "internal_error", "message": str(exc)}}, 500)

    def _body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length == 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        if not raw:
            return {}
        return json.loads(raw)

    def do_OPTIONS(self) -> None:
        self._send(204, b"", "text/plain")

    def do_GET(self) -> None:
        try:
            self._route("GET")
        except Exception as exc:
            self._error(exc)

    def do_POST(self) -> None:
        try:
            self._route("POST")
        except Exception as exc:
            self._error(exc)

    def do_PATCH(self) -> None:
        try:
            self._route("PATCH")
        except Exception as exc:
            self._error(exc)

    def do_DELETE(self) -> None:
        try:
            self._route("DELETE")
        except Exception as exc:
            self._error(exc)

    def _route(self, method: str) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if path.startswith("/api/"):
            return self._api(method, path, parse_qs(parsed.query))
        if method != "GET":
            raise ApiError("不支持的请求方法", 405, "method_not_allowed")
        return self._static(path)

    def _static(self, path: str) -> None:
        if path == "/" or not Path(path).suffix:
            file_path = FRONTEND_DIR / "index.html"
        else:
            relative = path.lstrip("/")
            file_path = (FRONTEND_DIR / relative).resolve()
            if FRONTEND_DIR.resolve() not in file_path.parents and file_path != FRONTEND_DIR.resolve():
                raise ApiError("非法静态资源路径", 403, "forbidden")
        if not file_path.exists() or not file_path.is_file():
            file_path = FRONTEND_DIR / "index.html"
        content_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
        self._send(200, file_path.read_bytes(), content_type)

    def _api(self, method: str, path: str, query: dict[str, list[str]]) -> None:
        parts = [part for part in path.strip("/").split("/") if part]
        if parts == ["api", "health"] and method == "GET":
            return self._json(
                {
                    "ok": True,
                    "mock_llm": settings.mock_llm,
                    "llm": {
                        "configured": bool(
                            settings.llm_base_url
                            and settings.llm_api_key
                            and settings.llm_model
                        ),
                        "model": settings.llm_model,
                        "base_url": settings.llm_base_url,
                        "timeout_seconds": settings.llm_timeout_seconds,
                        "max_output_tokens": settings.llm_max_output_tokens,
                        "core_max_output_tokens": settings.llm_core_max_output_tokens,
                        "governance_max_output_tokens": settings.llm_governance_max_output_tokens,
                        "structured_mode": structured_mode(),
                    },
                    "labels": {
                        "dimensions": DIMENSION_LABELS,
                        "statuses": STATUS_LABELS,
                        "implementations": IMPLEMENTATION_LABELS,
                    },
                }
            )

        if parts == ["api", "llm", "test"] and method == "POST":
            try:
                return self._json(test_llm_connection())
            except RuntimeError as exc:
                raise ApiError(str(exc), 502, "llm_connection_failed") from exc

        if parts == ["api", "projects"]:
            if method == "GET":
                return self._list_projects()
            if method == "POST":
                return self._create_project()

        if len(parts) == 3 and parts[:2] == ["api", "projects"]:
            project_id = int(parts[2])
            if method == "GET":
                return self._get_project(project_id)
            if method == "PATCH":
                return self._patch_project(project_id)
            if method == "DELETE":
                return self._delete_project(project_id)

        if len(parts) == 4 and parts[:2] == ["api", "projects"] and parts[3] == "meetings":
            project_id = int(parts[2])
            if method == "GET":
                return self._list_meetings(project_id)
            if method == "POST":
                return self._create_meeting(project_id)

        if len(parts) == 4 and parts[:2] == ["api", "projects"] and parts[3] == "intelligence":
            if method == "GET":
                return self._json(get_project_intelligence(int(parts[2])))

        if len(parts) == 3 and parts[:2] == ["api", "meetings"]:
            meeting_id = int(parts[2])
            if method == "GET":
                return self._get_meeting(meeting_id)

        if len(parts) == 4 and parts[:2] == ["api", "meetings"] and parts[3] == "analyze":
            if method == "POST":
                return self._json(start_analysis(int(parts[2])), 202)

        if len(parts) == 3 and parts[:2] == ["api", "analysis-runs"]:
            analysis_id = int(parts[2])
            if method == "GET":
                return self._json(get_analysis_run(analysis_id))
            if method == "PATCH":
                payload = self._body()
                return self._json(update_analysis_run(analysis_id, payload.get("result") or payload))

        if len(parts) == 4 and parts[:2] == ["api", "analysis-runs"] and parts[3] == "confirm":
            if method == "POST":
                return self._json(confirm_analysis(int(parts[2])))

        if len(parts) == 4 and parts[:2] == ["api", "projects"] and parts[3] == "baseline":
            if method == "GET":
                return self._get_baseline(int(parts[2]))

        if len(parts) == 5 and parts[:2] == ["api", "projects"] and parts[3:5] == ["baseline", "versions"]:
            if method == "GET":
                return self._json({"versions": baseline_versions(int(parts[2]))})

        if len(parts) == 6 and parts[:2] == ["api", "projects"] and parts[3:5] == ["baseline", "versions"]:
            if method == "GET":
                return self._json(get_baseline_version(int(parts[2]), parts[5]))

        if len(parts) == 3 and parts[:2] == ["api", "requirements"]:
            if method == "PATCH":
                return self._patch_requirement(int(parts[2]))

        if len(parts) == 3 and parts[:2] == ["api", "questions"]:
            if method == "PATCH":
                return self._patch_question(int(parts[2]))

        if len(parts) == 3 and parts[:2] == ["api", "action-items"]:
            if method == "PATCH":
                return self._patch_action_item(int(parts[2]))

        if len(parts) == 4 and parts[:2] == ["api", "meetings"] and parts[3] == "export":
            if method == "GET":
                filename, content = export_meeting_markdown(int(parts[2]))
                headers = {
                    "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}",
                }
                return self._send(200, content.encode("utf-8"), "text/markdown; charset=utf-8", headers)

        if parts == ["api", "demo", "reset"] and method == "POST":
            return self._json(reset_demo())

        raise ApiError("接口不存在", 404, "not_found")

    def _list_projects(self) -> None:
        with connect() as conn:
            rows = conn.execute("SELECT * FROM projects ORDER BY updated_at DESC, id DESC").fetchall()
            projects = [_project_with_metrics(row_to_dict(row) or {}, conn) for row in rows]
        self._json({"projects": projects})

    def _create_project(self) -> None:
        payload = self._body()
        name = (payload.get("name") or "").strip()
        if not name:
            raise ApiError("项目名称不能为空")
        now = now_iso()
        with connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO projects
                (name, description, business_owner, tech_owner, status, is_demo, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 0, ?, ?)
                """,
                (
                    name,
                    payload.get("description", ""),
                    payload.get("business_owner", ""),
                    payload.get("tech_owner", ""),
                    payload.get("status", "active"),
                    now,
                    now,
                ),
            )
            project_id = int(cur.lastrowid)
        self._get_project(project_id, status=201)

    def _get_project(self, project_id: int, status: int = 200) -> None:
        with connect() as conn:
            row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
            if not row:
                raise ApiError("项目不存在", 404, "not_found")
            project = _project_with_metrics(row_to_dict(row) or {}, conn)
        self._json(project, status)

    def _patch_project(self, project_id: int) -> None:
        payload = self._body()
        allowed = ["name", "description", "business_owner", "tech_owner", "status"]
        updates = [(key, payload[key]) for key in allowed if key in payload]
        if not updates:
            return self._get_project(project_id)
        with connect() as conn:
            if not conn.execute("SELECT id FROM projects WHERE id = ?", (project_id,)).fetchone():
                raise ApiError("项目不存在", 404, "not_found")
            set_sql = ", ".join([f"{key} = ?" for key, _ in updates] + ["updated_at = ?"])
            conn.execute(
                f"UPDATE projects SET {set_sql} WHERE id = ?",
                [value for _, value in updates] + [now_iso(), project_id],
            )
        self._get_project(project_id)

    def _delete_project(self, project_id: int) -> None:
        with connect() as conn:
            row = conn.execute("SELECT is_demo FROM projects WHERE id = ?", (project_id,)).fetchone()
            if not row:
                raise ApiError("项目不存在", 404, "not_found")
            if row["is_demo"]:
                raise ApiError("演示项目不能删除，可以使用重置演示数据恢复", 400, "demo_project_locked")
            conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        self._json({"ok": True})

    def _list_meetings(self, project_id: int) -> None:
        with connect() as conn:
            rows = conn.execute(
                "SELECT * FROM meetings WHERE project_id = ? ORDER BY meeting_no",
                (project_id,),
            ).fetchall()
        self._json({"meetings": [_serialize_meeting(row_to_dict(row) or {}) for row in rows]})

    def _create_meeting(self, project_id: int) -> None:
        payload = self._body()
        raw_text = payload.get("raw_text", "")
        if len(raw_text) > settings.max_transcript_chars:
            raise ApiError("会议文字超过 100,000 字符，建议拆分后上传")
        if not raw_text.strip():
            raise ApiError("会议文字不能为空")
        parsed = parse_transcript(raw_text)
        with connect() as conn:
            project = conn.execute("SELECT id FROM projects WHERE id = ?", (project_id,)).fetchone()
            if not project:
                raise ApiError("项目不存在", 404, "not_found")
            meeting_no = conn.execute(
                "SELECT COALESCE(MAX(meeting_no), 0) + 1 AS n FROM meetings WHERE project_id = ?",
                (project_id,),
            ).fetchone()["n"]
            mapping = payload.get("speaker_mapping") or {
                speaker: {"display_name": speaker, "role": "其他", "department": ""}
                for speaker in parsed["speakers"]
            }
            now = now_iso()
            cur = conn.execute(
                """
                INSERT INTO meetings
                (project_id, title, meeting_no, meeting_date, raw_text, normalized_text,
                 speaker_mapping_json, analysis_status, baseline_updated, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'not_started', 0, ?)
                """,
                (
                    project_id,
                    payload.get("title") or f"第{meeting_no}轮需求沟通",
                    meeting_no,
                    payload.get("meeting_date", ""),
                    raw_text,
                    parsed["normalized_text"],
                    json_dumps(mapping),
                    now,
                ),
            )
            meeting_id = int(cur.lastrowid)
            conn.execute("UPDATE projects SET updated_at = ? WHERE id = ?", (now, project_id))
            sync_project_intelligence_with_connection(conn, project_id)
        self._get_meeting(meeting_id, status=201)

    def _get_meeting(self, meeting_id: int, status: int = 200) -> None:
        with connect() as conn:
            row = conn.execute("SELECT * FROM meetings WHERE id = ?", (meeting_id,)).fetchone()
            if not row:
                raise ApiError("会议不存在", 404, "not_found")
        meeting = _serialize_meeting(row_to_dict(row) or {})
        meeting["latest_analysis"] = latest_analysis_for_meeting(meeting_id)
        self._json(meeting, status)

    def _get_baseline(self, project_id: int) -> None:
        baseline = latest_baseline(project_id)
        self._json(
            {
                "baseline": baseline,
                "requirements": current_requirements(project_id),
                "versions": baseline_versions(project_id),
            }
        )

    def _patch_requirement(self, requirement_id: int) -> None:
        payload = self._body()
        allowed = ["category", "title", "description", "status", "confidence"]
        updates = [(key, payload[key]) for key in allowed if key in payload]
        if updates:
            with connect() as conn:
                set_sql = ", ".join([f"{key} = ?" for key, _ in updates] + ["updated_at = ?"])
                conn.execute(
                    f"UPDATE requirement_items SET {set_sql} WHERE id = ?",
                    [value for _, value in updates] + [now_iso(), requirement_id],
                )
        self._json(_read_requirement(requirement_id))

    def _patch_question(self, question_id: int) -> None:
        payload = self._body()
        allowed = ["question", "reason", "target_role", "priority", "status"]
        updates = [(key, payload[key]) for key in allowed if key in payload]
        with connect() as conn:
            if updates:
                set_sql = ", ".join([f"{key} = ?" for key, _ in updates])
                values = [value for _, value in updates]
                if payload.get("status") == "resolved":
                    set_sql += ", resolved_at = ?"
                    values.append(now_iso())
                conn.execute(f"UPDATE open_questions SET {set_sql} WHERE id = ?", values + [question_id])
            row = conn.execute("SELECT * FROM open_questions WHERE id = ?", (question_id,)).fetchone()
        if not row:
            raise ApiError("问题不存在", 404, "not_found")
        data = row_to_dict(row) or {}
        data["evidence"] = json_loads(data.get("evidence_json"), [])
        self._json(data)

    def _patch_action_item(self, action_id: int) -> None:
        payload = self._body()
        allowed = ["content", "owner", "due_date", "deliverable", "status"]
        updates = [(key, payload[key]) for key in allowed if key in payload]
        with connect() as conn:
            if updates:
                set_sql = ", ".join([f"{key} = ?" for key, _ in updates] + ["updated_at = ?"])
                conn.execute(
                    f"UPDATE action_items SET {set_sql} WHERE id = ?",
                    [value for _, value in updates] + [now_iso(), action_id],
                )
            row = conn.execute("SELECT * FROM action_items WHERE id = ?", (action_id,)).fetchone()
        if not row:
            raise ApiError("待办不存在", 404, "not_found")
        data = row_to_dict(row) or {}
        data["dependencies"] = json_loads(data.get("dependencies_json"), [])
        data["evidence"] = json_loads(data.get("evidence_json"), [])
        self._json(data)


def run() -> None:
    init_db()
    interrupted_count = fail_interrupted_analyses()
    seed_demo_if_empty()
    indexed_project_count = sync_all_project_intelligence()
    server = ThreadingHTTPServer((settings.app_host, settings.app_port), Handler)
    host, port = server.server_address[:2]
    print(f"Requirement Copilot MVP running at http://{host}:{port}")
    print(f"MOCK_LLM={'true' if settings.mock_llm else 'false'}")
    print(f"Demand Memory indexed {indexed_project_count} project(s).")
    if interrupted_count:
        print(f"Marked {interrupted_count} interrupted analysis run(s) as failed.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
    finally:
        server.server_close()


if __name__ == "__main__":
    run()
