from __future__ import annotations

from backend.app.core.database import connect, json_dumps, now_iso
from backend.app.services.intelligence_service import (
    sync_project_intelligence_with_connection,
)
from backend.app.services.transcript_parser import parse_transcript


DEMO_MEETING_1 = """[00:01:12] 王敏（业务）：我们想先做一个基金推荐助手，客户经理输入客户要求，系统自动推荐合适产品。
[00:01:40] 李强（科技）：推荐结果直接给客户看吗？还是给客户经理内部参考？
[00:02:12] 王敏（业务）：这个还没完全定，我们先看看能不能把推荐这件事做起来。
[00:03:05] 李强（科技）：如果涉及客户风险等级、产品风险等级，就需要明确适当性规则。
[00:04:02] 李强（科技）：产品数据从哪里来、更新频率、风险等级字段都要确认。
[00:05:30] 李强（科技）：金额、期限、收益率这些确定条件不建议完全交给大模型，规则和查询更稳。
[00:06:20] 王敏（业务）：业务上主要想减少客户经理找产品的时间。
[00:07:10] 赵琳（项目）：下一轮请业务侧补充推荐场景、产品数据来源和风险控制要求。
"""


DEMO_MEETING_2 = """[00:00:46] 王敏（业务）：这个工具本期只给客户经理内部参考，不直接展示给客户。
[00:01:30] 刘洋（合规）：如果只是内部参考，合规压力会小一些，但对外沟通前还要客户经理确认。
[00:02:15] 王敏（业务）：产品数据先接统一产品库，至少要有产品名称、风险等级、起购金额、期限、目标收益率和是否跨月。
[00:03:20] 陈浩（科技）：金额、目标收益率、是否跨月这些条件用结构化查询筛，风险等级用规则校验。
[00:04:12] 陈浩（科技）：大模型主要负责理解客户经理输入的自然语言条件，以及生成给客户经理看的推荐解释草稿。
[00:05:28] 刘洋（合规）：对外沟通前必须由客户经理确认，系统不能自动替客户经理发推荐结论。
[00:06:45] 王敏（业务）：产品库的更新频率和字段责任人我还要再找产品团队确认。
"""


def seed_demo_if_empty() -> None:
    with connect() as conn:
        count = conn.execute("SELECT COUNT(*) AS c FROM projects").fetchone()["c"]
    if count == 0:
        reset_demo()


def reset_demo() -> dict[str, int]:
    now = now_iso()
    with connect() as conn:
        conn.execute("DELETE FROM projects WHERE is_demo = 1")
        cur = conn.execute(
            """
            INSERT INTO projects
            (name, description, business_owner, tech_owner, status, is_demo, created_at, updated_at)
            VALUES (?, ?, ?, ?, 'active', 1, ?, ?)
            """,
            (
                "基金推荐助手",
                "围绕客户经理基金推荐场景，沉淀多轮业务科技需求共识。",
                "王敏",
                "李强",
                now,
                now,
            ),
        )
        project_id = int(cur.lastrowid)
        for idx, text in enumerate([DEMO_MEETING_1, DEMO_MEETING_2], start=1):
            parsed = parse_transcript(text)
            mapping = {
                speaker: {
                    "display_name": speaker,
                    "role": "业务" if "王敏" in speaker else "科技" if "李强" in speaker or "陈浩" in speaker else "管理" if "赵琳" in speaker else "其他",
                    "department": "",
                }
                for speaker in parsed["speakers"]
            }
            conn.execute(
                """
                INSERT INTO meetings
                (project_id, title, meeting_no, meeting_date, raw_text, normalized_text,
                 speaker_mapping_json, analysis_status, baseline_updated, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 'not_started', 0, ?)
                """,
                (
                    project_id,
                    f"基金推荐助手第{idx}轮需求沟通",
                    idx,
                    f"2026-06-{10 + idx:02d}",
                    text,
                    parsed["normalized_text"],
                    json_dumps(mapping),
                    now,
                ),
            )
        sync_project_intelligence_with_connection(conn, project_id)
    return {"project_id": project_id}
