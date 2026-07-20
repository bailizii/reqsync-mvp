from __future__ import annotations

import copy
from typing import Any, Literal


try:
    from pydantic import BaseModel, ConfigDict, Field, ValidationError
except Exception:  # pragma: no cover - keeps the prototype runnable without extra installs.
    BaseModel = object  # type: ignore[assignment]
    Field = lambda default=None, **_: default  # type: ignore[assignment]
    ValidationError = Exception  # type: ignore[assignment]
    ConfigDict = dict  # type: ignore[assignment]


DIMENSIONS = [
    "business_goal",
    "user_roles",
    "business_process",
    "scope_boundary",
    "functional_requirement",
    "business_rule",
    "data_requirement",
    "system_interface",
    "security_audit",
    "non_functional",
    "compliance_risk",
    "acceptance_criteria",
]


DIMENSION_LABELS = {
    "business_goal": "业务背景与目标",
    "user_roles": "用户与角色",
    "business_process": "使用场景与业务流程",
    "scope_boundary": "范围与边界",
    "functional_requirement": "功能需求",
    "business_rule": "业务规则",
    "data_requirement": "数据需求",
    "system_interface": "系统与接口",
    "security_audit": "权限、安全与审计",
    "non_functional": "非功能需求",
    "compliance_risk": "合规与风险",
    "acceptance_criteria": "验收标准",
}


STATUS_LABELS = {
    "proposed": "候选方案",
    "confirmed": "已确认",
    "pending": "待确认",
    "changed": "已变更",
    "disputed": "有争议",
    "rejected": "已否定",
    "deprecated": "已失效",
}


IMPLEMENTATION_LABELS = {
    "llm_ai": "大模型 / AI",
    "rule_engine": "规则引擎",
    "structured_query": "结构化查询",
    "workflow_automation": "流程自动化",
    "traditional_system": "传统系统能力",
    "human_review": "人工复核",
    "hybrid": "混合实现",
}

VALID_STATUSES = set(STATUS_LABELS)
VALID_CHANGE_TYPES = {
    "new",
    "confirmed",
    "modified",
    "rejected",
    "conflict",
    "resolved",
    "unchanged",
}
VALID_IMPLEMENTATION_TYPES = set(IMPLEMENTATION_LABELS)


def _first_text(item: dict[str, Any], *keys: str, default: str = "") -> str:
    for key in keys:
        value = item.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    return default


def _normalize_dimension_coverage(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, list):
        rows = value
    elif isinstance(value, dict):
        rows = value.get("dimensions") or value.get("items") or []
        if not rows:
            covered = value.get("covered_dimensions") or []
            partial = value.get("partial_dimensions") or []
            reason = _first_text(value, "summary", "reason", "description")
            rows = [
                {"dimension": dimension, "score": 1, "reason": reason}
                for dimension in covered
            ]
            rows.extend(
                {"dimension": dimension, "score": 0.5, "reason": reason}
                for dimension in partial
            )
    else:
        rows = []

    label_to_dimension = {label: key for key, label in DIMENSION_LABELS.items()}
    normalized: list[dict[str, Any]] = []
    for row in rows:
        if isinstance(row, str):
            dimension = row
            score = 1
            reason = ""
        elif isinstance(row, dict):
            dimension = _first_text(row, "dimension", "name", "key")
            score = row.get("score", row.get("coverage", 0))
            reason = _first_text(row, "reason", "description", "summary")
        else:
            continue
        dimension = label_to_dimension.get(dimension, dimension)
        if dimension not in DIMENSIONS:
            continue
        try:
            numeric_score = float(score)
        except (TypeError, ValueError):
            numeric_score = 0
        normalized.append(
            {
                "dimension": dimension,
                "score": max(0, min(1, numeric_score)),
                "reason": reason,
            }
        )
    return normalized


