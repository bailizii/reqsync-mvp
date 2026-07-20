from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from typing import Any

from backend.app.core.config import settings
from backend.app.schemas.analysis_schema import (
    DIMENSIONS,
    VALID_CHANGE_TYPES,
    VALID_IMPLEMENTATION_TYPES,
    VALID_STATUSES,
)


SYSTEM_PROMPT = """你是业务科技需求共识助手，只根据输入会议文字和现有需求基线分析。
必须遵守：
1. 不得编造负责人、截止时间、数据来源和已确认结论；
2. 明确区分会议事实与 AI 建议，is_ai_inference 必须真实标记；
3. 重要结论必须尽量提供 speaker、timestamp、quote 证据；
4. 没有依据时标记为 pending；
5. 第二轮及后续会议优先识别新增、确认、修改、否定、冲突和已解决问题；
6. 不默认所有功能都应使用 AI，对确定性规则和结构化筛选优先建议规则或查询；
7. 只输出 JSON，不要输出 Markdown；
8. JSON 字符串内容中的双引号必须转义，所有对象字段和数组元素之间必须有逗号；
9. 输出必须精炼：requirements 不超过 20 项，其余每类不超过 12 项；每项 evidence 不超过 2 条，
   quote 不超过 120 个中文字符，title 不超过 40 个中文字符，description 不超过 300 个中文字符，
   summary 不超过 500 个中文字符；避免在不同字段重复大段原文。"""

ANALYSIS_SCHEMA_HINT = {
    "meeting_overview": {
        "purpose": "",
        "summary": "",
        "main_topics": [],
        "progress": [],
    },
    "requirements": [
        {
            "temp_id": "REQ-001",
            "category": "business_goal",
            "title": "",
            "description": "",
            "status": "confirmed",
            "confidence": "high",
            "is_ai_inference": False,
            "evidence": [
                {
                    "speaker": "",
                    "timestamp": "",
                    "quote": "",
                    "paragraph_no": None,
                    "context_before": "",
                    "context_after": "",
                }
            ],
        }
    ],
    "decisions": [
        {
            "title": "",
            "content": "",
            "evidence": [],
        }
    ],
    "changes": [
        {
            "type": "new",
            "baseline_requirement_id": "",
            "previous_content": "",
            "current_content": "",
            "reason": "",
            "evidence": [],
            "update_suggestion": "",
        }
    ],
    "open_questions": [
        {
            "question": "",
            "reason": "",
            "target_role": "",
            "priority": "medium",
            "evidence": [],
        }
    ],
    "risks": [
        {
            "type": "implementation",
            "title": "",
            "description": "",
            "severity": "medium",
            "suggestion": "",
            "evidence": [],
        }
    ],
    "action_items": [
        {
            "content": "",
            "owner": "待补充",
            "due_date": "待补充",
            "deliverable": "",
            "dependencies": [],
            "evidence": [],
        }
    ],
    "implementation_recommendations": [
        {
            "requirement_temp_id": "",
            "requirement_title": "",
            "recommended_type": "traditional_system",
            "reason": "",
            "not_recommended": "",
            "risks": [],
            "architecture_suggestion": "",
        }
    ],
    "dimension_coverage": [
        {
            "dimension": "business_goal",
            "score": 0,
            "reason": "",
        }
    ],
}

STRICT_TOOL_NAME = "submit_analysis_result"
CORE_TOOL_NAME = "submit_core_analysis"
GOVERNANCE_TOOL_NAME = "submit_governance_analysis"


def _strict_object(
    properties: dict[str, Any],
    description: str = "",
) -> dict[str, Any]:
    schema: dict[str, Any] = {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }
    if description:
        schema["description"] = description
    return schema


def _string(description: str = "", enum: list[str] | None = None) -> dict[str, Any]:
    schema: dict[str, Any] = {"type": "string"}
    if description:
        schema["description"] = description
    if enum:
        schema["enum"] = enum
    return schema


def _array(items: dict[str, Any], description: str = "") -> dict[str, Any]:
    schema: dict[str, Any] = {"type": "array", "items": items}
    if description:
        schema["description"] = description
    return schema


def _evidence_schema() -> dict[str, Any]:
    return _strict_object(
        {
            "speaker": _string("原文说话人；未知时为空字符串。"),
            "timestamp": _string("原文时间戳；未知时为空字符串。"),
            "quote": _string("原文直接引文，不得改写或编造。"),
            "paragraph_no": {
                "type": "integer",
                "description": "原文段落序号；未知时填 0。",
            },
            "context_before": _string("必要的前文；没有时为空字符串。"),
            "context_after": _string("必要的后文；没有时为空字符串。"),
        },
        "可追溯到会议原文的证据。",
    )


ANALYSIS_STRICT_SCHEMA = _strict_object(
    {
        "meeting_overview": _strict_object(
            {
                "purpose": _string("本轮会议目的。"),
                "summary": _string("本轮会议摘要。"),
                "main_topics": _array(_string(), "主要议题。"),
                "progress": _array(_string(), "本轮形成的进展。"),
            }
        ),
        "requirements": _array(
            _strict_object(
                {
                    "temp_id": _string("本轮临时需求编号。"),
                    "category": _string(
                        "需求维度。",
                        enum=list(DIMENSIONS),
                    ),
                    "title": _string("简洁的需求标题。"),
                    "description": _string("需求详细说明。"),
                    "status": _string(
                        "需求状态。",
                        enum=sorted(VALID_STATUSES),
                    ),
                    "confidence": _string(
                        "结论置信度。",
                        enum=["low", "medium", "high"],
                    ),
                    "is_ai_inference": {
                        "type": "boolean",
                        "description": "会议未直接确认、由 AI 推断或建议时为 true。",
                    },
                    "evidence": _array(_evidence_schema()),
                }
            )
        ),
        "decisions": _array(
            _strict_object(
                {
                    "title": _string("决策标题。"),
                    "content": _string("决策内容。"),
                    "evidence": _array(_evidence_schema()),
                }
            )
        ),
        "changes": _array(
            _strict_object(
                {
                    "type": _string(
                        "相对现有基线的变化类型。",
                        enum=sorted(VALID_CHANGE_TYPES),
                    ),
                    "baseline_requirement_id": _string(
                        "关联基线需求 ID；无关联时为空字符串。"
                    ),
                    "previous_content": _string("变更前内容；没有时为空字符串。"),
                    "current_content": _string("本轮内容。"),
                    "reason": _string("变化原因。"),
                    "evidence": _array(_evidence_schema()),
                    "update_suggestion": _string("基线更新建议。"),
                }
            )
        ),
        "open_questions": _array(
            _strict_object(
                {
                    "question": _string("待确认问题。"),
                    "reason": _string("为什么需要确认。"),
                    "target_role": _string("建议确认角色；未知时为空字符串。"),
                    "priority": _string(
                        "优先级。",
                        enum=["low", "medium", "high"],
                    ),
                    "evidence": _array(_evidence_schema()),
                }
            )
        ),
        "risks": _array(
            _strict_object(
                {
                    "type": _string("风险类型。"),
                    "title": _string("风险标题。"),
                    "description": _string("风险说明。"),
                    "severity": _string(
                        "风险等级。",
                        enum=["low", "medium", "high"],
                    ),
                    "suggestion": _string("处置建议。"),
                    "evidence": _array(_evidence_schema()),
                }
            )
        ),
        "action_items": _array(
            _strict_object(
                {
                    "content": _string("待办内容。"),
                    "owner": _string("负责人；会议未明确时填“待补充”。"),
                    "due_date": _string("截止时间；会议未明确时填“待补充”。"),
                    "deliverable": _string("交付物；未明确时为空字符串。"),
                    "dependencies": _array(_string(), "前置依赖。"),
                    "evidence": _array(_evidence_schema()),
                }
            )
        ),
        "implementation_recommendations": _array(
            _strict_object(
                {
                    "requirement_temp_id": _string(
                        "关联本轮需求临时 ID；无关联时为空字符串。"
                    ),
                    "requirement_title": _string("关联需求标题。"),
                    "recommended_type": _string(
                        "建议实现方式。",
                        enum=sorted(VALID_IMPLEMENTATION_TYPES),
                    ),
                    "reason": _string("建议理由。"),
                    "not_recommended": _string("不建议采用的方式及原因。"),
                    "risks": _array(_string(), "实现风险。"),
                    "architecture_suggestion": _string("架构建议。"),
                }
            )
        ),
        "dimension_coverage": _array(
            _strict_object(
                {
                    "dimension": _string(
                        "需求维度。",
                        enum=list(DIMENSIONS),
                    ),
                    "score": {
                        "type": "number",
                        "minimum": 0,
                        "maximum": 1,
                        "description": "覆盖分数，0、0.5 或 1。",
                    },
                    "reason": _string("评分理由。"),
                }
            )
        ),
    },
    "完整会议需求分析结果。",
)

