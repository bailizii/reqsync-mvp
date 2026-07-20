from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from .config import DATA_DIR, DB_PATH


def now_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat()


def connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {key: row[key] for key in row.keys()}


def rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    return [row_to_dict(row) for row in rows if row is not None]


def json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def json_loads(value: str | None, default: Any = None) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return default


def init_db() -> None:
    Path(DATA_DIR).mkdir(parents=True, exist_ok=True)
    with connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS projects (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              name TEXT NOT NULL,
              description TEXT DEFAULT '',
              business_owner TEXT DEFAULT '',
              tech_owner TEXT DEFAULT '',
              status TEXT DEFAULT 'active',
              is_demo INTEGER DEFAULT 0,
              created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS meetings (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
              title TEXT NOT NULL,
              meeting_no INTEGER NOT NULL,
              meeting_date TEXT DEFAULT '',
              raw_text TEXT NOT NULL,
              normalized_text TEXT NOT NULL,
              speaker_mapping_json TEXT DEFAULT '{}',
              analysis_status TEXT DEFAULT 'not_started',
              baseline_updated INTEGER DEFAULT 0,
              created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS analysis_runs (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              meeting_id INTEGER NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
              prompt_version TEXT DEFAULT 'mvp-v1',
              model_name TEXT DEFAULT 'mock',
              status TEXT DEFAULT 'queued',
              result_json TEXT,
              raw_model_output TEXT,
              error_message TEXT,
              created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS analysis_phases (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              analysis_run_id INTEGER NOT NULL REFERENCES analysis_runs(id) ON DELETE CASCADE,
              phase TEXT NOT NULL,
              status TEXT DEFAULT 'queued',
              result_json TEXT,
              raw_model_output TEXT,
              error_message TEXT,
              created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL,
              UNIQUE(analysis_run_id, phase)
            );

            CREATE TABLE IF NOT EXISTS requirement_items (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
              category TEXT NOT NULL,
              title TEXT NOT NULL,
              description TEXT DEFAULT '',
              status TEXT DEFAULT 'proposed',
              confidence TEXT DEFAULT 'medium',
              is_ai_inference INTEGER DEFAULT 0,
              current_version TEXT DEFAULT 'V1',
              source_meeting_id INTEGER REFERENCES meetings(id) ON DELETE SET NULL,
              evidence_json TEXT DEFAULT '[]',
              created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS requirement_versions (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              requirement_id INTEGER REFERENCES requirement_items(id) ON DELETE CASCADE,
              project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
              baseline_version TEXT NOT NULL,
              category TEXT NOT NULL,
              title TEXT NOT NULL,
              description TEXT DEFAULT '',
              status TEXT DEFAULT 'proposed',
              confidence TEXT DEFAULT 'medium',
              is_ai_inference INTEGER DEFAULT 0,
              evidence_json TEXT DEFAULT '[]',
              source_meeting_id INTEGER REFERENCES meetings(id) ON DELETE SET NULL,
              created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS project_baselines (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
              version TEXT NOT NULL,
              meeting_id INTEGER REFERENCES meetings(id) ON DELETE SET NULL,
              snapshot_json TEXT NOT NULL,
              created_at TEXT NOT NULL,
              UNIQUE(project_id, version)
            );

            CREATE TABLE IF NOT EXISTS open_questions (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
              source_meeting_id INTEGER REFERENCES meetings(id) ON DELETE SET NULL,
              question TEXT NOT NULL,
              reason TEXT DEFAULT '',
              target_role TEXT DEFAULT '',
              priority TEXT DEFAULT 'medium',
              status TEXT DEFAULT 'open',
              evidence_json TEXT DEFAULT '[]',
              created_at TEXT NOT NULL,
              resolved_at TEXT
            );

            CREATE TABLE IF NOT EXISTS action_items (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
              source_meeting_id INTEGER REFERENCES meetings(id) ON DELETE SET NULL,
              content TEXT NOT NULL,
              owner TEXT DEFAULT '待补充',
              due_date TEXT DEFAULT '待补充',
              deliverable TEXT DEFAULT '',
              dependencies_json TEXT DEFAULT '[]',
              status TEXT DEFAULT 'open',
              evidence_json TEXT DEFAULT '[]',
              created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS evidence_refs (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
              meeting_id INTEGER REFERENCES meetings(id) ON DELETE CASCADE,
              target_type TEXT NOT NULL,
              target_id TEXT NOT NULL,
              speaker TEXT DEFAULT '',
              timestamp TEXT DEFAULT '',
              quote TEXT DEFAULT '',
              paragraph_no INTEGER,
              context_before TEXT DEFAULT '',
              context_after TEXT DEFAULT '',
              created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS semantic_evidence_chunks (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
              meeting_id INTEGER NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
              chunk_key TEXT NOT NULL,
              paragraph_no INTEGER NOT NULL,
              speaker TEXT DEFAULT '',
              timestamp TEXT DEFAULT '',
              content TEXT NOT NULL,
              content_hash TEXT NOT NULL,
              context_before TEXT DEFAULT '',
              context_after TEXT DEFAULT '',
              metadata_json TEXT DEFAULT '{}',
              embedding_model TEXT DEFAULT '',
              embedding_json TEXT,
              embedding_status TEXT DEFAULT 'not_indexed',
              created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL,
              UNIQUE(meeting_id, paragraph_no),
              UNIQUE(chunk_key)
            );

            CREATE TABLE IF NOT EXISTS knowledge_nodes (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
              entity_key TEXT NOT NULL,
              node_type TEXT NOT NULL,
              label TEXT NOT NULL,
              summary TEXT DEFAULT '',
              status TEXT DEFAULT 'confirmed',
              source_type TEXT DEFAULT '',
              source_id TEXT DEFAULT '',
              baseline_version TEXT DEFAULT '',
              valid_from_version TEXT DEFAULT '',
              valid_to_version TEXT DEFAULT '',
              properties_json TEXT DEFAULT '{}',
              created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL,
              UNIQUE(project_id, entity_key)
            );

            CREATE TABLE IF NOT EXISTS knowledge_edges (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
              edge_key TEXT NOT NULL,
              source_node_id INTEGER NOT NULL REFERENCES knowledge_nodes(id) ON DELETE CASCADE,
              target_node_id INTEGER NOT NULL REFERENCES knowledge_nodes(id) ON DELETE CASCADE,
              relation_type TEXT NOT NULL,
              label TEXT NOT NULL,
              status TEXT DEFAULT 'confirmed',
              confidence TEXT DEFAULT 'high',
              baseline_version TEXT DEFAULT '',
              source_meeting_id INTEGER REFERENCES meetings(id) ON DELETE SET NULL,
              evidence_chunk_ids_json TEXT DEFAULT '[]',
              properties_json TEXT DEFAULT '{}',
              created_at TEXT NOT NULL,
              updated_at TEXT NOT NULL,
              UNIQUE(project_id, edge_key)
            );

            CREATE INDEX IF NOT EXISTS idx_semantic_evidence_project
              ON semantic_evidence_chunks(project_id, meeting_id, paragraph_no);
            CREATE INDEX IF NOT EXISTS idx_knowledge_nodes_project_type
              ON knowledge_nodes(project_id, node_type, baseline_version);
            CREATE INDEX IF NOT EXISTS idx_knowledge_edges_project_relation
              ON knowledge_edges(project_id, relation_type, baseline_version);
            """
        )
