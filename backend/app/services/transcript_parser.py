from __future__ import annotations

import re
from typing import Any


TIMESTAMP = r"\d{1,2}:\d{2}(?::\d{2})?"


def normalize_transcript(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in text.split("\n")]
    return "\n".join(lines).strip()


def parse_transcript(text: str) -> dict[str, Any]:
    normalized = normalize_transcript(text)
    lines = normalized.splitlines()
    segments: list[dict[str, Any]] = []
    speakers: set[str] = set()
    pending_header: tuple[str, str] | None = None

    for idx, raw_line in enumerate(lines, start=1):
        line = raw_line.strip()
        if not line:
            continue

        bracketed = re.match(
            rf"^\[?(?P<ts>{TIMESTAMP})\]?\s*(?P<speaker>[^：:]+)[：:]\s*(?P<text>.+)$",
            line,
        )
        if bracketed:
            speaker = bracketed.group("speaker").strip()
            timestamp = bracketed.group("ts").strip()
            content = bracketed.group("text").strip()
            speakers.add(speaker)
            segments.append(
                {
                    "paragraph_no": idx,
                    "speaker": speaker,
                    "timestamp": timestamp,
                    "text": content,
                }
            )
            pending_header = None
            continue

        name_time = re.match(rf"^(?P<speaker>\S[^\n]{{0,28}}?)\s+(?P<ts>{TIMESTAMP})$", line)
        if name_time:
            pending_header = (
                name_time.group("speaker").strip(),
                name_time.group("ts").strip(),
            )
            speakers.add(pending_header[0])
            continue

        if pending_header:
            speaker, timestamp = pending_header
            segments.append(
                {
                    "paragraph_no": idx,
                    "speaker": speaker,
                    "timestamp": timestamp,
                    "text": line,
                }
            )
            pending_header = None
            continue

        simple = re.match(r"^(?P<speaker>[^：:]{1,32})[：:]\s*(?P<text>.+)$", line)
        if simple:
            speaker = simple.group("speaker").strip()
            speakers.add(speaker)
            segments.append(
                {
                    "paragraph_no": idx,
                    "speaker": speaker,
                    "timestamp": "",
                    "text": simple.group("text").strip(),
                }
            )
        else:
            segments.append(
                {
                    "paragraph_no": idx,
                    "speaker": "",
                    "timestamp": "",
                    "text": line,
                }
            )

    return {
        "normalized_text": normalized,
        "speakers": sorted(speakers),
        "segments": segments,
    }


def evidence(
    speaker: str,
    timestamp: str,
    quote: str,
    paragraph_no: int | None = None,
    context_before: str = "",
    context_after: str = "",
) -> dict[str, Any]:
    return {
        "speaker": speaker,
        "timestamp": timestamp,
        "quote": quote,
        "paragraph_no": paragraph_no,
        "context_before": context_before,
        "context_after": context_after,
    }