ANALYSIS_STRICT_TOOL = {
    "type": "function",
    "function": {
        "name": STRICT_TOOL_NAME,
        "description": "提交符合业务科技需求共识助手契约的完整会议分析结果。",
        "strict": True,
        "parameters": ANALYSIS_STRICT_SCHEMA,
    },
}

CORE_FIELDS = (
    "meeting_overview",
    "requirements",
    "decisions",
    "changes",
    "dimension_coverage",
)
GOVERNANCE_FIELDS = (
    "open_questions",
    "risks",
    "action_items",
    "implementation_recommendations",
)

CORE_STRICT_SCHEMA = _strict_object(
    {
        key: ANALYSIS_STRICT_SCHEMA["properties"][key]
        for key in CORE_FIELDS
    },
    "会议核心事实、需求、决策、基线变化和维度覆盖。",
)
GOVERNANCE_STRICT_SCHEMA = _strict_object(
    {
        key: ANALYSIS_STRICT_SCHEMA["properties"][key]
        for key in GOVERNANCE_FIELDS
    },
    "基于核心事实形成的待确认问题、风险、待办和实现建议。",
)

CORE_STRICT_TOOL = {
    "type": "function",
    "function": {
        "name": CORE_TOOL_NAME,
        "description": "提交会议核心事实与需求变更分析。",
        "strict": True,
        "parameters": CORE_STRICT_SCHEMA,
    },
}
GOVERNANCE_STRICT_TOOL = {
    "type": "function",
    "function": {
        "name": GOVERNANCE_TOOL_NAME,
        "description": "提交基于核心事实的治理与实施建议。",
        "strict": True,
        "parameters": GOVERNANCE_STRICT_SCHEMA,
    },
}


class LLMResponseParseError(RuntimeError):
    def __init__(self, message: str, raw_output: str) -> None:
        super().__init__(message)
        self.raw_output = raw_output


def _strip_json(raw: str) -> str:
    cleaned = raw.strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", cleaned, re.DOTALL)
    if fenced:
        cleaned = fenced.group(1).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start >= 0 and end > start:
        cleaned = cleaned[start : end + 1]
    return cleaned


def _repair_json_syntax(text: str) -> str:
    """Repair a small set of common model-generated JSON syntax mistakes."""
    repaired = re.sub(r",(\s*[}\]])", r"\1", text)
    for _ in range(50):
        try:
            json.loads(repaired, strict=False)
            return repaired
        except json.JSONDecodeError as exc:
            position = min(max(exc.pos, 0), len(repaired))
            previous = position - 1
            while previous >= 0 and repaired[previous].isspace():
                previous -= 1
            current = repaired[position] if position < len(repaired) else ""
            previous_char = repaired[previous] if previous >= 0 else ""
            updated = repaired

            if exc.msg == "Expecting ',' delimiter":
                if current == '"' and previous_char in '"}]0123456789':
                    updated = repaired[:position] + "," + repaired[position:]
                elif previous_char == '"' and current not in ",}]":
                    updated = (
                        repaired[:previous]
                        + '\\"'
                        + repaired[previous + 1 :]
                    )
                elif current in "[{" and previous_char in '"}]0123456789':
                    updated = repaired[:position] + "," + repaired[position:]
                elif previous_char:
                    updated = repaired[:position] + "," + repaired[position:]
            elif exc.msg == "Expecting property name enclosed in double quotes":
                if previous_char == "," and current in "}]":
                    updated = repaired[:previous] + repaired[previous + 1 :]
            elif exc.msg.startswith("Invalid control character") and current:
                escaped = {
                    "\n": "\\n",
                    "\r": "\\r",
                    "\t": "\\t",
                }.get(current, f"\\u{ord(current):04x}")
                updated = repaired[:position] + escaped + repaired[position + 1 :]
            elif exc.msg.startswith("Invalid \\escape") and current == "\\":
                updated = repaired[:position] + "\\\\" + repaired[position + 1 :]

            if updated == repaired:
                return repaired
            repaired = updated
    return repaired


