"""SQLite 연결과 스키마 (스펙 §8)."""

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
  id TEXT PRIMARY KEY,
  type TEXT NOT NULL,
  state TEXT NOT NULL,
  request_json TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  started_at TEXT,
  completed_at TEXT,
  current_step TEXT,
  requires_user_action INTEGER NOT NULL DEFAULT 0,
  user_action_reason TEXT,
  approval_required INTEGER NOT NULL DEFAULT 1,
  approved_at TEXT,
  submit_attempted_at TEXT,
  submit_confirmed INTEGER NOT NULL DEFAULT 0,
  baseline_snapshot_json TEXT,
  result_json TEXT,
  error_code TEXT,
  error_message TEXT,
  retry_count INTEGER NOT NULL DEFAULT 0,
  app_version TEXT NOT NULL DEFAULT '',
  locator_catalog_version TEXT NOT NULL DEFAULT '',
  resume_state TEXT,
  diagnostic_id TEXT
);

CREATE TABLE IF NOT EXISTS job_events (
  job_id TEXT NOT NULL,
  sequence INTEGER NOT NULL,
  occurred_at TEXT NOT NULL,
  event_type TEXT NOT NULL,
  old_state TEXT,
  new_state TEXT,
  payload_json TEXT,
  PRIMARY KEY (job_id, sequence)
);
"""


def _ensure_columns(conn: sqlite3.Connection) -> None:
    """레거시 DB에 이후 계획에서 추가된 컬럼을 보강한다 (append-only 마이그레이션)."""
    existing = {row["name"] for row in conn.execute("PRAGMA table_info(jobs)")}
    for column in ("resume_state", "diagnostic_id"):
        if column not in existing:
            conn.execute(f"ALTER TABLE jobs ADD COLUMN {column} TEXT")
    conn.commit()


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(SCHEMA)
    _ensure_columns(conn)
    return conn
