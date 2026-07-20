from __future__ import annotations

import hashlib
import re
from collections import Counter, defaultdict
from typing import Any

from backend.app.core.database import (
    connect,
    json_dumps,
    json_loads,
    now_iso,
    row_to_dict,
    rows_to_dicts,
)
from backend.app.services.transcript_parser import parse_transcript


RELATION_LABELS = {
    "contains": "包含",
    "has_round": "包含沟通轮次",
    "produced_baseline": "形成基线",
    "has_version": "形成需求版本",
    "included_in": "进入基线",
    "introduced": "首次提出",
    "confirmed": "确认",
    "modified": "修改",
    "rejected": "否定",
    "conflict": "产生冲突",
    "resolved": "解决",
    "unchanged": "延续",
    "carried_forward": "沿用",
    "supported_by": "证据支持",
    "records_change": "记录变更",
    "affects": "影响",
    "records_decision": "记录决策",
    "records_risk": "记录风险",
    "records_question": "记录待决策事项",
    "records_action": "记录行动",
    "realized_by": "由其实现",
    "uses": "使用",
    "supports_process": "支撑流程",
    "scoped_by": "受范围约束",
    "depends_on": "依赖",
    "integrates_with": "系统衔接",
    "constrained_by": "受规则约束",
    "secured_by": "受安全约束",
    "quality_constrained_by": "受质量约束",
    "governed_by": "受合规约束",
    "validated_by": "由其验收",
    "related_to": "关联",
    "threatens": "带来风险",
    "blocks": "阻塞",
    "advances": "推进",
    "decision_supports": "决策支持",
}

CHANGE_LABELS = {
    "new": "新增",
    "confirmed": "确认",
    "modified": "修改",
    "rejected": "否定",
    "conflict": "冲突",
    "resolved": "已解决",
    "unchanged": "未变化",
}


def _version_number(version: str) -> int:
    match = re.match(r"V(\d+)", version or "")
    return int(match.group(1)) if match else 0


def _short(text: str, limit: int = 72) -> str:
    normalized = re.sub(r"\s+", " ", text or "").strip()
    if len(normalized) <= limit:
        return normalized
    return normalized[: limit - 1] + "…"


def index_meeting_evidence(conn, meeting: dict[str, Any]) -> int:
    """Build stable, source-addressable evidence chunks for one communication round."""
    parsed = parse_transcript(meeting.get("normalized_text") or meeting.get("raw_text") or "")
    segments = parsed["segments"]
    now = now_iso()
    for index, segment in enumerate(segments):
        content = segment.get("text", "").strip()
        paragraph_no = int(segment.get("paragraph_no") or index + 1)
        content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
        chunk_key = f"meeting:{meeting['id']}:paragraph:{paragraph_no}"
        context_before = segments[index - 1].get("text", "") if index else ""
        context_after = segments[index + 1].get("text", "") if index + 1 < len(segments) else ""
        metadata = {
            "meeting_title": meeting.get("title", ""),
            "meeting_no": meeting.get("meeting_no"),
            "meeting_date": meeting.get("meeting_date", ""),
            "source_kind": "communication_transcript",
        }
        conn.execute(
            """
            INSERT INTO semantic_evidence_chunks
            (project_id, meeting_id, chunk_key, paragraph_no, speaker, timestamp,
             content, content_hash, context_before, context_after, metadata_json,
             embedding_status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'not_indexed', ?, ?)
            ON CONFLICT(meeting_id, paragraph_no) DO UPDATE SET
              chunk_key = excluded.chunk_key,
              speaker = excluded.speaker,
              timestamp = excluded.timestamp,
              content = excluded.content,
              context_before = excluded.context_before,
              context_after = excluded.context_after,
              metadata_json = excluded.metadata_json,
              embedding_json = CASE
                WHEN semantic_evidence_chunks.content_hash <> excluded.content_hash THEN NULL
                ELSE semantic_evidence_chunks.embedding_json
              END,
              embedding_status = CASE
                WHEN semantic_evidence_chunks.content_hash <> excluded.content_hash THEN 'stale'
                ELSE semantic_evidence_chunks.embedding_status
              END,
              content_hash = excluded.content_hash,
              updated_at = excluded.updated_at
            """,
            (
                meeting["project_id"],
                meeting["id"],
                chunk_key,
                paragraph_no,
                segment.get("speaker", ""),
                segment.get("timestamp", ""),
                content,
                content_hash,
                context_before,
                context_after,
                json_dumps(metadata),
                now,
                now,
            ),
        )
    return len(segments)


def _upsert_node(
    conn,
    project_id: int,
    entity_key: str,
    node_type: str,
    label: str,
    *,
    summary: str = "",
    status: str = "confirmed",
    source_type: str = "",
    source_id: str = "",
    baseline_version: str = "",
    valid_from_version: str = "",
    valid_to_version: str = "",
    properties: dict[str, Any] | None = None,
) -> int:
    now = now_iso()
    conn.execute(
        """
        INSERT INTO knowledge_nodes
        (project_id, entity_key, node_type, label, summary, status, source_type,
         source_id, baseline_version, valid_from_version, valid_to_version,
         properties_json, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(project_id, entity_key) DO UPDATE SET
          node_type = excluded.node_type,
          label = excluded.label,
          summary = excluded.summary,
          status = excluded.status,
          source_type = excluded.source_type,
          source_id = excluded.source_id,
          baseline_version = excluded.baseline_version,
          valid_from_version = CASE
            WHEN knowledge_nodes.valid_from_version <> '' THEN knowledge_nodes.valid_from_version
            ELSE excluded.valid_from_version
          END,
          valid_to_version = excluded.valid_to_version,
          properties_json = excluded.properties_json,
          updated_at = excluded.updated_at
        """,
        (
            project_id,
            entity_key,
            node_type,
            label,
            summary,
            status,
            source_type,
            source_id,
            baseline_version,
            valid_from_version,
            valid_to_version,
            json_dumps(properties or {}),
            now,
            now,
        ),
    )
    row = conn.execute(
        "SELECT id FROM knowledge_nodes WHERE project_id = ? AND entity_key = ?",
        (project_id, entity_key),
    ).fetchone()
    if not row:
        raise RuntimeError("无法建立知识图谱节点")
    return int(row["id"])


