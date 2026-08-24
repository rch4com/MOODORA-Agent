"""출력물 작성 (스펙 §8, 2차 요구사항 §16.3~16.4).

Manifest에는 가사·프롬프트 전문을 넣지 않는다. request.json은 로컬 전문
보존용이고, custom Job의 가사는 lyrics.txt로 분리 저장한다.
"""

import hashlib
import json
from pathlib import Path

from suno_browser_agent.core.types import JobType
from suno_browser_agent.persistence.models import Job, utcnow

_REQUEST_SUMMARY_KEYS = ("title", "style", "instrumental")


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_manifest(job: Job, results: list[dict], warnings: list[str] | None = None) -> dict:
    request = json.loads(job.request_json)
    return {
        "job_id": job.id,
        "job_type": job.type.value,
        "generated_at": utcnow(),
        "approved_at": job.approved_at,
        "request": {
            k: request[k] for k in _REQUEST_SUMMARY_KEYS if k in request
        },
        "results": results,
        "warnings": warnings or [],
        "app_version": job.app_version,
        "locator_catalog_version": job.locator_catalog_version,
    }


def write_outputs(out_dir: Path, job: Job, downloads: list[dict],
                  warnings: list[str] | None = None) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    request = json.loads(job.request_json)
    (out_dir / "request.json").write_text(
        json.dumps(request, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if job.type == JobType.CUSTOM_GENERATE and request.get("lyrics"):
        (out_dir / "lyrics.txt").write_text(request["lyrics"], encoding="utf-8")
    manifest = build_manifest(job, downloads, warnings)
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifest
