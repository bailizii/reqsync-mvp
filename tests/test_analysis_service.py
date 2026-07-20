from __future__ import annotations

import copy
from types import SimpleNamespace
from unittest.mock import patch

from backend.app.core.database import connect
from backend.app.services import analysis_service
from backend.app.services.analysis_service import (
    baseline_versions,
    confirm_analysis,
    current_requirements,
    fail_interrupted_analyses,
    get_analysis_run,
    get_baseline_version,
    start_analysis,
)
from backend.app.services.mock_llm import analyze_mock
from backend.app.services.llm_client import LLMResponseParseError
from tests.support import TemporaryDatabaseTestCase


class ConfirmAnalysisTests(TemporaryDatabaseTestCase):
    def test_confirm_analysis_builds_and_merges_v1_v2_baselines(self) -> None:
        first_analysis_id, _ = self.create_succeeded_analysis(1)
        first_confirmation = confirm_analysis(first_analysis_id)

        self.assertEqual(first_confirmation["version"], "V1")
        self.assertEqual(len(first_confirmation["snapshot"]["requirements"]), 6)
        first_requirements = current_requirements(self.project_id)
        first_by_title = {item["title"]: item for item in first_requirements}
        self.assertTrue(
            first_by_title["推荐结果对客展示存在合规风险"]["is_ai_inference"]
        )

        v1_snapshot_before = get_baseline_version(self.project_id, "V1")["snapshot"]
        original_ids = {
            "user": first_by_title["使用对象待明确"]["id"],
            "recommendation": first_by_title["基金推荐助手推荐能力"]["id"],
            "data": first_by_title["产品数据来源待确认"]["id"],
        }

        second_analysis_id, _ = self.create_succeeded_analysis(2)
        second_confirmation = confirm_analysis(second_analysis_id)

        self.assertEqual(second_confirmation["version"], "V2")
        self.assertEqual(
            [item["version"] for item in baseline_versions(self.project_id)],
            ["V1", "V2"],
        )

        current = current_requirements(self.project_id)
        current_by_title = {item["title"]: item for item in current}
        self.assertEqual(len(current), 7)
        self.assertEqual(
            current_by_title["使用对象：客户经理"]["id"],
            original_ids["user"],
        )
        self.assertEqual(
            current_by_title["基金推荐助手推荐能力"]["id"],
            original_ids["recommendation"],
        )
        self.assertEqual(
            current_by_title["统一产品库作为产品数据来源"]["id"],
            original_ids["data"],
        )
        self.assertNotEqual(
            current_by_title["产品库更新频率和责任人待确认"]["id"],
            original_ids["data"],
        )
        self.assertEqual(
            current_by_title["产品库更新频率和责任人待确认"]["status"],
            "pending",
        )
        self.assertFalse(
            current_by_title["推荐结果必须人工确认后对外使用"]["is_ai_inference"]
        )

        v1_snapshot_after = get_baseline_version(self.project_id, "V1")["snapshot"]
        self.assertEqual(v1_snapshot_after, v1_snapshot_before)
        self.assertEqual(len(v1_snapshot_after["requirements"]), 6)
        self.assertIn(
            "推荐结果对客展示存在合规风险",
            {item["title"] for item in v1_snapshot_after["requirements"]},
        )

        v2_snapshot = get_baseline_version(self.project_id, "V2")["snapshot"]
        self.assertEqual(len(v2_snapshot["requirements"]), 7)
        self.assertEqual(
            {change["type"] for change in v2_snapshot["changes"]},
            {"new", "confirmed", "modified", "resolved"},
        )
        self.assertEqual(
            {
                item["recommended_type"]
                for item in v2_snapshot["implementation_recommendations"]
            },
            {"hybrid", "structured_query", "rule_engine", "human_review"},
        )

        with connect() as conn:
            question_counts = {
                row["status"]: row["count"]
                for row in conn.execute(
                    """
                    SELECT status, COUNT(*) AS count
                    FROM open_questions
                    WHERE project_id = ?
                    GROUP BY status
                    """,
                    (self.project_id,),
                ).fetchall()
            }
            open_question = conn.execute(
                """
                SELECT question
                FROM open_questions
                WHERE project_id = ? AND status = 'open'
                """,
                (self.project_id,),
            ).fetchone()
            evidence_count = conn.execute(
                "SELECT COUNT(*) AS count FROM evidence_refs WHERE project_id = ?",
                (self.project_id,),
            ).fetchone()["count"]
            second_meeting_updated = conn.execute(
                "SELECT baseline_updated FROM meetings WHERE id = ?",
                (self.meeting(2)["id"],),
            ).fetchone()["baseline_updated"]

        self.assertEqual(question_counts, {"open": 1, "resolved": 4})
        self.assertEqual(
            open_question["question"],
            "统一产品库的更新频率和字段责任人是谁？",
        )
        self.assertEqual(evidence_count, 23)
        self.assertEqual(second_meeting_updated, 1)

        with self.assertRaisesRegex(ValueError, "已经更新过需求基线"):
            confirm_analysis(second_analysis_id)

    def test_confirm_analysis_rejects_run_that_is_not_succeeded(self) -> None:
        analysis_id, _ = self.create_succeeded_analysis(1)
        with connect() as conn:
            conn.execute(
                "UPDATE analysis_runs SET status = 'running' WHERE id = ?",
                (analysis_id,),
            )

        with self.assertRaisesRegex(ValueError, "只有分析成功后"):
            confirm_analysis(analysis_id)

        self.assertEqual(baseline_versions(self.project_id), [])
        self.assertEqual(current_requirements(self.project_id), [])


