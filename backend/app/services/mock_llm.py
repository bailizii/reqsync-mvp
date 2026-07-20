from __future__ import annotations

from typing import Any

from backend.app.schemas.analysis_schema import DIMENSIONS
from backend.app.services.transcript_parser import evidence


def _coverage(scores: dict[str, tuple[float, str]]) -> list[dict[str, Any]]:
    rows = []
    for dimension in DIMENSIONS:
        score, reason = scores.get(dimension, (0, "本轮未形成明确讨论。"))
        rows.append({"dimension": dimension, "score": score, "reason": reason})
    return rows


def _first_round() -> dict[str, Any]:
    e_goal = evidence(
        "王敏（业务）",
        "00:01:12",
        "我们想先做一个基金推荐助手，客户经理输入客户要求，系统自动推荐合适产品。",
        1,
    )
    e_customer = evidence(
        "李强（科技）",
        "00:01:40",
        "推荐结果直接给客户看吗？还是给客户经理内部参考？",
        3,
    )
    e_data = evidence(
        "李强（科技）",
        "00:04:02",
        "产品数据从哪里来、更新频率、风险等级字段都要确认。",
        8,
    )
    e_ai = evidence(
        "李强（科技）",
        "00:05:30",
        "金额、期限、收益率这些确定条件不建议完全交给大模型，规则和查询更稳。",
        10,
    )
    e_action = evidence(
        "赵琳（项目）",
        "00:07:10",
        "下一轮请业务侧补充推荐场景、产品数据来源和风险控制要求。",
        14,
    )

    return {
        "meeting_overview": {
            "purpose": "围绕基金推荐助手进行首次业务科技需求澄清。",
            "summary": "业务侧提出希望建设基金推荐助手，科技侧重点追问使用对象、产品数据来源、风险匹配、推荐结果是否可对客展示，以及哪些环节应由规则或查询完成。本轮形成了初始方向，但关键边界仍需确认。",
            "main_topics": ["基金推荐场景", "使用对象", "数据来源", "风险匹配", "AI 与规则分工"],
            "progress": ["明确了初始业务目标", "识别出数据、合规和实现方式的关键缺口"],
        },
        "requirements": [
            {
                "temp_id": "REQ-001",
                "category": "business_goal",
                "title": "建设基金推荐助手",
                "description": "希望通过系统辅助客户经理根据客户要求推荐合适基金产品。",
                "status": "confirmed",
                "confidence": "high",
                "is_ai_inference": False,
                "evidence": [e_goal],
            },
            {
                "temp_id": "REQ-002",
                "category": "functional_requirement",
                "title": "基金推荐助手推荐能力",
                "description": "客户经理输入客户要求后，系统给出候选产品推荐；推荐逻辑和展示范围尚未明确。",
                "status": "proposed",
                "confidence": "medium",
                "is_ai_inference": False,
                "evidence": [e_goal, e_customer],
            },
            {
                "temp_id": "REQ-003",
                "category": "user_roles",
                "title": "使用对象待明确",
                "description": "会议尚未确认推荐结果是给客户经理内部参考，还是可以直接面向客户展示。",
                "status": "pending",
                "confidence": "high",
                "is_ai_inference": False,
                "evidence": [e_customer],
            },
            {
                "temp_id": "REQ-004",
                "category": "data_requirement",
                "title": "产品数据来源待确认",
                "description": "基金产品数据来源、字段范围、更新频率和数据责任方需要补充。",
                "status": "pending",
                "confidence": "high",
                "is_ai_inference": False,
                "evidence": [e_data],
            },
            {
                "temp_id": "REQ-005",
                "category": "business_rule",
                "title": "风险等级匹配规则待确认",
                "description": "需要确认客户风险等级与基金风险等级之间的确定性匹配规则。",
                "status": "pending",
                "confidence": "medium",
                "is_ai_inference": False,
                "evidence": [e_data],
            },
            {
                "temp_id": "REQ-006",
                "category": "compliance_risk",
                "title": "推荐结果对客展示存在合规风险",
                "description": "如推荐结果直接展示给客户，需要明确解释责任、适当性管理和人工确认机制。",
                "status": "pending",
                "confidence": "medium",
                "is_ai_inference": True,
                "evidence": [e_customer],
            },
        ],
        "decisions": [
            {
                "title": "先围绕基金推荐助手进行需求澄清",
                "content": "本轮只确认继续推进基金推荐助手方向，未确认最终推荐逻辑或投产范围。",
                "evidence": [e_goal],
            }
        ],
        "changes": [
            {
                "type": "new",
                "baseline_requirement_id": "",
                "previous_content": "",
                "current_content": "新增基金推荐助手初始业务目标和候选推荐能力。",
                "reason": "第一轮会议形成初始需求基线。",
                "evidence": [e_goal],
                "update_suggestion": "生成 V1 基线，相关边界保留为待确认。",
            }
        ],
        "open_questions": [
            {
                "question": "推荐助手的使用对象是否仅限客户经理？",
                "reason": "决定页面权限、结果展示方式和合规责任。",
                "target_role": "业务负责人 / 合规",
                "priority": "high",
                "evidence": [e_customer],
            },
            {
                "question": "产品数据来源、字段范围和更新频率是什么？",
                "reason": "决定查询能力、数据质量校验和上线依赖。",
                "target_role": "产品数据负责人",
                "priority": "high",
                "evidence": [e_data],
            },
            {
                "question": "客户风险等级与产品风险等级如何匹配？",
                "reason": "适当性规则必须是确定性约束，不能依赖模型自由判断。",
                "target_role": "业务负责人 / 风控",
                "priority": "high",
                "evidence": [e_data],
            },
            {
                "question": "推荐结果是否允许直接给客户查看？",
                "reason": "影响合规审核、解释责任和人工确认流程。",
                "target_role": "业务负责人 / 合规",
                "priority": "high",
                "evidence": [e_customer],
            },
        ],
        "risks": [
            {
                "type": "compliance",
                "title": "对客推荐边界未明确",
                "description": "若系统推荐直接面向客户，可能涉及适当性、解释责任和误导销售风险。",
                "severity": "high",
                "suggestion": "下一轮明确仅内部参考或补充人工确认机制。",
                "evidence": [e_customer],
            },
            {
                "type": "data",
                "title": "产品数据来源不清晰",
                "description": "数据来源、更新频率、字段质量未明确会影响推荐准确性。",
                "severity": "high",
                "suggestion": "确认统一产品库及必要字段。",
                "evidence": [e_data],
            },
            {
                "type": "implementation",
                "title": "可能过度依赖大模型",
                "description": "确定性筛选条件如果完全交给大模型，稳定性和可审计性不足。",
                "severity": "medium",
                "suggestion": "将金额、期限、收益率、风险等级等条件交给规则或结构化查询。",
                "evidence": [e_ai],
            },
        ],
        "action_items": [
            {
                "content": "补充推荐场景、产品数据来源和风险控制要求",
                "owner": "待补充",
                "due_date": "待补充",
                "deliverable": "下一轮需求澄清材料",
                "dependencies": ["业务场景说明", "产品库字段说明", "风险匹配规则"],
                "evidence": [e_action],
            }
        ],
        "implementation_recommendations": [
            {
                "requirement_temp_id": "REQ-002",
                "requirement_title": "基金推荐助手推荐能力",
                "recommended_type": "hybrid",
                "reason": "自然语言意图理解可使用大模型，但金额、期限、收益率和风险等级应由查询与规则处理。",
                "not_recommended": "不建议让大模型直接自由生成最终推荐结果。",
                "risks": ["模型幻觉", "适当性规则不可审计", "产品数据过期"],
                "architecture_suggestion": "LLM 抽取客户条件 -> 结构化查询筛选产品 -> 规则引擎校验风险等级 -> 客户经理人工确认。",
            },
            {
                "requirement_temp_id": "REQ-005",
                "requirement_title": "风险等级匹配规则待确认",
                "recommended_type": "rule_engine",
                "reason": "风险等级匹配属于确定性合规规则，应可解释、可回溯。",
                "not_recommended": "不建议由大模型判断客户是否适配某只基金。",
                "risks": ["合规不可解释", "规则漂移"],
                "architecture_suggestion": "维护风险等级矩阵，由规则引擎拦截不匹配产品。",
            },
        ],
        "dimension_coverage": _coverage(
            {
                "business_goal": (1, "已明确要建设基金推荐助手。"),
                "user_roles": (0.5, "提到客户经理和客户，但使用边界待确认。"),
                "business_process": (0.5, "有输入客户要求的场景，完整流程未明确。"),
                "scope_boundary": (0.5, "直接对客或内部参考尚未确认。"),
                "functional_requirement": (0.5, "推荐能力被提出，但规则和输出未细化。"),
                "business_rule": (0.5, "风险匹配被提出，具体规则未明确。"),
                "data_requirement": (0.5, "提到产品数据，但来源和更新频率未确认。"),
                "compliance_risk": (0.5, "识别出对客展示和适当性风险。"),
            }
        ),
    }


