from __future__ import annotations

import unittest

from backend.app.services.transcript_parser import (
    evidence,
    normalize_transcript,
    parse_transcript,
)


class TranscriptParserTests(unittest.TestCase):
    def test_normalize_transcript_handles_mixed_line_endings_and_whitespace(self) -> None:
        raw = "  开场  \r\n\r发言\t \r结束\r\n"

        self.assertEqual(normalize_transcript(raw), "开场\n\n发言\n结束")

    def test_parse_transcript_supports_timestamp_first_and_simple_speaker_lines(self) -> None:
        parsed = parse_transcript(
            "\r\n".join(
                [
                    "[00:01:12] 王敏（业务）：第一句",
                    "09:15 李强: 第二句",
                    "赵琳：第三句",
                    "没有说话人的备注",
                ]
            )
        )

        self.assertEqual(
            parsed["segments"],
            [
                {
                    "paragraph_no": 1,
                    "speaker": "王敏（业务）",
                    "timestamp": "00:01:12",
                    "text": "第一句",
                },
                {
                    "paragraph_no": 2,
                    "speaker": "李强",
                    "timestamp": "09:15",
                    "text": "第二句",
                },
                {
                    "paragraph_no": 3,
                    "speaker": "赵琳",
                    "timestamp": "",
                    "text": "第三句",
                },
                {
                    "paragraph_no": 4,
                    "speaker": "",
                    "timestamp": "",
                    "text": "没有说话人的备注",
                },
            ],
        )
        self.assertCountEqual(parsed["speakers"], ["王敏（业务）", "李强", "赵琳"])

    def test_parse_transcript_supports_two_line_speaker_headers(self) -> None:
        parsed = parse_transcript(
            "Alex Chen 00:03:05\n第一段发言\n\n产品经理 09:30\n第二段发言"
        )

        self.assertEqual(
            parsed["segments"],
            [
                {
                    "paragraph_no": 2,
                    "speaker": "Alex Chen",
                    "timestamp": "00:03:05",
                    "text": "第一段发言",
                },
                {
                    "paragraph_no": 5,
                    "speaker": "产品经理",
                    "timestamp": "09:30",
                    "text": "第二段发言",
                },
            ],
        )
        self.assertCountEqual(parsed["speakers"], ["Alex Chen", "产品经理"])

    def test_evidence_keeps_fact_reference_fields(self) -> None:
        item = evidence(
            "王敏",
            "00:01",
            "仅供客户经理内部参考。",
            paragraph_no=3,
            context_before="前文",
            context_after="后文",
        )

        self.assertEqual(
            item,
            {
                "speaker": "王敏",
                "timestamp": "00:01",
                "quote": "仅供客户经理内部参考。",
                "paragraph_no": 3,
                "context_before": "前文",
                "context_after": "后文",
            },
        )
