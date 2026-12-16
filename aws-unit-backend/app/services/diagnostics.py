"""Bounded, single-line diagnostics for AWS CLI authentication failures."""
import json
import re


# Drop entire sensitive lines rather than guessing where a quoted value ends.
SENSITIVE = re.compile(
    r"secret|password|passwd|authorization\s*['\"]?\s*[:=]|\bbearer\b|cookie|"
    r"(?:access|session|security|refresh|\bid)[ _-]?(?:key|token)\b|access[_-]?key[_-]?id|"
    r"(?:user|device|auth|authorization|verification)[ _-]?code|code_verifier|"
    r"(?:api|private)[ _-]?key|x-amz-|[?&](?:code|state|token)=|"
    r"\b(?:token|code|state|signature|credentials|client_id|key)\s*['\"]?\s*[:=]|"
    r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|\b[A-Z0-9]{4}-[A-Z0-9]{4}\b|"
    r"-----BEGIN|[\u202a-\u202e\u2066-\u2069]", re.I)
URL = re.compile(r"(?i)\b(?:https?|socks5?)://[^\s'\"]+")
IDENTIFIER = re.compile(r"(?i)\barn:[^\s]+|(?<!\S)[^\s@]+@[^\s@]+|\d{12}|[A-Za-z0-9_+/=-]{40,}")
AWS_ERROR = re.compile(r"An error occurred \([\w.-]{1,80}\) when calling the \w{1,80} operation", re.I)


def stderr_summary(data):
    """Never call this with stdout: it may contain exported credentials."""
    if not data or not data.strip():
        return "AWS CLI 未返回标准错误信息"
    truncated = len(data) > 16384
    data = data[:16384]
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("gb18030", errors="replace")
    text = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", text)
    lines = []
    for line in text.splitlines():
        line = URL.sub("[链接已隐藏]", line)
        if SENSITIVE.search(line) or any(c in line for c in "{}"):
            # Even if the message contains a credential, retain the AWS error code and operation.
            match = AWS_ERROR.search(line)
            if not match:
                continue
            line = match[0] + " [详情已隐藏]"
        line = " ".join(IDENTIFIER.sub("[已隐藏]", line).split())
        if not line or not line.isprintable() or line == "[链接已隐藏]":
            continue
        lines.append(line)
    if not lines:
        return "AWS CLI 错误内容已隐藏"
    summary = " / ".join(lines[-3:])
    return summary[:500] + ("…" if len(summary) > 500 or truncated else "")


def exception_summary(exc):
    # Exception messages may include command arguments, local files or credential values.
    if isinstance(exc, json.JSONDecodeError):
        return f"AWS CLI 返回的 JSON 无效（第 {exc.lineno} 行，第 {exc.colno} 列）"
    if isinstance(exc, KeyError) and exc.args and exc.args[0] in (
            "Expiration", "AccessKeyId", "SecretAccessKey", "SessionToken", "Arn", "Account"):
        return f"AWS CLI 响应缺少字段 {exc.args[0]}"
    name = type(exc).__name__
    if isinstance(exc, OSError):
        if getattr(exc, "winerror", None) is not None:
            return f"{name} (WinError {exc.winerror})"
        if exc.errno is not None:
            return f"{name} (errno {exc.errno})"
    return name