def _upsert_edge(
    conn,
    project_id: int,
    edge_key: str,
    source_node_id: int,
    target_node_id: int,
    relation_type: str,
    *,
    baseline_version: str = "",
    source_meeting_id: int | None = None,
    evidence_chunk_ids: list[int] | None = None,
    properties: dict[str, Any] | None = None,
    status: str = "confirmed",
    confidence: str = "high",
) -> None:
    now = now_iso()
    conn.execute(
        """
        INSERT INTO knowledge_edges
        (project_id, edge_key, source_node_id, target_node_id, relation_type,
         label, status, confidence, baseline_version, source_meeting_id,
         evidence_chunk_ids_json, properties_json, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(project_id, edge_key) DO UPDATE SET
          source_node_id = excluded.source_node_id,
          target_node_id = excluded.target_node_id,
          relation_type = excluded.relation_type,
          label = excluded.label,
          status = excluded.status,
          confidence = excluded.confidence,
          baseline_version = excluded.baseline_version,
          source_meeting_id = excluded.source_meeting_id,
          evidence_chunk_ids_json = excluded.evidence_chunk_ids_json,
          properties_json = excluded.properties_json,
          updated_at = excluded.updated_at
        """,
        (
            project_id,
            edge_key,
            source_node_id,
            target_node_id,
            relation_type,
            RELATION_LABELS.get(relation_type, relation_type),
            status,
            confidence,
            baseline_version,
            source_meeting_id,
            json_dumps(evidence_chunk_ids or []),
            json_dumps(properties or {}),
            now,
            now,
        ),
    )


CATEGORY_RELATIONS = {
    "business_goal": ("peripheral", "realized_by", "业务目标由核心功能能力实现"),
    "user_roles": ("peripheral", "uses", "该角色是核心功能的主要使用者"),
    "business_process": ("capability", "supports_process", "核心功能支撑该业务流程"),
    "scope_boundary": ("capability", "scoped_by", "该范围边界约束核心功能"),
    "data_requirement": ("capability", "depends_on", "核心功能依赖该数据事实"),
    "system_interface": ("capability", "integrates_with", "核心功能需要与该系统或接口衔接"),
    "business_rule": ("capability", "constrained_by", "该业务规则约束核心功能"),
    "security_audit": ("capability", "secured_by", "该安全与审计要求约束核心功能"),
    "non_functional": ("capability", "quality_constrained_by", "该非功能要求约束核心功能质量"),
    "compliance_risk": ("capability", "governed_by", "该合规要求约束核心功能的使用方式"),
    "acceptance_criteria": ("capability", "validated_by", "该标准用于验收核心功能"),
}


def _semantic_terms(item: dict[str, Any]) -> set[str]:
    text = re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]", "", f"{item.get('title', '')}{item.get('description', '')}")
    return {text[index : index + 2] for index in range(max(0, len(text) - 1))}


def _semantic_similarity(left: dict[str, Any], right: dict[str, Any]) -> float:
    left_terms = _semantic_terms(left)
    right_terms = _semantic_terms(right)
    if not left_terms or not right_terms:
        return 0.0
    return len(left_terms & right_terms) / max(1, min(len(left_terms), len(right_terms)))


