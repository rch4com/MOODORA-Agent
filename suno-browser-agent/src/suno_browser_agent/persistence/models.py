"""Job 영속 모델 (2차 요구사항 §12.2)."""

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4

from suno_browser_agent.core.types import JobState, JobType


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Job:
    id: str
    type: JobType
    state: JobState
    request_json: str
    created_at: str
    updated_at: str
    started_at: str | None = None
    completed_at: str | None = None
    current_step: str | None = None
    requires_user_action: bool = False
    user_action_reason: str | None = None
    approval_required: bool = True
    approved_at: str | None = None
    submit_attempted_at: str | None = None
    submit_confirmed: bool = False
    baseline_snapshot_json: str | None = None
    result_json: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    retry_count: int = 0
    app_version: str = ""
    locator_catalog_version: str = ""
    resume_state: str | None = None
    diagnostic_id: str | None = None

    @classmethod
    def new(
        cls,
        job_type: JobType,
        request: dict,
        approval_required: bool,
        app_version: str,
        catalog_version: str,
    ) -> "Job":
        now = utcnow()
        return cls(
            id=f"job_{uuid4().hex}",
            type=job_type,
            state=JobState.DRAFT,
            request_json=json.dumps(request, ensure_ascii=False),
            created_at=now,
            updated_at=now,
            approval_required=approval_required,
            app_version=app_version,
            locator_catalog_version=catalog_version,
        )
