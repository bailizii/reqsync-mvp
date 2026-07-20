from __future__ import annotations

from pathlib import Path

from backend.app.services.analysis_service import confirm_analysis
from backend.app.services.export_service import export_meeting_markdown
from tests.support import TemporaryDatabaseTestCase


FIXTURE_DIR = Path(__file__).parent / "fixtures"


class ExportMeetingMarkdownTests(TemporaryDatabaseTestCase):
    def test_second_round_export_matches_markdown_snapshot(self) -> None:
        first_analysis_id, _ = self.create_succeeded_analysis(1)
        confirm_analysis(first_analysis_id)
        second_analysis_id, _ = self.create_succeeded_analysis(2)
        confirm_analysis(second_analysis_id)

        filename, content = export_meeting_markdown(self.meeting(2)["id"])

        self.assertEqual(filename, "基金推荐助手_第2轮需求分析_20260612.md")
        expected = (FIXTURE_DIR / "fund_demo_round_2.md").read_text(encoding="utf-8")
        self.assertEqual(content, expected)

    def test_export_distinguishes_meeting_facts_from_ai_inference(self) -> None:
        analysis_id, _ = self.create_succeeded_analysis(1)
        confirm_analysis(analysis_id)

        _, content = export_meeting_markdown(self.meeting(1)["id"])

        self.assertIn("（会议事实）", content)
        self.assertIn("（AI 建议/推断）", content)
        self.assertIn("- 当前基线版本：V1", content)

    def test_export_rejects_unknown_meeting(self) -> None:
        with self.assertRaisesRegex(ValueError, "会议不存在"):
            export_meeting_markdown(999_999)