def _loads_json_tolerant(raw: str) -> tuple[dict[str, Any], str | None]:
    cleaned = _strip_json(raw)
    try:
        value = json.loads(cleaned)
        if not isinstance(value, dict):
            raise ValueError("模型返回的 JSON 顶层必须是对象。")
        return value, None
    except json.JSONDecodeError as strict_error:
        repaired = _repair_json_syntax(cleaned)
        try:
            value = json.loads(repaired, strict=False)
        except json.JSONDecodeError:
            raise strict_error
        if not isinstance(value, dict):
            raise ValueError("模型返回的 JSON 顶层必须是对象。")
        return value, repaired if repaired != cleaned else None


def _is_deepseek() -> bool:
    return (
        "api.deepseek.com" in settings.llm_base_url.lower()
        and settings.llm_model.lower().startswith("deepseek-")
    )


def structured_mode() -> str:
    mode = getattr(settings, "llm_structured_mode", "auto") or "auto"
    if mode == "auto":
        return "strict_tool" if _is_deepseek() else "json_object"
    if mode not in {"strict_tool", "json_object"}:
        raise RuntimeError(
            "LLM_STRUCTURED_MODE 仅支持 auto、strict_tool 或 json_object。"
        )
    return mode


def _chat_url(use_strict_beta: bool = False) -> str:
    base = settings.llm_base_url.rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    if use_strict_beta and _is_deepseek() and not base.endswith("/beta"):
        base = f"{base}/beta"
    return f"{base}/chat/completions"


