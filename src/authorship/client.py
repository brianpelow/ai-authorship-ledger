"""A minimal GitHub read client. Injected, so tests never touch the network."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

API = "https://api.github.com"


class GitHubClient:
    """Reads public GitHub data. Token optional but raises the rate limit."""

    def __init__(self, token: str | None = None, timeout: int = 25) -> None:
        self._token = token or os.environ.get("GITHUB_TOKEN") or None
        self._timeout = timeout

    def get(self, path: str):
        req = urllib.request.Request(API + path)
        req.add_header("Accept", "application/vnd.github+json")
        req.add_header("User-Agent", "ai-authorship-ledger")
        if self._token:
            req.add_header("Authorization", f"Bearer {self._token}")
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"HTTP {exc.code} for {path}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"network error for {path}: {exc.reason}") from exc
