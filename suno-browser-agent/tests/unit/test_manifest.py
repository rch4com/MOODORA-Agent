import hashlib
import json

from suno_browser_agent.application.manifest import build_manifest, sha256_of, write_outputs
from suno_browser_agent.core.types import JobType
from suno_browser_agent.persistence.models import Job


def _job() -> Job:
    return Job.new(
        JobType.CUSTOM_GENERATE,
        {"title": "여름 저녁", "lyrics": "첫 줄\n둘째 줄", "style": "folk",
         "instrumental": False},
        approval_required=True,
        app_version="0.1.0",
        catalog_version="2026.07.1",
    )


def test_build_manifest_excludes_lyrics():
    job = _job()
    manifest = build_manifest(job, results=[])
    assert manifest["request"] == {
        "title": "여름 저녁", "style": "folk", "instrumental": False,
    }
    assert "lyrics" not in json.dumps(manifest)


def test_write_outputs_creates_files(tmp_path):
    job = _job()
    audio = tmp_path / "dl" / "result-01.mp3"
    audio.parent.mkdir(parents=True)
    audio.write_bytes(b"ID3fake-audio")
    downloads = [{
        "suno_id": "new-1", "file": audio.name,
        "size": audio.stat().st_size, "sha256": sha256_of(audio),
    }]
    out_dir = tmp_path / "out"
    manifest = write_outputs(out_dir, job, downloads)
    assert (out_dir / "manifest.json").exists()
    assert (out_dir / "request.json").exists()
    assert (out_dir / "lyrics.txt").read_text(encoding="utf-8") == "첫 줄\n둘째 줄"
    assert manifest["results"][0]["sha256"] == hashlib.sha256(
        b"ID3fake-audio"
    ).hexdigest()