def _completion(
    messages: list[dict[str, str]],
    request_options: dict[str, Any] | None = None,
    *,
    use_strict_beta: bool = False,
) -> dict[str, Any]:
    if not settings.llm_base_url or not settings.llm_api_key or not settings.llm_model:
        raise RuntimeError("未配置 LLM_BASE_URL、LLM_API_KEY 或 LLM_MODEL，请开启 MOCK_LLM=true 或补充配置。")

    body = {
        "model": settings.llm_model,
        "messages": messages,
        "stream": False,
    }
    body.update(request_options or {})
    req = urllib.request.Request(
        _chat_url(use_strict_beta),
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {settings.llm_api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=settings.llm_timeout_seconds) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"模型接口返回 {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"模型接口连接失败: {exc.reason}") from exc

    return payload


def _chat(
    messages: list[dict[str, str]],
    request_options: dict[str, Any] | None = None,
) -> str:
    options = {
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
        **(request_options or {}),
    }
    payload = _completion(messages, options)
    return payload["choices"][0]["message"]["content"]


def _tool_arguments(
    payload: dict[str, Any],
    expected_name: str,
    configured_limit: int | None = None,
) -> tuple[str, str]:
    choices = payload.get("choices") or []
    if not choices:
        raise LLMResponseParseError(
            "模型响应不包含 choices。",
            json.dumps(payload, ensure_ascii=False),
        )
    choice = choices[0]
    finish_reason = choice.get("finish_reason") or ""
    message = choice.get("message") or {}
    raw = json.dumps(
        {
            "finish_reason": finish_reason,
            "content": message.get("content"),
            "tool_calls": message.get("tool_calls") or [],
            "usage": payload.get("usage") or {},
        },
        ensure_ascii=False,
    )
    if finish_reason == "length":
        usage = payload.get("usage") or {}
        completion_tokens = usage.get("completion_tokens")
        configured_limit = configured_limit or getattr(
            settings,
            "llm_max_output_tokens",
            16_384,
        )
        detail = (
            f"（completion_tokens={completion_tokens}，max_tokens={configured_limit}）"
            if completion_tokens is not None
            else f"（max_tokens={configured_limit}）"
        )
        raise LLMResponseParseError(
            f"模型输出因长度限制被截断{detail}。",
            raw,
        )
    tool_calls = message.get("tool_calls") or []
    matching = [
        call
        for call in tool_calls
        if (call.get("function") or {}).get("name") == expected_name
    ]
    if not matching:
        raise LLMResponseParseError(
            f"模型未调用预期工具 {expected_name}。",
            raw,
        )
    arguments = (matching[0].get("function") or {}).get("arguments")
    if not isinstance(arguments, str) or not arguments.strip():
        raise LLMResponseParseError("模型工具参数为空。", raw)
    return arguments, raw


def _strict_tool_call(
    messages: list[dict[str, str]],
    tool: dict[str, Any],
    tool_name: str,
    max_tokens: int,
) -> tuple[dict[str, Any], str]:
    options: dict[str, Any] = {
        "max_tokens": max_tokens,
        "tools": [tool],
        "tool_choice": {
            "type": "function",
            "function": {"name": tool_name},
        },
    }
    if _is_deepseek():
        options["thinking"] = {"type": "disabled"}
    payload = _completion(
        messages,
        options,
        use_strict_beta=_is_deepseek(),
    )
    arguments, raw = _tool_arguments(payload, tool_name, max_tokens)
    try:
        parsed, locally_repaired = _loads_json_tolerant(arguments)
    except (json.JSONDecodeError, ValueError) as exc:
        raise LLMResponseParseError(
            f"Strict Tool Calling 参数不是有效 JSON：{exc}",
            raw,
        ) from exc
    if locally_repaired:
        raw += "\n\n--- locally repaired tool arguments ---\n" + locally_repaired
    return parsed, raw


def test_llm_connection() -> dict[str, Any]:
    if settings.mock_llm:
        return {
            "ok": True,
            "mode": "mock",
            "model": "mock",
            "base_url": "",
            "latency_ms": 0,
            "message": "当前为 Mock 模式，未调用外部模型。",
        }

    started = time.monotonic()
    mode = structured_mode()
    tested_phases: list[str] = []
    if mode == "strict_tool":
        test_cases = [
            (
                "core",
                CORE_STRICT_TOOL,
                CORE_TOOL_NAME,
                (
                    "请调用 submit_core_analysis，返回最小合法结果："
                    "meeting_overview 字符串和数组为空，其他数组为空。"
                ),
            ),
            (
                "governance",
                GOVERNANCE_STRICT_TOOL,
                GOVERNANCE_TOOL_NAME,
                (
                    "请调用 submit_governance_analysis，返回最小合法结果："
                    "所有顶层数组为空。"
                ),
            ),
        ]
        for phase, tool, tool_name, instruction in test_cases:
            _strict_tool_call(
                [
                    {
                        "role": "system",
                        "content": "这是 Strict Tool Calling 连通性测试，不分析业务内容。",
                    },
                    {"role": "user", "content": instruction},
                ],
                tool,
                tool_name,
                1024,
            )
            tested_phases.append(phase)
    else:
        options = {"max_tokens": 32}
        if _is_deepseek():
            options["thinking"] = {"type": "disabled"}
        content = _chat(
            [
                {
                    "role": "system",
                    "content": '你是连通性测试助手。只返回 JSON：{"status":"ok"}',
                },
                {
                    "role": "user",
                    "content": "测试模型接口是否可用。",
                },
            ],
            options,
        )
        if not content or not content.strip():
            raise RuntimeError("模型接口已响应，但返回内容为空。")
    latency_ms = round((time.monotonic() - started) * 1000)
    return {
        "ok": True,
        "mode": "live",
        "structured_mode": mode,
        "tested_phases": tested_phases,
        "model": settings.llm_model,
        "base_url": settings.llm_base_url,
        "latency_ms": latency_ms,
        "message": "模型接口连接成功。",
    }


def repair_analysis_result(
    result: dict[str, Any],
    validation_error: str,
) -> tuple[dict[str, Any], str]:
    options: dict[str, Any] = {}
    if "api.deepseek.com" in settings.llm_base_url.lower():
        options["thinking"] = {"type": "disabled"}
    repaired = _chat(
        [
            {
                "role": "system",
                "content": (
                    "只修复输入 JSON 的字段结构以符合 required_json_shape。"
                    "保留原始语义和证据，不新增会议事实，不输出 Markdown。"
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "validation_error": validation_error[:8_000],
                        "required_json_shape": ANALYSIS_SCHEMA_HINT,
                        "invalid_result": result,
                    },
                    ensure_ascii=False,
                ),
            },
        ],
        options,
    )
    try:
        parsed, locally_repaired = _loads_json_tolerant(repaired)
    except (json.JSONDecodeError, ValueError) as exc:
        raise LLMResponseParseError(
            f"Schema 修复响应仍不是有效 JSON：{exc}",
            repaired,
        ) from exc
    if locally_repaired:
        repaired += "\n\n--- locally repaired JSON ---\n" + locally_repaired
    return parsed, repaired


def _common_analysis_messages(
    meeting: dict[str, Any],
    baseline: dict[str, Any] | None,
) -> list[dict[str, str]]:
    common_input = {
        "meeting": {
            "title": meeting.get("title"),
            "meeting_no": meeting.get("meeting_no"),
            "meeting_date": meeting.get("meeting_date"),
            "speaker_mapping": meeting.get("speaker_mapping_json", {}),
            "transcript": meeting.get("normalized_text"),
        },
        "current_baseline": baseline or {},
    }
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": json.dumps(common_input, ensure_ascii=False),
        },
    ]