def normalize_analysis_result(payload: dict[str, Any]) -> dict[str, Any]:
    """Normalize common OpenAI-compatible model field aliases without another call."""
    result = copy.deepcopy(payload)

    status_aliases = {
        "planned": "proposed",
        "plan": "proposed",
        "open": "pending",
        "todo": "pending",
        "approved": "confirmed",
        "accepted": "confirmed",
        "complete": "confirmed",
        "completed": "confirmed",
        "cancelled": "rejected",
        "canceled": "rejected",
    }
    for requirement in result.get("requirements", []) or []:
        status = str(requirement.get("status") or "proposed").lower()
        requirement["status"] = status_aliases.get(
            status,
            status if status in VALID_STATUSES else "pending",
        )
        confidence = str(requirement.get("confidence") or "medium").lower()
        requirement["confidence"] = (
            confidence if confidence in {"low", "medium", "high"} else "medium"
        )

    for decision in result.get("decisions", []) or []:
        decision["title"] = _first_text(
            decision,
            "title",
            "decision",
            "summary",
            "description",
            "content",
            "decision_id",
        )
        decision["content"] = _first_text(
            decision,
            "content",
            "description",
            "decision",
            "summary",
            "title",
        )

    change_aliases = {
        "added": "new",
        "updated": "modified",
        "changed": "modified",
        "removed": "rejected",
        "deleted": "rejected",
        "solved": "resolved",
        "same": "unchanged",
    }
    for change in result.get("changes", []) or []:
        change_type = str(
            change.get("type") or change.get("change_type") or "new"
        ).lower()
        change["type"] = change_aliases.get(
            change_type,
            change_type if change_type in VALID_CHANGE_TYPES else "new",
        )
        change["baseline_requirement_id"] = str(
            change.get("baseline_requirement_id") or ""
        )
        change["current_content"] = _first_text(
            change,
            "current_content",
            "description",
            "content",
            "summary",
        )
        change["previous_content"] = _first_text(
            change,
            "previous_content",
            "before",
            "old_content",
        )
        change["reason"] = _first_text(
            change,
            "reason",
            "rationale",
            "description",
        )

    severity_aliases = {
        "critical": "high",
        "severe": "high",
        "moderate": "medium",
        "minor": "low",
    }
    for risk in result.get("risks", []) or []:
        risk["title"] = _first_text(
            risk,
            "title",
            "risk",
            "summary",
            "description",
            "risk_id",
        )
        risk["description"] = _first_text(
            risk,
            "description",
            "content",
            "risk",
            "title",
        )
        severity = str(risk.get("severity") or "medium").lower()
        risk["severity"] = severity_aliases.get(
            severity,
            severity if severity in {"low", "medium", "high"} else "medium",
        )
        risk["suggestion"] = _first_text(
            risk,
            "suggestion",
            "mitigation",
            "recommendation",
        )

    for action in result.get("action_items", []) or []:
        action["content"] = _first_text(
            action,
            "content",
            "item",
            "task",
            "action",
            "description",
        )
        action["owner"] = _first_text(
            action,
            "owner",
            "assigned_to",
            "assignee",
            "responsible",
            default="待补充",
        )
        action["due_date"] = _first_text(
            action,
            "due_date",
            "deadline",
            "due",
            default="待补充",
        )

    implementation_aliases = {
        "ai": "llm_ai",
        "llm": "llm_ai",
        "rules": "rule_engine",
        "rule": "rule_engine",
        "query": "structured_query",
        "workflow": "workflow_automation",
        "system": "traditional_system",
        "manual": "human_review",
        "human": "human_review",
        "mixed": "hybrid",
    }
    for recommendation in result.get("implementation_recommendations", []) or []:
        rec_type = str(
            recommendation.get("recommended_type") or "traditional_system"
        ).lower()
        recommendation["recommended_type"] = implementation_aliases.get(
            rec_type,
            rec_type
            if rec_type in VALID_IMPLEMENTATION_TYPES
            else "traditional_system",
        )

    result["dimension_coverage"] = _normalize_dimension_coverage(
        result.get("dimension_coverage")
    )
    return result


if BaseModel is object:

    def validate_analysis_result(payload: dict[str, Any]) -> dict[str, Any]:
        payload = normalize_analysis_result(payload)
        required = [
            "meeting_overview",
            "requirements",
            "decisions",
            "changes",
            "open_questions",
            "risks",
            "action_items",
            "implementation_recommendations",
            "dimension_coverage",
        ]
        missing = [key for key in required if key not in payload]
        if missing:
            raise ValueError(f"分析结果缺少字段: {', '.join(missing)}")
        return payload