def _second_round(baseline: dict[str, Any] | None) -> dict[str, Any]:
    def baseline_id(title_keyword: str) -> str:
        for item in (baseline or {}).get("requirements", []):
            if title_keyword in item.get("title", "") or title_keyword in item.get("description", ""):
                return str(item.get("id", ""))
        return ""

    e_internal = evidence(
        "王敏（业务）",
        "00:00:46",
        "这个工具本期只给客户经理内部参考，不直接展示给客户。",
        2,
    )
    e_data = evidence(
        "王敏（业务）",
        "00:02:15",
        "产品数据先接统一产品库，至少要有产品名称、风险等级、起购金额、期限、目标收益率和是否跨月。",
        5,
    )
    e_query = evidence(
        "陈浩（科技）",
        "00:03:20",
        "金额、目标收益率、是否跨月这些条件用结构化查询筛，风险等级用规则校验。",
        7,
    )
    e_llm = evidence(
        "陈浩（科技）",
        "00:04:12",
        "大模型主要负责理解客户经理输入的自然语言条件，以及生成给客户经理看的推荐解释草稿。",
        9,
    )
    e_review = evidence(
        "刘洋（合规）",
        "00:05:28",
        "对外沟通前必须由客户经理确认，系统不能自动替客户经理发推荐结论。",
        11,
    )
    e_update = evidence(
        "王敏（业务）",
        "00:06:45",
        "产品库的更新频率和字段责任人我还要再找产品团队确认。",
        14,
    )

    return {
        "meeting_overview": {
            "purpose": "对第一轮未决边界进行确认，并明确推荐助手的实现分工。",
            "summary": "第二轮确认系统本期仅供客户经理内部参考，产品数据来自统一产品库，筛选条件由结构化查询完成，风险等级由规则校验，大模型负责自然语言条件理解和解释草稿，推荐结果对外使用前必须经客户经理确认。产品库更新频率和字段责任人仍待确认。",
            "main_topics": ["内部使用边界", "统一产品库", "结构化筛选", "风险等级规则", "人工确认"],
            "progress": ["解决对客展示边界", "明确 AI / 查询 / 规则 / 人工分工", "补充关键数据字段"],
        },
        "requirements": [
            {
                "temp_id": "REQ-101",
                "category": "user_roles",
                "title": "使用对象：客户经理",
                "description": "本期推荐助手仅供客户经理内部参考，不直接向客户展示。",
                "status": "confirmed",
                "confidence": "high",
                "is_ai_inference": False,
                "evidence": [e_internal],
            },
            {
                "temp_id": "REQ-102",
                "category": "functional_requirement",
                "title": "基金推荐助手推荐能力",
                "description": "客户经理输入自然语言需求后，系统抽取条件并通过结构化查询和规则筛选候选基金，再生成解释草稿供客户经理确认。",
                "status": "changed",
                "confidence": "high",
                "is_ai_inference": False,
                "evidence": [e_query, e_llm, e_review],
            },
            {
                "temp_id": "REQ-103",
                "category": "data_requirement",
                "title": "统一产品库作为产品数据来源",
                "description": "产品数据先接统一产品库，字段至少包括产品名称、风险等级、起购金额、期限、目标收益率和是否跨月。",
                "status": "confirmed",
                "confidence": "high",
                "is_ai_inference": False,
                "evidence": [e_data],
            },
            {
                "temp_id": "REQ-104",
                "category": "business_rule",
                "title": "风险等级必须确定性校验",
                "description": "客户风险等级与产品风险等级匹配必须使用确定性规则校验，不允许由大模型自由判断。",
                "status": "confirmed",
                "confidence": "high",
                "is_ai_inference": False,
                "evidence": [e_query],
            },
            {
                "temp_id": "REQ-105",
                "category": "compliance_risk",
                "title": "推荐结果必须人工确认后对外使用",
                "description": "系统不能自动替客户经理发送推荐结论，对外沟通前必须由客户经理确认。",
                "status": "confirmed",
                "confidence": "high",
                "is_ai_inference": False,
                "evidence": [e_review],
            },
            {
                "temp_id": "REQ-106",
                "category": "data_requirement",
                "title": "产品库更新频率和责任人待确认",
                "description": "产品库更新频率、字段维护责任人仍需产品团队确认。",
                "status": "pending",
                "confidence": "high",
                "is_ai_inference": False,
                "evidence": [e_update],
            },
        ],
        "decisions": [
            {
                "title": "本期仅供客户经理内部参考",
                "content": "推荐助手不直接向客户展示推荐结果。",
                "evidence": [e_internal],
            },
            {
                "title": "采用 AI + 查询 + 规则 + 人工确认组合方案",
                "content": "大模型负责自然语言理解和解释草稿，结构化查询负责筛选，规则负责风险校验，客户经理负责对外确认。",
                "evidence": [e_query, e_llm, e_review],
            },
        ],
        "changes": [
            {
                "type": "confirmed",
                "baseline_requirement_id": baseline_id("使用对象"),
                "previous_content": "使用对象待明确，推荐结果是否给客户经理内部参考尚未确认。",
                "current_content": "本期仅供客户经理内部参考，不直接展示给客户。",
                "reason": "业务侧在第二轮明确使用边界。",
                "evidence": [e_internal],
                "update_suggestion": "将使用对象状态更新为已确认。",
            },
            {
                "type": "modified",
                "baseline_requirement_id": baseline_id("基金推荐助手推荐能力"),
                "previous_content": "客户经理输入客户要求，系统自动推荐合适产品。",
                "current_content": "系统抽取自然语言条件后，由结构化查询和规则筛选候选基金，并生成解释草稿供客户经理确认。",
                "reason": "科技侧明确确定性条件不由大模型自由生成，合规要求人工确认。",
                "evidence": [e_query, e_llm, e_review],
                "update_suggestion": "将推荐能力改为混合实现方案，避免表述为全自动推荐。",
            },
            {
                "type": "confirmed",
                "baseline_requirement_id": baseline_id("产品数据"),
                "previous_content": "产品数据来源、字段范围和更新频率待确认。",
                "current_content": "产品数据先接统一产品库，关键字段已初步明确。",
                "reason": "业务侧补充统一产品库和字段范围。",
                "evidence": [e_data],
                "update_suggestion": "数据来源状态更新为已确认，更新频率仍保留待确认问题。",
            },
            {
                "type": "resolved",
                "baseline_requirement_id": "",
                "previous_content": "推荐结果是否允许直接给客户查看待确认。",
                "current_content": "系统不直接对客展示；对外沟通前必须由客户经理确认。",
                "reason": "业务与合规均明确了对客边界和人工确认要求。",
                "evidence": [e_internal, e_review],
                "update_suggestion": "关闭对客展示边界问题，新增人工确认要求。",
            },
            {
                "type": "new",
                "baseline_requirement_id": "",
                "previous_content": "",
                "current_content": "产品库更新频率和字段责任人仍需确认。",
                "reason": "第二轮新增产品团队依赖。",
                "evidence": [e_update],
                "update_suggestion": "新增待确认问题和待办。",
            },
        ],
        "open_questions": [
            {
                "question": "统一产品库的更新频率和字段责任人是谁？",
                "reason": "影响推荐结果时效性、数据质量和后续运维责任。",
                "target_role": "产品数据负责人",
                "priority": "high",
                "evidence": [e_update],
            }
        ],
        "risks": [
            {
                "type": "data",
                "title": "产品库更新频率未定",
                "description": "如果产品数据不及时更新，推荐结果可能引用过期产品信息。",
                "severity": "medium",
                "suggestion": "确认更新 SLA 和字段责任人。",
                "evidence": [e_update],
            },
            {
                "type": "compliance",
                "title": "推荐解释仍需人工复核",
                "description": "大模型生成的解释草稿可能存在表述不准确或过度承诺。",
                "severity": "medium",
                "suggestion": "对外沟通前由客户经理确认，并保留操作留痕。",
                "evidence": [e_llm, e_review],
            },
        ],
        "action_items": [
            {
                "content": "确认统一产品库更新频率和字段责任人",
                "owner": "待补充",
                "due_date": "待补充",
                "deliverable": "产品库字段与更新 SLA 说明",
                "dependencies": ["产品团队确认"],
                "evidence": [e_update],
            },
            {
                "content": "输出风险等级匹配规则矩阵",
                "owner": "业务负责人 / 风控",
                "due_date": "待补充",
                "deliverable": "风险等级匹配规则表",
                "dependencies": ["客户风险等级定义", "基金产品风险等级字段"],
                "evidence": [e_query],
            },
        ],
        "implementation_recommendations": [
            {
                "requirement_temp_id": "REQ-102",
                "requirement_title": "基金推荐助手推荐能力",
                "recommended_type": "hybrid",
                "reason": "该能力同时包含自然语言理解、结构化筛选、规则校验和人工确认。",
                "not_recommended": "不建议端到端由大模型直接决定推荐清单并对客输出。",
                "risks": ["模型幻觉", "数据过期", "合规解释责任"],
                "architecture_suggestion": "LLM 条件抽取和解释草稿 + SQL/检索筛选 + 规则引擎风险校验 + 客户经理确认。",
            },
            {
                "requirement_temp_id": "REQ-103",
                "requirement_title": "统一产品库作为产品数据来源",
                "recommended_type": "structured_query",
                "reason": "产品名称、风险等级、金额、期限、收益率、是否跨月均是结构化字段。",
                "not_recommended": "不建议让大模型记忆或生成产品库事实。",
                "risks": ["数据更新滞后", "字段缺失"],
                "architecture_suggestion": "建立产品库查询接口，返回可审计的候选产品集合。",
            },
            {
                "requirement_temp_id": "REQ-104",
                "requirement_title": "风险等级必须确定性校验",
                "recommended_type": "rule_engine",
                "reason": "风险适配是确定性合规规则，必须可解释、可回放。",
                "not_recommended": "不建议用大模型自由判断风险适配。",
                "risks": ["合规不可审计"],
                "architecture_suggestion": "维护风险等级矩阵，查询后执行规则拦截。",
            },
            {
                "requirement_temp_id": "REQ-105",
                "requirement_title": "推荐结果必须人工确认后对外使用",
                "recommended_type": "human_review",
                "reason": "对外推荐涉及适当性和销售责任，应由客户经理承担最终确认。",
                "not_recommended": "不建议系统自动发送最终推荐结论。",
                "risks": ["责任边界不清", "误导销售"],
                "architecture_suggestion": "增加确认按钮和操作留痕，导出对客话术前校验确认状态。",
            },
        ],
        "dimension_coverage": _coverage(
            {
                "business_goal": (1, "业务目标延续第一轮且更清晰。"),
                "user_roles": (1, "确认仅客户经理内部使用。"),
                "business_process": (1, "明确输入、筛选、解释、人工确认流程。"),
                "scope_boundary": (1, "确认不直接对客展示。"),
                "functional_requirement": (1, "推荐能力拆分为抽取、查询、校验、解释。"),
                "business_rule": (1, "风险等级使用确定性规则。"),
                "data_requirement": (0.5, "数据来源和字段明确，更新频率待确认。"),
                "system_interface": (0.5, "提到统一产品库，但接口方式未细化。"),
                "security_audit": (0.5, "人工确认已明确，操作留痕未细化。"),
                "non_functional": (0.5, "尚未明确性能和稳定性指标。"),
                "compliance_risk": (1, "对客边界和人工确认已明确。"),
                "acceptance_criteria": (0.5, "关键规则明确，验收指标仍需定义。"),
            }
        ),
    }


