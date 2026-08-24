"""Job 도메인 Enum (스펙 §5, 2차 요구사항 §12.1)."""

from dataclasses import dataclass
from enum import StrEnum


class JobState(StrEnum):
    DRAFT = "draft"
    QUEUED = "queued"
    STARTING_BROWSER = "starting_browser"
    CHECKING_LOGIN = "checking_login"
    USER_ACTION_REQUIRED = "user_action_required"
    NAVIGATING = "navigating"
    FILLING_FORM = "filling_form"
    AWAITING_APPROVAL = "awaiting_approval"
    SUBMITTING = "submitting"
    WAITING_FOR_GENERATION = "waiting_for_generation"
    RESULT_DETECTED = "result_detected"
    DOWNLOADING = "downloading"
    COMPLETED = "completed"
    PAUSED = "paused"
    CANCELLED = "cancelled"
    FAILED = "failed"


class JobType(StrEnum):
    GENERATE = "generate"
    CUSTOM_GENERATE = "custom_generate"


@dataclass(frozen=True)
class SessionStatus:
    browser_running: bool
    logged_in: str  # "yes" | "no" | "unknown"
    requires_user_action: bool
    profile_locked: bool
