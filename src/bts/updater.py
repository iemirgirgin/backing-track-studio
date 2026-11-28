"""Read-only GitHub release check (never downloads or installs updates)."""

from __future__ import annotations

import json
import logging
import urllib.request
from dataclasses import dataclass

from packaging.version import InvalidVersion, Version

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ReleaseInfo:
    version: str
    html_url: str
    body: str


def check_latest(repo: str, current: str, timeout: float = 5.0) -> ReleaseInfo | None:
    """Check GitHub releases/latest for a newer version. Never downloads or writes files."""
    clean_repo = repo.strip().strip("/")
    if not clean_repo or "/" not in clean_repo:
        return None

    url = f"https://api.github.com/repos/{clean_repo}/releases/latest"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": f"BackingTrackStudio/{current}",
            "Accept": "application/vnd.github+json",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
        data = json.loads(raw)
        if not isinstance(data, dict):
            return None
        tag = str(data.get("tag_name") or "").strip().lstrip("vV")
        html_url = str(data.get("html_url") or "").strip()
        body = str(data.get("body") or "").strip()
        if not tag or not html_url:
            return None
        if Version(tag) > Version(current.strip().lstrip("vV")):
            return ReleaseInfo(version=tag, html_url=html_url, body=body)
        return None
    except (InvalidVersion, OSError, ValueError, TypeError) as exc:
        logger.debug("Update check failed: %s", exc)
        return None
    except Exception as exc:
        logger.debug("Unexpected update check error: %s", exc)
        return None