def _generic(meeting_no: int, text: str) -> dict[str, Any]:
    snippet = text.strip().replace("\n", " ")[:160] or "当前会议未提供足够文字。"
    ev = evidence("", "", snippet, 1)
    return {
        "meeting_overview": {
            "purpose": "根据上传文字形成需求分析草稿。",
            "summary": f"Mock 模式已读取第 {meeting_no} 轮会议文字。由于不是内置演示文本，系统仅生成保守的结构化草稿，供人工补充确认。",
            "main_topics": ["需求澄清", "待人工确认"],
            "progress": ["已生成可编辑草稿"],
        },
        "requirements": [
            {
                "temp_id": "REQ-GEN-001",
                "category": "business_goal",
                "title": "会议中提出的业务需求",
                "description": snippet,
                "status": "pending",
                "confidence": "low",
                "is_ai_inference": False,
                "evidence": [ev],
            }
        ],
        "decisions": [],
        "changes": [
            {
                "type": "new" if meeting_no == 1 else "unchanged",
                "baseline_requirement_id": "",
                "previous_content": "",
                "current_content": snippet,
                "reason": "Mock 模式对非演示文本仅做保守提取。",
                "evidence": [ev],
                "update_suggestion": "建议人工编辑后再确认基线。",
            }
        ],
        "open_questions": [
            {
                "question": "本轮需求的范围、规则、数据来源和验收标准分别是什么？",
                "reason": "Mock 模式无法可靠判断，需要人工补充。",
                "target_role": "业务负责人 / 科技负责人",
                "priority": "high",
                "evidence": [ev],
            }
        ],
        "risks": [
            {
                "type": "quality",
                "title": "非演示文本需要人工复核",
                "description": "当前为 Mock 草稿，不应直接视为会议结论。",
                "severity": "medium",
                "suggestion": "请编辑草稿并补充证据后再确认。",
                "evidence": [ev],
            }
        ],
        "action_items": [
            {
                "content": "补充关键需求信息并确认草稿",
                "owner": "待补充",
                "due_date": "待补充",
                "deliverable": "人工确认后的需求基线",
                "dependencies": [],
                "evidence": [ev],
            }
        ],
        "implementation_recommendations": [
            {
                "requirement_temp_id": "REQ-GEN-001",
                "requirement_title": "会议中提出的业务需求",
                "recommended_type": "hybrid",
                "reason": "信息不足，暂按混合实现保守处理。",
                "not_recommended": "不建议在需求未澄清前默认全部使用大模型。",
                "risks": ["需求边界不清"],
                "architecture_suggestion": "先补齐规则、数据和人工审核边界，再拆分 AI 与非 AI 能力。",
            }
        ],
        "dimension_coverage": _coverage({"business_goal": (0.5, "会议文字中可能包含业务目标，但仍需人工确认。")}),
    }


def analyze_mock(meeting: dict[str, Any], baseline: dict[str, Any] | None) -> dict[str, Any]:
    text = meeting.get("normalized_text") or meeting.get("raw_text") or ""
    title = meeting.get("title", "")
    meeting_no = int(meeting.get("meeting_no") or 1)
    demo_hint = "基金" in text or "基金" in title
    if meeting_no == 1 and demo_hint:
        return _first_round()
    if meeting_no >= 2 and demo_hint:
        return _second_round(baseline)
    return _generic(meeting_no, text)
