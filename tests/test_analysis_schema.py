from __future__ import annotations

import unittest

from backend.app.schemas.analysis_schema import validate_analysis_result


class AnalysisSchemaNormalizationTests(unittest.TestCase):
    def test_normalizes_common_real_model_aliases_without_llm_retry(self) -> None:
        payload = {
            "meeting_overview": {
                "purpose": "需求沟通",
                "summary": "讨论方案",
            },
            "requirements": [
                {
                    "category": "functional_requirement",
                    "title": "画像能力",
                    "description": "形成客户画像。",
                    "status": "planned",
                    "confidence": "certain",
                    "evidence": [],
                }
            ],
            "decisions": [
                {
                    "decision_id": "DEC-001",
                    "description": "先完成画像逻辑。",
                    "evidence": [],
                }
            ],
            "changes": [
                {
                    "change_id": "CHG-001",
                    "description": "新增画像逻辑。",
                    "evidence": [],
                }
            ],
            "open_questions": [],
            "risks": [
                {
                    "risk_id": "RISK-001",
                    "description": "规则尚未确认。",
                    "severity": "moderate",
                    "mitigation": "请业务补充规则。",
                    "evidence": [],
                }
            ],
            "action_items": [
                {
                    "item": "补充业务规则",
                    "assigned_to": "业务负责人",
                    "due_date": None,
                    "evidence": [],
                }
            ],
            "implementation_recommendations": [],
            "dimension_coverage": {
                "covered_dimensions": [
                    "business_goal",
                    "functional_requirement",
                ],
                "summary": "已覆盖核心目标和功能。",
            },
        }

        result = validate_analysis_result(payload)

        self.assertEqual(result["requirements"][0]["status"], "proposed")
        self.assertEqual(result["requirements"][0]["confidence"], "medium")
        self.assertEqual(result["decisions"][0]["title"], "先完成画像逻辑。")
        self.assertEqual(result["decisions"][0]["content"], "先完成画像逻辑。")
        self.assertEqual(result["changes"][0]["type"], "new")
        self.assertEqual(result["changes"][0]["current_content"], "新增画像逻辑。")
        self.assertEqual(result["risks"][0]["title"], "规则尚未确认。")
        self.assertEqual(result["risks"][0]["severity"], "medium")
        self.assertEqual(result["risks"][0]["suggestion"], "请业务补充规则。")
        self.assertEqual(result["action_items"][0]["content"], "补充业务规则")
        self.assertEqual(result["action_items"][0]["owner"], "业务负责人")
        self.assertEqual(result["action_items"][0]["due_date"], "待补充")
        self.assertEqual(
            {item["dimension"] for item in result["dimension_coverage"]},
            {"business_goal", "functional_requirement"},
        )