def _sync_business_relations(
    conn,
    project_id: int,
    version: str,
    requirements: list[dict[str, Any]],
    requirement_node_ids: dict[str, int],
    requirement_evidence: dict[str, list[int]],
    governance_events: list[dict[str, Any]],
) -> None:
    """Create a readable business-semantic projection from confirmed baseline facts."""
    capabilities = [item for item in requirements if item.get("category") == "functional_requirement"]
    if not capabilities:
        capabilities = [item for item in requirements if item.get("category") == "business_goal"][:1]
    if not capabilities:
        return

    def upsert_relation(
        source: dict[str, Any],
        target: dict[str, Any],
        relation_type: str,
        explanation: str,
        *,
        derivation: str,
        evidence_ids: list[int] | None = None,
    ) -> None:
        source_id = str(source.get("id") or source.get("temp_id") or "")
        target_id = str(target.get("id") or target.get("temp_id") or "")
        if not source_id or not target_id or source_id == target_id:
            return
        source_node_id = requirement_node_ids.get(source_id)
        target_node_id = requirement_node_ids.get(target_id)
        if not source_node_id or not target_node_id:
            return
        chunks = evidence_ids or sorted(
            set(requirement_evidence.get(source_id, []) + requirement_evidence.get(target_id, []))
        )[:6]
        _upsert_edge(
            conn,
            project_id,
            f"business:{version}:{source_id}:{relation_type}:{target_id}",
            source_node_id,
            target_node_id,
            relation_type,
            baseline_version=version,
            evidence_chunk_ids=chunks,
            status="derived",
            confidence="medium",
            properties={
                "presentation_scope": "business",
                "derivation": derivation,
                "explanation": explanation,
                "source_requirement_id": source_id,
                "target_requirement_id": target_id,
            },
        )

    for item in requirements:
        if item in capabilities:
            continue
        relation = CATEGORY_RELATIONS.get(item.get("category", ""))
        if not relation:
            continue
        direction, relation_type, explanation = relation
        capability = max(capabilities, key=lambda candidate: _semantic_similarity(item, candidate))
        if direction == "peripheral":
            upsert_relation(item, capability, relation_type, explanation, derivation="category_ontology")
        else:
            upsert_relation(capability, item, relation_type, explanation, derivation="category_ontology")

    unresolved_statuses = {"pending", "proposed", "disputed"}
    for item in requirements:
        if item.get("status") not in unresolved_statuses:
            continue
        peers = [
            candidate
            for candidate in requirements
            if candidate is not item
            and candidate.get("category") == item.get("category")
            and candidate.get("status") not in unresolved_statuses
        ]
        if not peers:
            continue
        peer = max(peers, key=lambda candidate: _semantic_similarity(item, candidate))
        if _semantic_similarity(item, peer) >= 0.08:
            upsert_relation(
                item,
                peer,
                "related_to",
                "该未决事实与同维度正式需求存在直接语义关联",
                derivation="category_similarity",
            )

    event_relations = {
        "decision": "decision_supports",
        "risk": "threatens",
        "question": "blocks",
        "action": "advances",
    }
    for event in governance_events:
        event_chunks = set(event.get("evidence_chunk_ids") or [])
        if not event_chunks:
            continue
        candidates = []
        for requirement in requirements:
            requirement_id = str(requirement.get("id") or requirement.get("temp_id") or "")
            overlap = event_chunks & set(requirement_evidence.get(requirement_id, []))
            if overlap:
                candidates.append((len(overlap), requirement, sorted(overlap)))
        for _, requirement, overlap in sorted(candidates, key=lambda item: item[0], reverse=True)[:2]:
            requirement_id = str(requirement.get("id") or requirement.get("temp_id") or "")
            target_node_id = requirement_node_ids.get(requirement_id)
            if not target_node_id:
                continue
            relation_type = event_relations.get(event["node_type"], "affects")
            _upsert_edge(
                conn,
                project_id,
                f"business:{version}:event:{event['node_id']}:{relation_type}:{requirement_id}",
                event["node_id"],
                target_node_id,
                relation_type,
                baseline_version=version,
                evidence_chunk_ids=overlap,
                status="derived",
                confidence="high",
                properties={
                    "presentation_scope": "business",
                    "derivation": "shared_confirmed_evidence",
                    "explanation": "治理事项与该需求引用了同一段已确认沟通证据",
                    "target_requirement_id": requirement_id,
                },
            )


def _find_evidence_chunk(
    conn,
    meeting_id: int | None,
    evidence: dict[str, Any],
) -> dict[str, Any] | None:
    if not meeting_id:
        return None
    quote = (evidence.get("quote") or "").strip()
    paragraph_no = evidence.get("paragraph_no")
    if paragraph_no is not None:
        row = conn.execute(
            """
            SELECT * FROM semantic_evidence_chunks
            WHERE meeting_id = ? AND paragraph_no = ?
            """,
            (meeting_id, paragraph_no),
        ).fetchone()
        if row:
            candidate = row_to_dict(row) or {}
            content = (candidate.get("content") or "").strip()
            if not quote or quote == content or quote in content or content in quote:
                return candidate
    if not quote:
        return None
    row = conn.execute(
        """
        SELECT * FROM semantic_evidence_chunks
        WHERE meeting_id = ? AND (content = ? OR instr(content, ?) > 0 OR instr(?, content) > 0)
        ORDER BY CASE WHEN content = ? THEN 0 ELSE 1 END, paragraph_no
        LIMIT 1
        """,
        (meeting_id, quote, quote, quote, quote),
    ).fetchone()
    return row_to_dict(row) if row else None


def _link_evidence(
    conn,
    project_id: int,
    target_node_id: int,
    target_key: str,
    meeting_id: int | None,
    evidences: list[dict[str, Any]],
    baseline_version: str,
) -> list[int]:
    chunk_ids: list[int] = []
    for evidence in evidences or []:
        chunk = _find_evidence_chunk(conn, meeting_id, evidence)
        if not chunk:
            continue
        chunk_id = int(chunk["id"])
        chunk_ids.append(chunk_id)
        evidence_key = f"evidence:{chunk_id}"
        evidence_node_id = _upsert_node(
            conn,
            project_id,
            evidence_key,
            "evidence",
            _short(chunk.get("content", ""), 54),
            summary=chunk.get("content", ""),
            source_type="semantic_evidence_chunk",
            source_id=str(chunk_id),
            properties={
                "meeting_id": chunk.get("meeting_id"),
                "paragraph_no": chunk.get("paragraph_no"),
                "speaker": chunk.get("speaker", ""),
                "timestamp": chunk.get("timestamp", ""),
            },
        )
        _upsert_edge(
            conn,
            project_id,
            f"{target_key}:supported_by:{evidence_key}",
            target_node_id,
            evidence_node_id,
            "supported_by",
            baseline_version=baseline_version,
            source_meeting_id=meeting_id,
            evidence_chunk_ids=[chunk_id],
        )
    return sorted(set(chunk_ids))


def _event_title(item: dict[str, Any], node_type: str) -> str:
    if node_type == "decision":
        return item.get("title") or item.get("content") or "决策"
    if node_type == "risk":
        return item.get("title") or item.get("description") or "风险"
    if node_type == "question":
        return item.get("question") or "待决策事项"
    return item.get("content") or "行动项"


