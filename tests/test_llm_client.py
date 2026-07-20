from __future__ import annotations

import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from backend.app.services import llm_client


class FakeResponse:
    def __init__(self, payload: dict) -> None:
        self.payload = payload

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *_args) -> None:
        return None

    def read(self) -> bytes:
        return json.dumps(self.payload).encode("utf-8")


class LlmConnectionTests(unittest.TestCase):
    @staticmethod
    def minimal_analysis() -> dict:
        return {
            "meeting_overview": {
                "purpose": "",
                "summary": "",
                "main_topics": [],
                "progress": [],
            },
            "requirements": [],
            "decisions": [],
            "changes": [],
            "open_questions": [],
            "risks": [],
            "action_items": [],
            "implementation_recommendations": [],
            "dimension_coverage": [],
        }

    @staticmethod
    def tool_response(arguments: dict, tool_name: str) -> FakeResponse:
        return FakeResponse(
            {
                "choices": [
                    {
                        "finish_reason": "tool_calls",
                        "message": {
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "call-1",
                                    "type": "function",
                                    "function": {
                                        "name": tool_name,
                                        "arguments": json.dumps(
                                            arguments,
                                            ensure_ascii=False,
                                        ),
                                    },
                                }
                            ],
                        },
                    }
                ],
                "usage": {"total_tokens": 100},
            }
        )

    def test_live_connection_verifies_deepseek_strict_tool_calling(self) -> None:
        settings = SimpleNamespace(
            mock_llm=False,
            llm_base_url="https://api.deepseek.com",
            llm_api_key="secret-key",
            llm_model="deepseek-v4-pro",
            llm_timeout_seconds=10,
            llm_structured_mode="auto",
        )
        analysis = self.minimal_analysis()
        core = {key: analysis[key] for key in llm_client.CORE_FIELDS}
        governance = {
            key: analysis[key]
            for key in llm_client.GOVERNANCE_FIELDS
        }
        responses = [
            self.tool_response(core, llm_client.CORE_TOOL_NAME),
            self.tool_response(governance, llm_client.GOVERNANCE_TOOL_NAME),
        ]

        with (
            patch.object(llm_client, "settings", settings),
            patch.object(
                llm_client.urllib.request,
                "urlopen",
                side_effect=responses,
            ) as urlopen,
            patch.object(llm_client.time, "monotonic", side_effect=[1.0, 1.125]),
        ):
            result = llm_client.test_llm_connection()

        self.assertEqual(
            result,
            {
                "ok": True,
                "mode": "live",
                "structured_mode": "strict_tool",
                "tested_phases": ["core", "governance"],
                "model": "deepseek-v4-pro",
                "base_url": "https://api.deepseek.com",
                "latency_ms": 125,
                "message": "模型接口连接成功。",
            },
        )
        self.assertEqual(urlopen.call_count, 2)
        requests = [call.args[0] for call in urlopen.call_args_list]
        bodies = [
            json.loads(request.data.decode("utf-8"))
            for request in requests
        ]
        for request, body in zip(requests, bodies):
            self.assertEqual(
                request.full_url,
                "https://api.deepseek.com/beta/chat/completions",
            )
            self.assertEqual(body["max_tokens"], 1024)
            self.assertEqual(body["thinking"], {"type": "disabled"})
            self.assertTrue(body["tools"][0]["function"]["strict"])
            self.assertNotIn("response_format", body)
            self.assertFalse(body["stream"])
        self.assertEqual(
            [
                body["tool_choice"]["function"]["name"]
                for body in bodies
            ],
            [
                llm_client.CORE_TOOL_NAME,
                llm_client.GOVERNANCE_TOOL_NAME,
            ],
        )
        self.assertNotIn("secret-key", json.dumps(result))

    def test_mock_connection_does_not_call_external_service(self) -> None:
        settings = SimpleNamespace(mock_llm=True)
        with (
            patch.object(llm_client, "settings", settings),
            patch.object(llm_client.urllib.request, "urlopen") as urlopen,
        ):
            result = llm_client.test_llm_connection()

        self.assertTrue(result["ok"])
        self.assertEqual(result["mode"], "mock")
        urlopen.assert_not_called()

    def test_formal_analysis_uses_forced_strict_tool_and_extracts_arguments(self) -> None:
        settings = SimpleNamespace(
            mock_llm=False,
            llm_base_url="https://api.deepseek.com",
            llm_api_key="secret-key",
            llm_model="deepseek-v4-pro",
            llm_timeout_seconds=10,
            llm_structured_mode="strict_tool",
            llm_core_max_output_tokens=10_000,
            llm_governance_max_output_tokens=6_000,
        )
        analysis = self.minimal_analysis()
        core = {key: analysis[key] for key in llm_client.CORE_FIELDS}
        governance = {
            key: analysis[key]
            for key in llm_client.GOVERNANCE_FIELDS
        }
        responses = [
            self.tool_response(core, llm_client.CORE_TOOL_NAME),
            self.tool_response(governance, llm_client.GOVERNANCE_TOOL_NAME),
        ]

        with (
            patch.object(llm_client, "settings", settings),
            patch.object(
                llm_client.urllib.request,
                "urlopen",
                side_effect=responses,
            ) as urlopen,
        ):
            result, raw = llm_client.analyze_with_llm(
                {
                    "title": "测试会议",
                    "meeting_no": 1,
                    "meeting_date": "2026-07-03",
                    "speaker_mapping_json": {},
                    "normalized_text": "业务：测试。",
                },
                None,
            )

        self.assertEqual(result, self.minimal_analysis())
        self.assertIn('"finish_reason": "tool_calls"', raw)
        self.assertIn("--- phase: core ---", raw)
        self.assertIn("--- phase: governance ---", raw)
        self.assertEqual(urlopen.call_count, 2)
        bodies = [
            json.loads(call.args[0].data.decode("utf-8"))
            for call in urlopen.call_args_list
        ]
        self.assertTrue(
            all(body["thinking"] == {"type": "disabled"} for body in bodies)
        )
        self.assertTrue(
            all("reasoning_effort" not in body for body in bodies)
        )
        self.assertEqual(
            [body["max_tokens"] for body in bodies],
            [10_000, 6_000],
        )
        self.assertEqual(
            [
                body["tool_choice"]["function"]["name"]
                for body in bodies
            ],
            [
                llm_client.CORE_TOOL_NAME,
                llm_client.GOVERNANCE_TOOL_NAME,
            ],
        )
        self.assertEqual(
            bodies[0]["messages"][:2],
            bodies[1]["messages"][:2],
        )
        self.assertIn(
            '"phase": "governance"',
            bodies[1]["messages"][2]["content"],
        )
        self.assertTrue(
            all("response_format" not in body for body in bodies)
        )

    def test_length_error_reports_usage_and_configured_limit(self) -> None:
        payload = {
            "choices": [
                {
                    "finish_reason": "length",
                    "message": {
                        "content": None,
                        "tool_calls": [],
                    },
                }
            ],
            "usage": {
                "prompt_tokens": 9_900,
                "completion_tokens": 8_194,
                "total_tokens": 18_094,
            },
        }
        settings = SimpleNamespace(llm_max_output_tokens=16_384)

        with (
            patch.object(llm_client, "settings", settings),
            self.assertRaisesRegex(
                llm_client.LLMResponseParseError,
                "completion_tokens=8194，max_tokens=16384",
            ) as raised,
        ):
            llm_client._tool_arguments(payload, llm_client.STRICT_TOOL_NAME)

        self.assertIn('"finish_reason": "length"', raised.exception.raw_output)

    def test_strict_schema_marks_every_object_property_required(self) -> None:
        def assert_strict_objects(schema: dict) -> None:
            if schema.get("type") == "object":
                properties = schema.get("properties") or {}
                self.assertEqual(set(schema.get("required") or []), set(properties))
                self.assertIs(schema.get("additionalProperties"), False)
                for child in properties.values():
                    assert_strict_objects(child)
            if schema.get("type") == "array":
                assert_strict_objects(schema["items"])
            for variant in schema.get("anyOf") or []:
                assert_strict_objects(variant)

        for schema in (
            llm_client.ANALYSIS_STRICT_SCHEMA,
            llm_client.CORE_STRICT_SCHEMA,
            llm_client.GOVERNANCE_STRICT_SCHEMA,
        ):
            assert_strict_objects(schema)

    def test_non_deepseek_auto_mode_keeps_json_object_compatibility(self) -> None:
        settings = SimpleNamespace(
            llm_base_url="https://compatible.example/v1",
            llm_model="compatible-model",
            llm_structured_mode="auto",
        )
        with patch.object(llm_client, "settings", settings):
            self.assertEqual(llm_client.structured_mode(), "json_object")

    def test_schema_hint_defines_non_empty_item_shapes(self) -> None:
        expected_fields = {
            "decisions": {"title", "content", "evidence"},
            "changes": {
                "type",
                "baseline_requirement_id",
                "previous_content",
                "current_content",
                "reason",
                "evidence",
                "update_suggestion",
            },
            "risks": {
                "type",
                "title",
                "description",
                "severity",
                "suggestion",
                "evidence",
            },
            "action_items": {
                "content",
                "owner",
                "due_date",
                "deliverable",
                "dependencies",
                "evidence",
            },
        }

        for section, fields in expected_fields.items():
            with self.subTest(section=section):
                self.assertEqual(
                    set(llm_client.ANALYSIS_SCHEMA_HINT[section][0]),
                    fields,
                )

    def test_tolerant_json_loader_repairs_unescaped_quotes(self) -> None:
        malformed = (
            '{"summary":"客户说"先排序"。",'
            '"items":[{"name":"A"}]}'
        )

        parsed, repaired = llm_client._loads_json_tolerant(malformed)

        self.assertEqual(parsed["summary"], '客户说"先排序"。')
        self.assertIsNotNone(repaired)

    def test_tolerant_json_loader_repairs_missing_and_trailing_commas(self) -> None:
        malformed = """
        {
          "summary": "完成"
          "items": [
            {"name": "A"}
            {"name": "B"},
          ],
        }
        """

        parsed, repaired = llm_client._loads_json_tolerant(malformed)

        self.assertEqual(
            parsed,
            {
                "summary": "完成",
                "items": [{"name": "A"}, {"name": "B"}],
            },
        )
        self.assertIsNotNone(repaired)
