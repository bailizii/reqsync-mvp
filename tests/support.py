from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.app.core import database
from backend.app.core.database import json_dumps, now_iso, row_to_dict
from backend.app.schemas.analysis_schema import validate_analysis_result
from backend.app.services.analysis_service import latest_baseline
from backend.app.services.demo_seed import reset_demo
from backend.app.services.mock_llm import analyze_mock


class TemporaryDatabaseTestCase(unittest.TestCase):
    """Run each database test against an isolated SQLite file."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        data_dir = Path(self.temp_dir.name)
        self.database_patch = patch.multiple(
            database,
            DATA_DIR=data_dir,
            DB_PATH=data_dir / "app.db",
        )
        self.database_patch.start()
        self.addCleanup(self.database_patch.stop)

        database.init_db()
        seed = reset_demo()
        self.project_id = seed["project_id"]

    def meeting(self, meeting_no: int) -> dict:
        with database.connect() as conn:
            row = conn.execute(
                "SELECT * FROM meetings WHERE project_id = ? AND meeting_no = ?",
                (self.project_id, meeting_no),
            ).fetchone()
        if not row:
            raise AssertionError(f"Missing demo meeting {meeting_no}")
        return row_to_dict(row) or {}

    def create_succeeded_analysis(self, meeting_no: int) -> tuple[int, dict]:
        meeting = self.meeting(meeting_no)
        result = validate_analysis_result(analyze_mock(meeting, latest_baseline(self.project_id)))
        now = now_iso()
        with database.connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO analysis_runs
                (meeting_id, prompt_version, model_name, status, result_json,
                 raw_model_output, created_at, updated_at)
                VALUES (?, 'mvp-v1', 'mock', 'succeeded', ?, ?, ?, ?)
                """,
                (
                    meeting["id"],
                    json_dumps(result),
                    json_dumps(result),
                    now,
                    now,
                ),
            )
            conn.execute(
                "UPDATE meetings SET analysis_status = 'succeeded' WHERE id = ?",
                (meeting["id"],),
            )
            analysis_id = int(cursor.lastrowid)
        return analysis_id, result