else:

    class Evidence(BaseModel):
        model_config = ConfigDict(extra="allow")

        speaker: str = ""
        timestamp: str = ""
        quote: str = ""
        paragraph_no: int | None = None
        context_before: str = ""
        context_after: str = ""


    class MeetingOverview(BaseModel):
        model_config = ConfigDict(extra="allow")

        purpose: str = ""
        summary: str = ""
        main_topics: list[str] = Field(default_factory=list)
        progress: list[str] = Field(default_factory=list)


    class RequirementFact(BaseModel):
        model_config = ConfigDict(extra="allow")

        temp_id: str = ""
        category: str
        title: str
        description: str = ""
        status: Literal[
            "proposed",
            "confirmed",
            "pending",
            "changed",
            "disputed",
            "rejected",
            "deprecated",
        ] = "proposed"
        confidence: Literal["low", "medium", "high"] = "medium"
        is_ai_inference: bool = False
        evidence: list[Evidence] = Field(default_factory=list)


    class Decision(BaseModel):
        model_config = ConfigDict(extra="allow")

        title: str
        content: str = ""
        evidence: list[Evidence] = Field(default_factory=list)


    class Change(BaseModel):
        model_config = ConfigDict(extra="allow")

        type: Literal[
            "new",
            "confirmed",
            "modified",
            "rejected",
            "conflict",
            "resolved",
            "unchanged",
        ]
        baseline_requirement_id: str = ""
        previous_content: str = ""
        current_content: str = ""
        reason: str = ""
        evidence: list[Evidence] = Field(default_factory=list)
        update_suggestion: str = ""


    class OpenQuestion(BaseModel):
        model_config = ConfigDict(extra="allow")

        question: str
        reason: str = ""
        target_role: str = ""
        priority: Literal["low", "medium", "high"] = "medium"
        evidence: list[Evidence] = Field(default_factory=list)


    class Risk(BaseModel):
        model_config = ConfigDict(extra="allow")

        type: str = "implementation"
        title: str
        description: str = ""
        severity: Literal["low", "medium", "high"] = "medium"
        suggestion: str = ""
        evidence: list[Evidence] = Field(default_factory=list)


    class ActionItem(BaseModel):
        model_config = ConfigDict(extra="allow")

        content: str
        owner: str = "待补充"
        due_date: str = "待补充"
        deliverable: str = ""
        dependencies: list[str] = Field(default_factory=list)
        evidence: list[Evidence] = Field(default_factory=list)


    class ImplementationRecommendation(BaseModel):
        model_config = ConfigDict(extra="allow")

        requirement_temp_id: str = ""
        requirement_title: str = ""
        recommended_type: Literal[
            "llm_ai",
            "rule_engine",
            "structured_query",
            "workflow_automation",
            "traditional_system",
            "human_review",
            "hybrid",
        ] = "traditional_system"
        reason: str = ""
        not_recommended: str = ""
        risks: list[str] = Field(default_factory=list)
        architecture_suggestion: str = ""


    class DimensionCoverage(BaseModel):
        model_config = ConfigDict(extra="allow")

        dimension: str
        score: float = 0
        reason: str = ""


    class AnalysisResult(BaseModel):
        model_config = ConfigDict(extra="allow")

        meeting_overview: MeetingOverview
        requirements: list[RequirementFact] = Field(default_factory=list)
        decisions: list[Decision] = Field(default_factory=list)
        changes: list[Change] = Field(default_factory=list)
        open_questions: list[OpenQuestion] = Field(default_factory=list)
        risks: list[Risk] = Field(default_factory=list)
        action_items: list[ActionItem] = Field(default_factory=list)
        implementation_recommendations: list[ImplementationRecommendation] = Field(
            default_factory=list
        )
        dimension_coverage: list[DimensionCoverage] = Field(default_factory=list)


    def validate_analysis_result(payload: dict[str, Any]) -> dict[str, Any]:
        normalized = normalize_analysis_result(payload)
        return AnalysisResult.model_validate(normalized).model_dump(mode="json")
