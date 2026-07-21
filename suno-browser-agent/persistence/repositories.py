"""Job 저장소. 도메인 규칙(전환 검증 등)은 JobService가 담당한다."""

import json
import sqlite3
from dataclasses import asdict, fields

from core.exceptions import PersistenceError
from core.types import JobState, JobType
from persistence.models import Job, utcnow

_JOB_COLUMNS = [f.name for f in fields(Job)]


class JobRepository:
    def __init__(self, conn: sqlite3.Connection):
        self._conn = conn

    def create(self, job: Job) -> None:
        cols = ", ".join(_JOB_COLUMNS)
        marks = ", ".join("?" for _ in _JOB_COLUMNS)
        try:
            with self._conn:
                self._conn.execute(
                    f"INSERT INTO jobs ({cols}) VALUES ({marks})",
                    self._to_row(job),
                )
        except sqlite3.Error as e:
            raise PersistenceError(f"job insert 실패: {e}") from e

    def create_with_event(self, job: Job) -> None:
        cols = ", ".join(_JOB_COLUMNS)
        marks = ", ".join("?" for _ in _JOB_COLUMNS)
        try:
            with self._conn:
                self._conn.execute(
                    f"INSERT INTO jobs ({cols}) VALUES ({marks})",
                    self._to_row(job),
                )
                self._insert_event(job.id, "created", None, job.state, None)
        except sqlite3.Error as e:
            raise PersistenceError(f"job create 실패: {e}") from e

    def get(self, job_id: str) -> Job | None:
        try:
            row = self._conn.execute(
                "SELECT * FROM jobs WHERE id = ?", (job_id,)
            ).fetchone()
            return self._to_job(row) if row else None
        except sqlite3.Error as e:
            raise PersistenceError(f"job select 실패: {e}") from e

    def save(self, job: Job) -> None:
        job.updated_at = utcnow()
        assigns = ", ".join(f"{c} = ?" for c in _JOB_COLUMNS if c != "id")
        values = [v for c, v in zip(_JOB_COLUMNS, self._to_row(job)) if c != "id"]
        try:
            with self._conn:
                self._conn.execute(
                    f"UPDATE jobs SET {assigns} WHERE id = ?", (*values, job.id)
                )
        except sqlite3.Error as e:
            raise PersistenceError(f"job update 실패: {e}") from e

    def save_with_event(
        self,
        job: Job,
        event_type: str,
        old_state: JobState | None,
        new_state: JobState | None,
        payload: dict | None = None,
    ) -> None:
        job.updated_at = utcnow()
        assigns = ", ".join(f"{c} = ?" for c in _JOB_COLUMNS if c != "id")
        values = [v for c, v in zip(_JOB_COLUMNS, self._to_row(job)) if c != "id"]
        try:
            with self._conn:
                self._conn.execute(
                    f"UPDATE jobs SET {assigns} WHERE id = ?", (*values, job.id)
                )
                self._insert_event(job.id, event_type, old_state, new_state, payload)
        except sqlite3.Error as e:
            raise PersistenceError(f"job save 실패: {e}") from e

    def list_jobs(
        self, state: JobState | None = None, limit: int = 20
    ) -> list[Job]:
        try:
            if state is None:
                rows = self._conn.execute(
                    "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM jobs WHERE state = ? "
                    "ORDER BY created_at DESC LIMIT ?",
                    (state.value, limit),
                ).fetchall()
            return [self._to_job(r) for r in rows]
        except sqlite3.Error as e:
            raise PersistenceError(f"job list 실패: {e}") from e

    def append_event(
        self,
        job_id: str,
        event_type: str,
        old_state: JobState | None,
        new_state: JobState | None,
        payload: dict | None = None,
    ) -> None:
        try:
            with self._conn:
                self._insert_event(job_id, event_type, old_state, new_state, payload)
        except sqlite3.Error as e:
            raise PersistenceError(f"event insert 실패: {e}") from e

    def events(self, job_id: str) -> list[dict]:
        try:
            rows = self._conn.execute(
                "SELECT * FROM job_events WHERE job_id = ? ORDER BY sequence",
                (job_id,),
            ).fetchall()
            return [dict(r) for r in rows]
        except sqlite3.Error as e:
            raise PersistenceError(f"event select 실패: {e}") from e

    def _insert_event(
        self,
        job_id: str,
        event_type: str,
        old_state: JobState | None,
        new_state: JobState | None,
        payload: dict | None,
    ) -> None:
        # 호출자는 트랜잭션(with self._conn) 안에서 부른다.
        # MAX+1 sequence는 단일 프로세스·단일 커넥션 전제(스펙 §4.1)에서 안전하다.
        (seq,) = self._conn.execute(
            "SELECT COALESCE(MAX(sequence), 0) + 1 FROM job_events "
            "WHERE job_id = ?",
            (job_id,),
        ).fetchone()
        self._conn.execute(
            "INSERT INTO job_events "
            "(job_id, sequence, occurred_at, event_type, old_state, "
            " new_state, payload_json) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                job_id,
                seq,
                utcnow(),
                event_type,
                old_state.value if old_state else None,
                new_state.value if new_state else None,
                json.dumps(payload, ensure_ascii=False) if payload else None,
            ),
        )

    @staticmethod
    def _to_row(job: Job) -> tuple:
        d = asdict(job)
        d["type"] = job.type.value
        d["state"] = job.state.value
        d["requires_user_action"] = int(job.requires_user_action)
        d["approval_required"] = int(job.approval_required)
        d["submit_confirmed"] = int(job.submit_confirmed)
        return tuple(d[c] for c in _JOB_COLUMNS)

    @staticmethod
    def _to_job(row: sqlite3.Row) -> Job:
        d = dict(row)
        d["type"] = JobType(d["type"])
        d["state"] = JobState(d["state"])
        d["requires_user_action"] = bool(d["requires_user_action"])
        d["approval_required"] = bool(d["approval_required"])
        d["submit_confirmed"] = bool(d["submit_confirmed"])
        return Job(**d)