def _sync_project_intelligence(conn, project_id: int) -> None:
    project_row = conn.execute(
        "SELECT * FROM projects WHERE id = ?",
        (project_id,),
    ).fetchone()
    if not project_row:
        raise ValueError("项目不存在")
    project = row_to_dict(project_row) or {}
    meeting_rows = conn.execute(
        "SELECT * FROM meetings WHERE project_id = ? ORDER BY meeting_no, id",
        (project_id,),
    ).fetchall()
    meetings = rows_to_dicts(meeting_rows)
    meeting_no_by_id = {
        int(meeting["id"]): int(meeting.get("meeting_no") or 0)
        for meeting in meetings
    }
    for meeting in meetings:
        index_meeting_evidence(conn, meeting)

    conn.execute("DELETE FROM knowledge_nodes WHERE project_id = ?", (project_id,))
    project_node_id = _upsert_node(
        conn,
        project_id,
        f"project:{project_id}",
        "project",
        project.get("name", ""),
        summary=project.get("description", ""),
        source_type="project",
        source_id=str(project_id),
        properties={
            "business_owner": project.get("business_owner", ""),
            "tech_owner": project.get("tech_owner", ""),
        },
    )

    meeting_node_ids: dict[int, int] = {}
    for meeting in meetings:
        meeting_id = int(meeting["id"])
        meeting_key = f"meeting:{meeting_id}"
        meeting_node_ids[meeting_id] = _upsert_node(
            conn,
            project_id,
            meeting_key,
            "meeting",
            meeting.get("title", ""),
            summary=f"第 {meeting.get('meeting_no')} 轮需求沟通",
            source_type="meeting",
            source_id=str(meeting_id),
            properties={
                "meeting_no": meeting.get("meeting_no"),
                "meeting_date": meeting.get("meeting_date", ""),
            },
        )
        _upsert_edge(
            conn,
            project_id,
            f"project:{project_id}:has_round:{meeting_key}",
            project_node_id,
            meeting_node_ids[meeting_id],
            "has_round",
            source_meeting_id=meeting_id,
        )

    baseline_rows = conn.execute(
        "SELECT * FROM project_baselines WHERE project_id = ? ORDER BY id",
        (project_id,),
    ).fetchall()
    latest_version = baseline_rows[-1]["version"] if baseline_rows else ""
    latest_requirements: list[dict[str, Any]] = []
    latest_requirement_node_ids: dict[str, int] = {}
    latest_requirement_evidence: dict[str, list[int]] = {}
    latest_governance_events: list[dict[str, Any]] = []
    previous_version_node_by_requirement: dict[str, int] = {}
    previous_version_state_by_requirement: dict[str, tuple[str, str, str]] = {}
    for baseline_row in baseline_rows:
        baseline = row_to_dict(baseline_row) or {}
        version = baseline.get("version", "")
        meeting_id = int(baseline["meeting_id"]) if baseline.get("meeting_id") else None
        snapshot = json_loads(baseline.get("snapshot_json"), {})
        baseline_key = f"baseline:{version}"
        baseline_node_id = _upsert_node(
            conn,
            project_id,
            baseline_key,
            "baseline",
            f"共识基线 {version}",
            summary=snapshot.get("overview", {}).get("summary", ""),
            source_type="project_baseline",
            source_id=str(baseline.get("id", "")),
            baseline_version=version,
            valid_from_version=version,
            properties={"meeting_id": meeting_id, "created_at": baseline.get("created_at")},
        )
        if meeting_id and meeting_id in meeting_node_ids:
            _upsert_edge(
                conn,
                project_id,
                f"meeting:{meeting_id}:produced_baseline:{baseline_key}",
                meeting_node_ids[meeting_id],
                baseline_node_id,
                "produced_baseline",
                baseline_version=version,
                source_meeting_id=meeting_id,
            )

        change_by_requirement = {
            str(change.get("baseline_requirement_id")): change
            for change in snapshot.get("changes", [])
            if str(change.get("baseline_requirement_id", "")).isdigit()
        }
        requirement_node_ids: dict[str, int] = {}
        for requirement in snapshot.get("requirements", []):
            requirement_id = str(requirement.get("id") or requirement.get("temp_id") or "")
            if not requirement_id:
                continue
            requirement_key = f"requirement:{requirement_id}"
            requirement_node_id = _upsert_node(
                conn,
                project_id,
                requirement_key,
                "requirement",
                requirement.get("title", ""),
                summary=requirement.get("description", ""),
                status=requirement.get("status", "confirmed"),
                source_type="requirement_item",
                source_id=requirement_id,
                valid_from_version=requirement.get("current_version") or version,
                properties={
                    "category": requirement.get("category", ""),
                    "current_version": version,
                    "source_meeting_id": requirement.get("source_meeting_id") or meeting_id,
                    "evidence_count": len(requirement.get("evidence", []) or []),
                },
            )
            requirement_node_ids[requirement_id] = requirement_node_id
            version_key = f"requirement-version:{requirement_id}:{version}"
            previous_node_id = previous_version_node_by_requirement.get(requirement_id)
            change = change_by_requirement.get(requirement_id)
            current_state = (
                requirement.get("title", ""),
                requirement.get("description", ""),
                requirement.get("status", "confirmed"),
            )
            previous_state = previous_version_state_by_requirement.get(requirement_id)
            relation_from_previous = (
                change.get("type", "modified")
                if change
                else "modified"
                if previous_node_id and previous_state != current_state
                else "carried_forward"
                if previous_node_id
                else "introduced"
            )
            evidence_items = requirement.get("evidence", []) or []
            requirement_meeting_id = (
                int(requirement["source_meeting_id"])
                if requirement.get("source_meeting_id")
                else meeting_id
            )
            version_node_id = _upsert_node(
                conn,
                project_id,
                version_key,
                "requirement_version",
                requirement.get("title", ""),
                summary=requirement.get("description", ""),
                status=requirement.get("status", "confirmed"),
                source_type="requirement_snapshot",
                source_id=requirement_id,
                baseline_version=version,
                valid_from_version=version,
                properties={
                    "requirement_id": requirement_id,
                    "category": requirement.get("category", ""),
                    "is_ai_inference": bool(requirement.get("is_ai_inference")),
                    "source_meeting_id": requirement_meeting_id,
                    "source_meeting_no": meeting_no_by_id.get(requirement_meeting_id or 0),
                    "relation_from_previous": relation_from_previous,
                    "evidence_count": len(evidence_items),
                },
            )
            _upsert_edge(
                conn,
                project_id,
                f"{requirement_key}:has_version:{version_key}",
                requirement_node_id,
                version_node_id,
                "has_version",
                baseline_version=version,
                source_meeting_id=requirement_meeting_id,
            )
            _upsert_edge(
                conn,
                project_id,
                f"{version_key}:included_in:{baseline_key}",
                version_node_id,
                baseline_node_id,
                "included_in",
                baseline_version=version,
                source_meeting_id=meeting_id,
            )
            _upsert_edge(
                conn,
                project_id,
                f"project:{project_id}:contains:{requirement_key}",
                project_node_id,
                requirement_node_id,
                "contains",
            )
            if previous_node_id:
                temporal_relation = (
                    relation_from_previous
                    if relation_from_previous in RELATION_LABELS
                    else "carried_forward"
                )
                _upsert_edge(
                    conn,
                    project_id,
                    f"requirement:{requirement_id}:{version}:{temporal_relation}",
                    previous_node_id,
                    version_node_id,
                    temporal_relation,
                    baseline_version=version,
                    source_meeting_id=meeting_id,
                    properties={"change": change or {}},
                )
            requirement_chunk_ids = _link_evidence(
                conn,
                project_id,
                version_node_id,
                version_key,
                requirement_meeting_id,
                evidence_items,
                version,
            )
            if version == latest_version:
                latest_requirements.append(requirement)
                latest_requirement_node_ids[requirement_id] = requirement_node_id
                latest_requirement_evidence[requirement_id] = requirement_chunk_ids
            previous_version_node_by_requirement[requirement_id] = version_node_id
            previous_version_state_by_requirement[requirement_id] = current_state

        for index, change in enumerate(snapshot.get("changes", []), start=1):
            change_type = change.get("type", "new")
            change_key = f"change:{version}:{index}"
            change_node_id = _upsert_node(
                conn,
                project_id,
                change_key,
                "change_event",
                f"{CHANGE_LABELS.get(change_type, change_type)}：{_short(change.get('current_content') or change.get('previous_content') or '', 42)}",
                summary=change.get("reason", ""),
                status="confirmed",
                source_type="baseline_change",
                source_id=str(index),
                baseline_version=version,
                valid_from_version=version,
                properties={**change, "change_type": change_type, "meeting_id": meeting_id},
            )
            _upsert_edge(
                conn,
                project_id,
                f"{baseline_key}:records_change:{change_key}",
                baseline_node_id,
                change_node_id,
                "records_change",
                baseline_version=version,
                source_meeting_id=meeting_id,
            )
            target_requirement_id = str(change.get("baseline_requirement_id") or "")
            if target_requirement_id in requirement_node_ids:
                _upsert_edge(
                    conn,
                    project_id,
                    f"{change_key}:affects:requirement:{target_requirement_id}",
                    change_node_id,
                    requirement_node_ids[target_requirement_id],
                    "affects",
                    baseline_version=version,
                    source_meeting_id=meeting_id,
                )
            _link_evidence(
                conn,
                project_id,
                change_node_id,
                change_key,
                meeting_id,
                change.get("evidence", []) or [],
                version,
            )

        event_groups = [
            ("decisions", "decision", "records_decision"),
            ("risks", "risk", "records_risk"),
            ("open_questions", "question", "records_question"),
            ("action_items", "action", "records_action"),
        ]
        for field, node_type, relation_type in event_groups:
            for index, item in enumerate(snapshot.get(field, []), start=1):
                event_key = f"{node_type}:{version}:{index}"
                event_node_id = _upsert_node(
                    conn,
                    project_id,
                    event_key,
                    node_type,
                    _short(_event_title(item, node_type), 58),
                    summary=item.get("description") or item.get("reason") or item.get("content") or "",
                    status=item.get("status", "confirmed"),
                    source_type=f"baseline_{node_type}",
                    source_id=str(index),
                    baseline_version=version,
                    valid_from_version=version,
                    properties={**item, "meeting_id": meeting_id},
                )
                _upsert_edge(
                    conn,
                    project_id,
                    f"{baseline_key}:{relation_type}:{event_key}",
                    baseline_node_id,
                    event_node_id,
                    relation_type,
                    baseline_version=version,
                    source_meeting_id=meeting_id,
                )
                event_chunk_ids = _link_evidence(
                    conn,
                    project_id,
                    event_node_id,
                    event_key,
                    meeting_id,
                    item.get("evidence", []) or [],
                    version,
                )
                if version == latest_version:
                    latest_governance_events.append(
                        {
                            "node_id": event_node_id,
                            "node_type": node_type,
                            "evidence_chunk_ids": event_chunk_ids,
                        }
                    )

    if latest_version:
        _sync_business_relations(
            conn,
            project_id,
            latest_version,
            latest_requirements,
            latest_requirement_node_ids,
            latest_requirement_evidence,
            latest_governance_events,
        )


