from __future__ import annotations

from backend.app.services.analysis_service import confirm_analysis, current_requirements
from backend.app.services.intelligence_service import get_project_intelligence
from tests.support import TemporaryDatabaseTestCase


class ProjectIntelligenceTests(TemporaryDatabaseTestCase):
    def test_semantic_evidence_is_ready_before_confirmed_graph_exists(self) -> None:
        intelligence = get_project_intelligence(self.project_id)

        self.assertEqual(intelligence["facts"]["baseline_versions"], 0)
        self.assertEqual(intelligence["facts"]["requirements"], 0)
        self.assertEqual(intelligence["semantic"]["meetings"], 2)
        self.assertEqual(intelligence["semantic"]["chunks"], 15)
        self.assertEqual(intelligence["semantic"]["linked_chunks"], 0)
        self.assertEqual(len(intelligence["semantic"]["records"]), 15)
        self.assertFalse(any(item["linked_to_graph"] for item in intelligence["semantic"]["records"]))
        self.assertEqual(intelligence["facts"]["records"]["requirements"], [])
        self.assertEqual(intelligence["graph"]["timeline"], [])
        self.assertEqual(intelligence["graph"]["business_view"]["relationship_count"], 0)
        self.assertEqual(
            intelligence["architecture"]["semantic"]["vector_index"],
            "not_configured",
        )

    def test_confirmed_v1_v2_builds_traceable_requirement_timeline(self) -> None:
        first_analysis_id, _ = self.create_succeeded_analysis(1)
        confirm_analysis(first_analysis_id)

        v1_intelligence = get_project_intelligence(self.project_id)
        self.assertEqual(v1_intelligence["facts"]["latest_baseline"], "V1")
        self.assertEqual(v1_intelligence["facts"]["requirements"], 6)
        self.assertEqual(len(v1_intelligence["graph"]["timeline"]), 6)
        self.assertTrue(
            all(
                item["versions"][0]["relation_from_previous"] == "introduced"
                for item in v1_intelligence["graph"]["timeline"]
            )
        )
        self.assertGreater(v1_intelligence["semantic"]["linked_chunks"], 0)

        requirements = current_requirements(self.project_id)
        recommendation_id = next(
            str(item["id"])
            for item in requirements
            if item["title"] == "基金推荐助手推荐能力"
        )
        second_analysis_id, _ = self.create_succeeded_analysis(2)
        confirm_analysis(second_analysis_id)

        v2_intelligence = get_project_intelligence(self.project_id)
        self.assertEqual(v2_intelligence["facts"]["latest_baseline"], "V2")
        self.assertEqual(v2_intelligence["facts"]["baseline_versions"], 2)
        self.assertEqual(v2_intelligence["facts"]["requirements"], 7)
        self.assertEqual(len(v2_intelligence["facts"]["records"]["requirements"]), 7)
        self.assertEqual(len(v2_intelligence["facts"]["records"]["baselines"]), 2)
        self.assertEqual(v2_intelligence["facts"]["records"]["baselines"][-1]["version"], "V2")
        self.assertTrue(any(item["linked_to_graph"] for item in v2_intelligence["semantic"]["records"]))
        self.assertEqual(len(v2_intelligence["graph"]["timeline"]), 7)
        business_view = v2_intelligence["graph"]["business_view"]
        self.assertGreater(business_view["relationship_count"], 0)
        self.assertEqual(business_view["latest_version"], "V2")
        self.assertEqual(business_view["previous_version"], "V1")
        self.assertGreater(business_view["evidence_coverage"], 0)
        self.assertTrue(business_view["key_insight"])
        self.assertFalse(
            any(
                node["node_type"] in {"meeting", "baseline", "evidence", "requirement_version"}
                for node in business_view["nodes"]
            )
        )
        self.assertTrue(
            all(
                edge["properties"].get("presentation_scope") == "business"
                for edge in business_view["edges"]
            )
        )
        self.assertTrue(
            any(item.get("relation_count", 0) > 0 for item in v2_intelligence["facts"]["records"]["requirements"])
        )
        self.assertTrue(
            any(
                item.get("relationship_reference_count", 0) > 0
                for item in v2_intelligence["semantic"]["records"]
            )
        )

        recommendation = next(
            item
            for item in v2_intelligence["graph"]["timeline"]
            if item["requirement_id"] == recommendation_id
        )
        self.assertEqual(
            [version["version"] for version in recommendation["versions"]],
            ["V1", "V2"],
        )
        self.assertEqual(
            recommendation["versions"][1]["relation_from_previous"],
            "modified",
        )
        stable_recommendation = next(
            node
            for node in v2_intelligence["graph"]["nodes"]
            if node["entity_key"] == f"requirement:{recommendation_id}"
        )
        self.assertEqual(stable_recommendation["valid_from_version"], "V1")
        self.assertIn("modified", v2_intelligence["graph"]["relation_counts"])
        self.assertTrue(
            any(
                change.get("change_type") == "resolved"
                for change in v2_intelligence["graph"]["changes"]
            )
        )
        modified_change = next(
            change
            for change in v2_intelligence["graph"]["changes"]
            if change.get("change_type") == "modified"
        )
        modified_evidence = {
            edge["target_label"]
            for edge in v2_intelligence["graph"]["edges"]
            if edge["source_node_id"] == modified_change["id"]
            and edge["relation_type"] == "supported_by"
        }
        self.assertEqual(
            modified_evidence,
            {
                "金额、目标收益率、是否跨月这些条件用结构化查询筛，风险等级用规则校验。",
                "大模型主要负责理解客户经理输入的自然语言条件，以及生成给客户经理看的推荐解释草稿。",
                "对外沟通前必须由客户经理确认，系统不能自动替客户经理发推荐结论。",
            },
        )
