"""민감정보 마스킹 (스펙 §7, §11).

오류 메시지·URL이 외부(MCP 응답, 로그)로 나가기 전 반드시 이 모듈을 통과한다.
"""

import re
from urllib.parse import urlsplit, urlunsplit

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_TOKENISH = re.compile(
    r"(?i)\b(api[_-]?key|token|bearer|cookie|session\w*|key|secret|password)\b"
    r"(\s*[=:]\s*)[^\s;]+"
)
_BEARER = re.compile(r"(?i)\b(bearer)(\s+)[^\s;]+")


def mask_text(text: str) -> str:
    text = _EMAIL.sub("***@***", text)
    text = _TOKENISH.sub(lambda m: f"{m.group(1)}{m.group(2)}***", text)
    return _BEARER.sub(lambda m: f"{m.group(1)}{m.group(2)}***", text)


def mask_url(url: str) -> str:
    parts = urlsplit(url)
    netloc = parts.netloc.rsplit("@", 1)[-1]
    query = "***" if parts.query else ""
    return urlunsplit((parts.scheme, netloc, parts.path, query, ""))