def sync_project_intelligence_with_connection(conn, project_id: int) -> None:
    _sync_project_intelligence(conn, project_id)


def sync_project_intelligence(project_id: int) -> None:
    with connect() as conn:
        _sync_project_intelligence(conn, project_id)


def sync_all_project_intelligence() -> int:
    with connect() as conn:
        project_ids = [
            int(row["id"])
            for row in conn.execute("SELECT id FROM projects ORDER BY id").fetchall()
        ]
        for project_id in project_ids:
            _sync_project_intelligence(conn, project_id)
    return len(project_ids)


def ensure_project_intelligence(project_id: int) -> None:
    """Backfill derived indexes once and rebuild only when source counts change."""
    with connect() as conn:
        source_counts = conn.execute(
            """
            SELECT
              (SELECT COUNT(*) FROM meetings WHERE project_id = ?) AS meetings,
              (SELECT COUNT(*) FROM project_baselines WHERE project_id = ?) AS baselines
            """,
            (project_id, project_id),
        ).fetchone()
        if not source_counts:
            raise ValueError("项目不存在")
        derived_counts = conn.execute(
            """
            SELECT
              (SELECT COUNT(DISTINCT meeting_id) FROM semantic_evidence_chunks WHERE project_id = ?) AS evidence_meetings,
              (SELECT COUNT(*) FROM knowledge_nodes WHERE project_id = ? AND node_type = 'project') AS graph_projects,
              (SELECT COUNT(*) FROM knowledge_nodes WHERE project_id = ? AND node_type = 'meeting') AS graph_meetings,
              (SELECT COUNT(*) FROM knowledge_nodes WHERE project_id = ? AND node_type = 'baseline') AS graph_baselines
            """,
            (project_id, project_id, project_id, project_id),
        ).fetchone()
    if (
        int(derived_counts["graph_projects"]) != 1
        or int(source_counts["meetings"]) != int(derived_counts["evidence_meetings"])
        or int(source_counts["meetings"]) != int(derived_counts["graph_meetings"])
        or int(source_counts["baselines"]) != int(derived_counts["graph_baselines"])
    ):
        sync_project_intelligence(project_id)


def _deserialize_node(row: dict[str, Any]) -> dict[str, Any]:
    row["properties"] = json_loads(row.pop("properties_json", None), {})
    return row


def _deserialize_edge(row: dict[str, Any]) -> dict[str, Any]:
    row["properties"] = json_loads(row.pop("properties_json", None), {})
    row["evidence_chunk_ids"] = json_loads(
        row.pop("evidence_chunk_ids_json", None), []
    )
    return row


def get_project_intelligence(project_id: int) -> dict[str, Any]:
    ensure_project_intelligence(project_id)
    with connect() as conn:
        project = conn.execute(
            "SELECT id, name FROM projects WHERE id = ?",
            (project_id,),
        ).fetchone()
        if not project:
            raise ValueError("项目不存在")
        baseline_row = conn.execute(
            """
            SELECT version, snapshot_json
            FROM project_baselines
            WHERE project_id = ?
            ORDER BY id DESC LIMIT 1
            """,
            (project_id,),
        ).fetchone()
        latest_snapshot = json_loads(baseline_row["snapshot_json"], {}) if baseline_row else {}
        facts = {
            "requirements": conn.execute(
                "SELECT COUNT(*) AS c FROM requirement_items WHERE project_id = ?",
                (project_id,),
            ).fetchone()["c"],
            "open_questions": conn.execute(
                "SELECT COUNT(*) AS c FROM open_questions WHERE project_id = ? AND status = 'open'",
                (project_id,),
            ).fetchone()["c"],
            "open_actions": conn.execute(
                "SELECT COUNT(*) AS c FROM action_items WHERE project_id = ? AND status = 'open'",
                (project_id,),
            ).fetchone()["c"],
            "decisions": len(latest_snapshot.get("decisions", [])),
            "risks": len(latest_snapshot.get("risks", [])),
            "baseline_versions": conn.execute(
                "SELECT COUNT(*) AS c FROM project_baselines WHERE project_id = ?",
                (project_id,),
            ).fetchone()["c"],
            "latest_baseline": baseline_row["version"] if baseline_row else "",
        }
        requirement_rows = conn.execute(
            """
            SELECT requirement_items.*, meetings.title AS source_meeting_title,
                   meetings.meeting_no AS source_meeting_no
            FROM requirement_items
            LEFT JOIN meetings ON meetings.id = requirement_items.source_meeting_id
            WHERE requirement_items.project_id = ?
            ORDER BY requirement_items.category, requirement_items.id
            """,
            (project_id,),
        ).fetchall()
        fact_requirements = rows_to_dicts(requirement_rows)
        for item in fact_requirements:
            item["evidence"] = json_loads(item.pop("evidence_json", None), [])
            item["evidence_count"] = len(item["evidence"])
            item["is_ai_inference"] = bool(item.get("is_ai_inference"))

        baseline_rows = conn.execute(
            """
            SELECT project_baselines.*, meetings.title AS meeting_title,
                   meetings.meeting_no
            FROM project_baselines
            LEFT JOIN meetings ON meetings.id = project_baselines.meeting_id
            WHERE project_baselines.project_id = ?
            ORDER BY project_baselines.id
            """,
            (project_id,),
        ).fetchall()
        fact_baselines = []
        for row in rows_to_dicts(baseline_rows):
            snapshot = json_loads(row.pop("snapshot_json", None), {})
            fact_baselines.append(
                {
                    **row,
                    "summary": snapshot.get("overview", {}).get("summary", ""),
                    "requirement_count": len(snapshot.get("requirements", [])),
                    "change_count": len(snapshot.get("changes", [])),
                    "decision_count": len(snapshot.get("decisions", [])),
                    "risk_count": len(snapshot.get("risks", [])),
                }
            )

        question_rows = conn.execute(
            """
            SELECT open_questions.*, meetings.title AS source_meeting_title,
                   meetings.meeting_no AS source_meeting_no
            FROM open_questions
            LEFT JOIN meetings ON meetings.id = open_questions.source_meeting_id
            WHERE open_questions.project_id = ?
            ORDER BY CASE open_questions.status WHEN 'open' THEN 0 ELSE 1 END,
                     open_questions.id DESC
            """,
            (project_id,),
        ).fetchall()
        fact_questions = rows_to_dicts(question_rows)
        for item in fact_questions:
            item["evidence"] = json_loads(item.pop("evidence_json", None), [])

        action_rows = conn.execute(
            """
            SELECT action_items.*, meetings.title AS source_meeting_title,
                   meetings.meeting_no AS source_meeting_no
            FROM action_items
            LEFT JOIN meetings ON meetings.id = action_items.source_meeting_id
            WHERE action_items.project_id = ?
            ORDER BY CASE action_items.status WHEN 'open' THEN 0 ELSE 1 END,
                     action_items.id DESC
            """,
            (project_id,),
        ).fetchall()
        fact_actions = rows_to_dicts(action_rows)
        for item in fact_actions:
            item["dependencies"] = json_loads(item.pop("dependencies_json", None), [])
            item["evidence"] = json_loads(item.pop("evidence_json", None), [])
        semantic_rows = conn.execute(
            """
            SELECT sec.*, m.title AS meeting_title, m.meeting_no
            FROM semantic_evidence_chunks sec
            JOIN meetings m ON m.id = sec.meeting_id
            WHERE sec.project_id = ?
            ORDER BY m.meeting_no DESC, sec.paragraph_no
            """,
            (project_id,),
        ).fetchall()
        semantic_chunks = rows_to_dicts(semantic_rows)
        embedding_status = Counter(
            chunk.get("embedding_status", "not_indexed") for chunk in semantic_chunks
        )
        evidence_node_count = conn.execute(
            "SELECT COUNT(*) AS c FROM knowledge_nodes WHERE project_id = ? AND node_type = 'evidence'",
            (project_id,),
        ).fetchone()["c"]

        node_rows = conn.execute(
            "SELECT * FROM knowledge_nodes WHERE project_id = ? ORDER BY id",
            (project_id,),
        ).fetchall()
        nodes = [_deserialize_node(row_to_dict(row) or {}) for row in node_rows]
        edge_rows = conn.execute(
            """
            SELECT e.*, source.entity_key AS source_key, source.label AS source_label,
                   target.entity_key AS target_key, target.label AS target_label
            FROM knowledge_edges e
            JOIN knowledge_nodes source ON source.id = e.source_node_id
            JOIN knowledge_nodes target ON target.id = e.target_node_id
            WHERE e.project_id = ?
            ORDER BY e.id
            """,
            (project_id,),
        ).fetchall()
        edges = [_deserialize_edge(row_to_dict(row) or {}) for row in edge_rows]

    requirement_versions: dict[str, list[dict[str, Any]]] = {}
    requirement_labels: dict[str, str] = {}
    for node in nodes:
        if node["node_type"] == "requirement":
            requirement_labels[str(node["source_id"])] = node["label"]
        elif node["node_type"] == "requirement_version":
            requirement_id = str(node["properties"].get("requirement_id") or node["source_id"])
            requirement_versions.setdefault(requirement_id, []).append(
                {
                    "node_id": node["id"],
                    "version": node["baseline_version"],
                    "title": node["label"],
                    "description": node["summary"],
                    "status": node["status"],
                    **node["properties"],
                }
            )
    timeline = []
    for requirement_id, versions in requirement_versions.items():
        versions.sort(key=lambda item: _version_number(item.get("version", "")))
        timeline.append(
            {
                "requirement_id": requirement_id,
                "title": requirement_labels.get(requirement_id) or versions[-1]["title"],
                "category": versions[-1].get("category", ""),
                "versions": versions,
            }
        )
    timeline.sort(key=lambda item: (item.get("category", ""), int(item["requirement_id"]) if item["requirement_id"].isdigit() else 0))

    relation_counts = Counter(edge["relation_type"] for edge in edges)
    business_edges = [
        edge
        for edge in edges
        if edge.get("properties", {}).get("presentation_scope") == "business"
    ]
    business_node_ids = {
        int(node_id)
        for edge in business_edges
        for node_id in (edge["source_node_id"], edge["target_node_id"])
    }
    timeline_by_requirement = {item["requirement_id"]: item for item in timeline}
    business_nodes = []
    for node in nodes:
        if int(node["id"]) not in business_node_ids:
            continue
        business_node = {**node, "properties": {**node.get("properties", {})}}
        if node["node_type"] == "requirement":
            history = timeline_by_requirement.get(str(node.get("source_id")), {})
            latest = (history.get("versions") or [{}])[-1]
            business_node["properties"].update(
                {
                    "relation_from_previous": latest.get("relation_from_previous", "introduced"),
                    "version_count": len(history.get("versions") or []),
                    "evidence_count": latest.get("evidence_count", 0),
                    "source_meeting_no": latest.get("source_meeting_no"),
                }
            )
        business_nodes.append(business_node)

    stable_node_by_requirement = {
        str(node.get("source_id")): node
        for node in nodes
        if node.get("node_type") == "requirement"
    }
    business_degree = Counter()
    for edge in business_edges:
        business_degree[int(edge["source_node_id"])] += 1
        business_degree[int(edge["target_node_id"])] += 1
    for item in fact_requirements:
        node = stable_node_by_requirement.get(str(item["id"]))
        item["graph_node_id"] = node.get("id") if node else None
        item["relation_count"] = business_degree.get(int(node["id"]), 0) if node else 0

    evidence_references: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for edge in business_edges:
        reference = {
            "edge_id": edge["id"],
            "relation_type": edge["relation_type"],
            "relation_label": edge["label"],
            "source_node_id": edge["source_node_id"],
            "source_label": edge["source_label"],
            "target_node_id": edge["target_node_id"],
            "target_label": edge["target_label"],
        }
        for chunk_id in edge.get("evidence_chunk_ids", []):
            evidence_references[str(chunk_id)].append(reference)

    changed_relations = {"introduced", "modified", "confirmed", "resolved", "conflict", "rejected"}
    changed_requirements = [
        item
        for item in timeline
        if item.get("versions")
        and item["versions"][-1].get("version") == facts["latest_baseline"]
        and item["versions"][-1].get("relation_from_previous") in changed_relations
    ]
    unresolved_nodes = [
        node
        for node in business_nodes
        if node.get("node_type") == "requirement"
        and node.get("status") in {"pending", "proposed", "disputed"}
    ]
    unresolved_with_impact = [
        node for node in unresolved_nodes if business_degree.get(int(node["id"]), 0) > 0
    ]
    requirement_business_nodes = [
        node for node in business_nodes if node.get("node_type") == "requirement"
    ]
    evidence_coverage = round(
        100
        * sum(bool(node.get("properties", {}).get("evidence_count")) for node in requirement_business_nodes)
        / max(1, len(requirement_business_nodes))
    )
    if unresolved_with_impact:
        key_node = max(
            unresolved_with_impact,
            key=lambda node: business_degree.get(int(node["id"]), 0),
        )
        key_insight = (
            f"“{key_node['label']}”尚未确认，已关联 "
            f"{business_degree.get(int(key_node['id']), 0)} 条业务关系，建议优先明确。"
        )
    elif changed_requirements:
        key_insight = f"当前基线包含 {len(changed_requirements)} 项关键变化，可在变更影响视图检查上下游。"
    elif business_edges:
        key_insight = "当前正式需求已形成可追溯的业务关系网络。"
    else:
        key_insight = "确认更多需求事实后，系统将在这里生成依赖与影响关系。"

    changes = [
        {
            "id": node["id"],
            "version": node["baseline_version"],
            "label": node["label"],
            "summary": node["summary"],
            **node["properties"],
        }
        for node in nodes
        if node["node_type"] == "change_event"
    ]
    semantic_records = [
        {
            "id": chunk["id"],
            "meeting_id": chunk["meeting_id"],
            "meeting_title": chunk["meeting_title"],
            "meeting_no": chunk["meeting_no"],
            "paragraph_no": chunk["paragraph_no"],
            "speaker": chunk["speaker"],
            "timestamp": chunk["timestamp"],
            "content": chunk["content"],
            "content_hash": chunk["content_hash"],
            "context_before": chunk["context_before"],
            "context_after": chunk["context_after"],
            "embedding_status": chunk["embedding_status"],
            "linked_to_graph": any(
                node.get("node_type") == "evidence"
                and str(node.get("source_id")) == str(chunk["id"])
                for node in nodes
            ),
            "relationship_references": evidence_references.get(str(chunk["id"]), []),
            "relationship_reference_count": len(evidence_references.get(str(chunk["id"]), [])),
        }
        for chunk in semantic_chunks
    ]
    facts["entity_counts"] = {
        "requirements": len(fact_requirements),
        "baselines": len(fact_baselines),
        "decisions": len(latest_snapshot.get("decisions", [])),
        "risks": len(latest_snapshot.get("risks", [])),
        "questions": len(fact_questions),
        "actions": len(fact_actions),
    }
    facts["records"] = {
        "requirements": fact_requirements,
        "baselines": fact_baselines,
        "decisions": latest_snapshot.get("decisions", []),
        "risks": latest_snapshot.get("risks", []),
        "questions": fact_questions,
        "actions": fact_actions,
    }
    available_versions = sorted(
        {item.get("baseline_version") for item in nodes if item.get("baseline_version")},
        key=_version_number,
    )

    return {
        "project": {"id": project_id, "name": project["name"]},
        "architecture": {
            "facts": {"role": "authoritative", "label": "业务事实库"},
            "semantic": {
                "role": "evidence_memory",
                "label": "语义证据库",
                "vector_index": "not_configured",
            },
            "graph": {
                "role": "confirmed_relation_and_lineage_projection",
                "label": "需求关系与影响图谱",
            },
        },
        "facts": facts,
        "semantic": {
            "chunks": len(semantic_chunks),
            "meetings": len({chunk["meeting_id"] for chunk in semantic_chunks}),
            "linked_chunks": evidence_node_count,
            "embedding_status": dict(embedding_status),
            "records": semantic_records,
            "recent_chunks": semantic_records[:8],
        },
        "graph": {
            "nodes": nodes,
            "edges": edges,
            "node_count": len(nodes),
            "edge_count": len(edges),
            "relation_counts": dict(relation_counts),
            "timeline": timeline,
            "changes": changes,
            "business_view": {
                "nodes": business_nodes,
                "edges": business_edges,
                "latest_version": facts["latest_baseline"],
                "previous_version": available_versions[-2] if len(available_versions) > 1 else "",
                "relationship_count": len(business_edges),
                "changed_requirement_count": len(changed_requirements),
                "unresolved_impact_count": len(unresolved_with_impact),
                "evidence_coverage": evidence_coverage,
                "key_insight": key_insight,
            },
        },
    }