class AnalysisExecutionTests(TemporaryDatabaseTestCase):
    def test_start_analysis_returns_existing_active_run_without_duplicate(self) -> None:
        meeting = self.meeting(1)
        with connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO analysis_runs
                (meeting_id, prompt_version, model_name, status, created_at, updated_at)
                VALUES (?, 'mvp-v1', 'deepseek-v4-pro', 'running', ?, ?)
                """,
                (meeting["id"], "2026-07-02T10:00:00", "2026-07-02T10:00:01"),
            )
            active_id = int(cursor.lastrowid)
            conn.execute(
                "UPDATE meetings SET analysis_status = 'running' WHERE id = ?",
                (meeting["id"],),
            )

        with patch.object(
            analysis_service,
            "settings",
            SimpleNamespace(mock_llm=False, llm_model="deepseek-v4-pro"),
        ):
            returned = start_analysis(meeting["id"])

        self.assertEqual(returned["id"], active_id)
        with connect() as conn:
            count = conn.execute(
                "SELECT COUNT(*) AS count FROM analysis_runs WHERE meeting_id = ?",
                (meeting["id"],),
            ).fetchone()["count"]
        self.assertEqual(count, 1)

    def test_fail_interrupted_analyses_marks_active_jobs_and_meetings_failed(self) -> None:
        first = self.meeting(1)
        second = self.meeting(2)
        with connect() as conn:
            conn.executemany(
                """
                INSERT INTO analysis_runs
                (meeting_id, prompt_version, model_name, status, created_at, updated_at)
                VALUES (?, 'mvp-v1', 'deepseek-v4-pro', ?, ?, ?)
                """,
                [
                    (first["id"], "queued", "2026-07-02T10:00:00", "2026-07-02T10:00:00"),
                    (second["id"], "running", "2026-07-02T10:00:00", "2026-07-02T10:00:01"),
                ],
            )
            conn.executemany(
                "UPDATE meetings SET analysis_status = ? WHERE id = ?",
                [("queued", first["id"]), ("running", second["id"])],
            )

        self.assertEqual(fail_interrupted_analyses(), 2)

        with connect() as conn:
            runs = conn.execute(
                "SELECT status, error_message FROM analysis_runs ORDER BY id"
            ).fetchall()
            meetings = conn.execute(
                "SELECT analysis_status FROM meetings ORDER BY meeting_no"
            ).fetchall()
        self.assertEqual([row["status"] for row in runs], ["failed", "failed"])
        self.assertTrue(all("无法自动恢复" in row["error_message"] for row in runs))
        self.assertEqual(
            [row["analysis_status"] for row in meetings],
            ["failed", "failed"],
        )

    def test_real_analysis_repairs_schema_and_preserves_raw_response(self) -> None:
        meeting = self.meeting(1)
        valid_result = analyze_mock(meeting, None)
        invalid_result = copy.deepcopy(valid_result)
        invalid_result["open_questions"][0].pop("question")
        with connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO analysis_runs
                (meeting_id, prompt_version, model_name, status, created_at, updated_at)
                VALUES (?, 'mvp-v1', 'deepseek-v4-pro', 'queued', ?, ?)
                """,
                (meeting["id"], "2026-07-02T10:00:00", "2026-07-02T10:00:00"),
            )
            analysis_id = int(cursor.lastrowid)

        with (
            patch.object(
                analysis_service,
                "settings",
                SimpleNamespace(mock_llm=False),
            ),
            patch.object(
                analysis_service,
                "analyze_with_llm",
                return_value=(invalid_result, "original raw response"),
            ),
            patch.object(
                analysis_service,
                "structured_mode",
                return_value="json_object",
            ),
            patch.object(
                analysis_service,
                "repair_analysis_result",
                return_value=(valid_result, "repaired raw response"),
            ) as repair,
            patch.object(analysis_service.time, "sleep"),
        ):
            analysis_service._run_analysis(analysis_id, meeting)

        run = get_analysis_run(analysis_id)
        self.assertEqual(run["status"], "succeeded")
        self.assertIsNotNone(run["result"])
        self.assertIn("original raw response", run["raw_model_output"])
        self.assertIn("repaired raw response", run["raw_model_output"])
        repair.assert_called_once()

    def test_real_analysis_preserves_raw_response_when_json_cannot_be_repaired(self) -> None:
        meeting = self.meeting(1)
        with connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO analysis_runs
                (meeting_id, prompt_version, model_name, status, created_at, updated_at)
                VALUES (?, 'mvp-v1', 'deepseek-v4-pro', 'queued', ?, ?)
                """,
                (meeting["id"], "2026-07-03T10:00:00", "2026-07-03T10:00:00"),
            )
            analysis_id = int(cursor.lastrowid)

        with (
            patch.object(
                analysis_service,
                "settings",
                SimpleNamespace(mock_llm=False),
            ),
            patch.object(
                analysis_service,
                "analyze_with_llm",
                side_effect=LLMResponseParseError(
                    "响应无法解析",
                    "original and repaired raw responses",
                ),
            ),
            patch.object(
                analysis_service,
                "structured_mode",
                return_value="json_object",
            ),
            patch.object(analysis_service.time, "sleep"),
        ):
            analysis_service._run_analysis(analysis_id, meeting)

        run = get_analysis_run(analysis_id)
        self.assertEqual(run["status"], "failed")
        self.assertIn(
            "original and repaired raw responses",
            run["raw_model_output"],
        )

    def test_governance_failure_reuses_persisted_core_on_retry(self) -> None:
        meeting = self.meeting(1)
        full_result = analyze_mock(meeting, None)
        core = {
            key: full_result[key]
            for key in analysis_service.CORE_FIELDS
        }
        governance = {
            key: full_result[key]
            for key in analysis_service.GOVERNANCE_FIELDS
        }
        with connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO analysis_runs
                (meeting_id, prompt_version, model_name, status, created_at, updated_at)
                VALUES (?, 'mvp-v2-phased', 'deepseek-v4-pro', 'queued', ?, ?)
                """,
                (
                    meeting["id"],
                    "2026-07-03T10:00:00",
                    "2026-07-03T10:00:00",
                ),
            )
            analysis_id = int(cursor.lastrowid)

        with (
            patch.object(
                analysis_service,
                "settings",
                SimpleNamespace(mock_llm=False),
            ),
            patch.object(
                analysis_service,
                "structured_mode",
                return_value="strict_tool",
            ),
            patch.object(
                analysis_service,
                "analyze_core_with_llm",
                return_value=(core, "core raw"),
            ) as core_call,
            patch.object(
                analysis_service,
                "analyze_governance_with_llm",
                side_effect=LLMResponseParseError(
                    "阶段二输出被截断",
                    "governance truncated raw",
                ),
            ),
            patch.object(analysis_service.time, "sleep"),
        ):
            analysis_service._run_analysis(analysis_id, meeting)

        first_run = get_analysis_run(analysis_id)
        self.assertEqual(first_run["status"], "failed")
        self.assertIsNotNone(first_run["result"])
        self.assertEqual(
            {phase["phase"]: phase["status"] for phase in first_run["phases"]},
            {"core": "succeeded", "governance": "failed"},
        )
        self.assertIn("core raw", first_run["raw_model_output"])
        self.assertIn(
            "governance truncated raw",
            first_run["raw_model_output"],
        )
        core_call.assert_called_once()

        with (
            patch.object(
                analysis_service,
                "settings",
                SimpleNamespace(
                    mock_llm=False,
                    llm_model="deepseek-v4-pro",
                ),
            ),
            patch.object(
                analysis_service.threading,
                "Thread",
            ) as thread,
        ):
            resumed = start_analysis(meeting["id"])

        self.assertEqual(resumed["id"], analysis_id)
        self.assertEqual(resumed["status"], "queued")
        thread.assert_called_once()
        thread.return_value.start.assert_called_once()

        with (
            patch.object(
                analysis_service,
                "settings",
                SimpleNamespace(mock_llm=False),
            ),
            patch.object(
                analysis_service,
                "structured_mode",
                return_value="strict_tool",
            ),
            patch.object(
                analysis_service,
                "analyze_core_with_llm",
            ) as retried_core,
            patch.object(
                analysis_service,
                "analyze_governance_with_llm",
                return_value=(governance, "governance retry raw"),
            ) as retried_governance,
            patch.object(analysis_service.time, "sleep"),
        ):
            analysis_service._run_analysis(analysis_id, meeting)

        final_run = get_analysis_run(analysis_id)
        self.assertEqual(final_run["status"], "succeeded")
        self.assertEqual(final_run["result"], full_result)
        self.assertEqual(
            {phase["phase"]: phase["status"] for phase in final_run["phases"]},
            {"core": "succeeded", "governance": "succeeded"},
        )
        retried_core.assert_not_called()
        retried_governance.assert_called_once()
