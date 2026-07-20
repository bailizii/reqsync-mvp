from __future__ import annotations

import copy
import json
from typing import Any
from urllib.parse import urlparse

from backend.app.server import Handler
from tests.support import TemporaryDatabaseTestCase


class InMemoryHandler(Handler):
    """Exercise Handler routing without binding a local TCP port."""

    def __init__(self, path: str, payload: dict[str, Any] | None = None) -> None:
        self.path = path
        self.payload = copy.deepcopy(payload) if payload is not None else {}
        self.response_status = 0
        self.response_body = b""
        self.response_headers: dict[str, str] = {}
        self.response_content_type = ""

    def _send(
        self,
        status: int,
        body: bytes,
        content_type: str,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.response_status = status
        self.response_body = body
        self.response_content_type = content_type
        self.response_headers = headers or {}

    def _body(self) -> dict[str, Any]:
        return copy.deepcopy(self.payload)

    def dispatch(self, method: str) -> tuple[int, Any, dict[str, str]]:
        try:
            self._route(method)
        except Exception as exc:
            self._error(exc)
        headers = {"Content-Type": self.response_content_type, **self.response_headers}
        return self._decode_response(headers)

    def _decode_response(self, headers: dict[str, str]) -> tuple[int, Any, dict[str, str]]:
        content_type = headers.get("Content-Type", "")
        if content_type.startswith("application/json"):
            return (
                self.response_status,
                json.loads(self.response_body.decode("utf-8")),
                headers,
            )
        return self.response_status, self.response_body.decode("utf-8"), headers


class HttpApiTests(TemporaryDatabaseTestCase):
    def request(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
    ) -> tuple[int, Any, dict[str, str]]:
        parsed = urlparse(path)
        handler = InMemoryHandler(parsed.geturl(), payload)
        return handler.dispatch(method)

    def test_health_and_missing_route_keep_json_contract(self) -> None:
        status, body, _ = self.request("GET", "/api/health")

        self.assertEqual(status, 200)
        self.assertTrue(body["ok"])
        self.assertIn("business_goal", body["labels"]["dimensions"])
        self.assertIn("structured_mode", body["llm"])
        self.assertNotIn("api_key", body["llm"])

        status, body, _ = self.request("GET", "/api/not-found")

        self.assertEqual(status, 404)
        self.assertEqual(
            body,
            {"error": {"code": "not_found", "message": "接口不存在"}},
        )

    def test_project_and_meeting_routes_validate_input_and_parse_transcript(self) -> None:
        status, body, _ = self.request("POST", "/api/projects", {"name": "  "})

        self.assertEqual(status, 400)
        self.assertEqual(body["error"]["code"], "bad_request")
        self.assertEqual(body["error"]["message"], "项目名称不能为空")

        status, project, _ = self.request(
            "POST",
            "/api/projects",
            {
                "name": "HTTP API 回归项目",
                "description": "覆盖标准库路由契约",
                "business_owner": "业务测试",
                "tech_owner": "科技测试",
            },
        )

        self.assertEqual(status, 201)
        self.assertEqual(project["name"], "HTTP API 回归项目")
        self.assertFalse(project["is_demo"])
        self.assertEqual(project["metrics"]["coverage"], 0)

        status, memory, _ = self.request(
            "GET",
            f"/api/projects/{project['id']}/intelligence",
        )
        self.assertEqual(status, 200)
        self.assertEqual(memory["semantic"]["chunks"], 0)
        self.assertEqual(memory["graph"]["node_count"], 1)

        status, body, _ = self.request(
            "POST",
            f"/api/projects/{project['id']}/meetings",
            {"raw_text": "\n"},
        )

        self.assertEqual(status, 400)
        self.assertEqual(body["error"]["message"], "会议文字不能为空")

        raw_text = "\n".join(
            [
                "[09:00] 产品经理：先确认审批流程。",
                "技术负责人：需要记录操作日志。",
                "没有说话人的备注也要保留。",
            ]
        )
        status, meeting, _ = self.request(
            "POST",
            f"/api/projects/{project['id']}/meetings",
            {
                "title": "HTTP 路由测试会议",
                "meeting_date": "2026-07-15",
                "raw_text": raw_text,
            },
        )

        self.assertEqual(status, 201)
        self.assertEqual(meeting["meeting_no"], 1)
        self.assertEqual(meeting["analysis_status"], "not_started")
        self.assertCountEqual(meeting["speakers"], ["产品经理", "技术负责人"])
        self.assertEqual(
            [segment["text"] for segment in meeting["segments"]],
            ["先确认审批流程。", "需要记录操作日志。", "没有说话人的备注也要保留。"],
        )
        self.assertEqual(
            meeting["speaker_mapping"]["产品经理"]["display_name"],
            "产品经理",
        )

    def test_analysis_patch_confirm_and_baseline_version_routes(self) -> None:
        analysis_id, result = self.create_succeeded_analysis(1)
        edited_result = copy.deepcopy(result)
        edited_result["meeting_overview"]["summary"] = "HTTP PATCH 更新后的会议摘要。"

        status, run, _ = self.request(
            "PATCH",
            f"/api/analysis-runs/{analysis_id}",
            {"result": edited_result},
        )

        self.assertEqual(status, 200)
        self.assertEqual(run["status"], "succeeded")
        self.assertEqual(
            run["result"]["meeting_overview"]["summary"],
            "HTTP PATCH 更新后的会议摘要。",
        )

        status, confirmation, _ = self.request(
            "POST",
            f"/api/analysis-runs/{analysis_id}/confirm",
        )

        self.assertEqual(status, 200)
        self.assertEqual(confirmation["version"], "V1")
        self.assertEqual(
            confirmation["snapshot"]["overview"]["summary"],
            "HTTP PATCH 更新后的会议摘要。",
        )

        status, body, _ = self.request(
            "GET",
            f"/api/projects/{self.project_id}/baseline/versions",
        )

        self.assertEqual(status, 200)
        self.assertEqual([item["version"] for item in body["versions"]], ["V1"])

        status, version, _ = self.request(
            "GET",
            f"/api/projects/{self.project_id}/baseline/versions/V1",
        )

        self.assertEqual(status, 200)
        self.assertEqual(version["version"], "V1")
        self.assertEqual(
            version["snapshot"]["overview"]["summary"],
            "HTTP PATCH 更新后的会议摘要。",
        )

    def test_demo_project_delete_is_blocked_with_stable_error_code(self) -> None:
        status, body, _ = self.request("DELETE", f"/api/projects/{self.project_id}")

        self.assertEqual(status, 400)
        self.assertEqual(body["error"]["code"], "demo_project_locked")
        self.assertIn("演示项目不能删除", body["error"]["message"])

    def test_project_intelligence_route_exposes_dual_store_and_graph(self) -> None:
        analysis_id, _ = self.create_succeeded_analysis(1)
        status, confirmation, _ = self.request(
            "POST",
            f"/api/analysis-runs/{analysis_id}/confirm",
        )
        self.assertEqual(status, 200)
        self.assertEqual(confirmation["version"], "V1")

        status, body, _ = self.request(
            "GET",
            f"/api/projects/{self.project_id}/intelligence",
        )

        self.assertEqual(status, 200)
        self.assertEqual(body["architecture"]["facts"]["label"], "业务事实库")
        self.assertEqual(body["architecture"]["semantic"]["label"], "语义证据库")
        self.assertEqual(body["architecture"]["graph"]["label"], "需求关系与影响图谱")
        self.assertEqual(body["facts"]["latest_baseline"], "V1")
        self.assertGreater(len(body["facts"]["records"]["requirements"]), 0)
        self.assertEqual(body["facts"]["records"]["baselines"][0]["version"], "V1")
        self.assertGreater(body["semantic"]["chunks"], 0)
        self.assertEqual(len(body["semantic"]["records"]), body["semantic"]["chunks"])
        self.assertGreater(body["graph"]["node_count"], 0)
        self.assertIn("business_view", body["graph"])
        self.assertGreater(body["graph"]["business_view"]["relationship_count"], 0)
        self.assertTrue(all(edge["properties"]["presentation_scope"] == "business" for edge in body["graph"]["business_view"]["edges"]))