def analyze_core_with_llm(
    meeting: dict[str, Any],
    baseline: dict[str, Any] | None,
) -> tuple[dict[str, Any], str]:
    messages = _common_analysis_messages(meeting, baseline)
    messages.append(
        {
            "role": "user",
            "content": (
                "阶段一：只提取会议核心事实、需求、决策、相对基线的变化和维度覆盖。"
                "请通过 submit_core_analysis 提交，不要生成风险、问题、待办或实现建议。"
            ),
        }
    )
    return _strict_tool_call(
        messages,
        CORE_STRICT_TOOL,
        CORE_TOOL_NAME,
        getattr(settings, "llm_core_max_output_tokens", 10_000),
    )


def analyze_governance_with_llm(
    meeting: dict[str, Any],
    baseline: dict[str, Any] | None,
    core_result: dict[str, Any],
) -> tuple[dict[str, Any], str]:
    messages = _common_analysis_messages(meeting, baseline)
    messages.append(
        {
            "role": "user",
            "content": json.dumps(
                {
                    "phase": "governance",
                    "instruction": (
                        "阶段二：基于阶段一结果生成待确认问题、风险、待办和实现建议。"
                        "不要重复输出阶段一字段；证据必须来自会议原文。"
                    ),
                    "core_analysis": core_result,
                },
                ensure_ascii=False,
            ),
        }
    )
    return _strict_tool_call(
        messages,
        GOVERNANCE_STRICT_TOOL,
        GOVERNANCE_TOOL_NAME,
        getattr(settings, "llm_governance_max_output_tokens", 6_000),
    )


def analyze_with_llm(meeting: dict[str, Any], baseline: dict[str, Any] | None) -> tuple[dict[str, Any], str]:
    mode = structured_mode()
    if mode == "strict_tool":
        core_result, core_raw = analyze_core_with_llm(meeting, baseline)
        governance_result, governance_raw = analyze_governance_with_llm(
            meeting,
            baseline,
            core_result,
        )
        return (
            {**core_result, **governance_result},
            (
                "--- phase: core ---\n"
                + core_raw
                + "\n\n--- phase: governance ---\n"
                + governance_raw
            ),
        )

    user_prompt = {
        "meeting": {
            "title": meeting.get("title"),
            "meeting_no": meeting.get("meeting_no"),
            "meeting_date": meeting.get("meeting_date"),
            "speaker_mapping": meeting.get("speaker_mapping_json", {}),
            "transcript": meeting.get("normalized_text"),
        },
        "current_baseline": baseline or {},
    }
    if mode == "json_object":
        user_prompt["required_json_shape"] = ANALYSIS_SCHEMA_HINT
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": json.dumps(user_prompt, ensure_ascii=False)},
    ]

    raw = _chat(
        messages
    )
    try:
        parsed, locally_repaired = _loads_json_tolerant(raw)
        if locally_repaired:
            raw += "\n\n--- locally repaired JSON ---\n" + locally_repaired
        return parsed, raw
    except (json.JSONDecodeError, ValueError) as first_error:
        options: dict[str, Any] = {}
        if "api.deepseek.com" in settings.llm_base_url.lower():
            options["thinking"] = {"type": "disabled"}
        repaired = _chat(
            [
                {
                    "role": "system",
                    "content": (
                        "只修复 JSON 语法，不要改变语义，不要增删字段，不要输出 Markdown。"
                        "确保字符串内部双引号已转义，对象字段和数组元素之间有逗号。"
                    ),
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "parse_error": str(first_error),
                            "invalid_json": raw,
                        },
                        ensure_ascii=False,
                    ),
                },
            ],
            options,
        )
        combined_raw = raw + "\n\n--- model syntax repair ---\n" + repaired
        try:
            parsed, locally_repaired = _loads_json_tolerant(repaired)
        except (json.JSONDecodeError, ValueError) as second_error:
            raise LLMResponseParseError(
                f"模型原始响应及格式修复响应均不是有效 JSON：{second_error}",
                combined_raw,
            ) from second_error
        if locally_repaired:
            combined_raw += "\n\n--- locally repaired JSON ---\n" + locally_repaired
        return parsed, combined_raw
