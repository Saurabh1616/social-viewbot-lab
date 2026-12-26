"""Keeps the automation engine on this machine.

There is no override. The target must be a loopback address *and* answer with
the lab's own marker, and every browser context drops requests that leave the
target origin.
"""

from __future__ import annotations

import json
import urllib.request
from urllib.parse import urlsplit

MARKER = "social-viewbot-lab"

# Second line of defence: Chromium cannot resolve any other host name.
CHROMIUM_ARGS = [
    "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1",
    "--autoplay-policy=no-user-gesture-required",
]


class TargetNotAllowed(ValueError):
    """The configured target is not the local mock platform."""


def require_loopback(url: str) -> str:
    """Return the target's origin, or raise if it is not on this machine."""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as exc:
        raise TargetNotAllowed(f"Invalid target URL: {exc}") from exc
    if parts.scheme != "http" or parts.username or parts.password:
        raise TargetNotAllowed("The target must be a plain http:// URL without credentials.")
    # Only these spellings: no DNS lookups, so nothing can be re-pointed later.
    if parts.hostname not in {"127.0.0.1", "localhost"}:
        raise TargetNotAllowed(
            f"“{parts.hostname}” is not this machine. Experiments only run against the "
            "mock platform on localhost."
        )
    return f"http://{parts.hostname}" + (f":{port}" if port else "")


def is_same_origin(url: str, origin: str) -> bool:
    if url.startswith(("data:", "blob:", "about:")):
        return True
    try:
        return require_loopback(url) == origin
    except TargetNotAllowed:
        return False


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def verify_mock_platform(origin: str, timeout: float = 5) -> None:
    """Confirm the server at `origin` is the lab's mock platform."""
    require_loopback(origin)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)
    try:
        with opener.open(f"{origin}/mock/health", timeout=timeout) as response:
            payload = json.loads(response.read(4096))
    except (OSError, ValueError) as exc:
        raise TargetNotAllowed(f"No mock platform answered at {origin}: {exc}") from exc
    if not isinstance(payload, dict) or payload.get("mock_platform") != MARKER:
        raise TargetNotAllowed(f"The server at {origin} is not the lab's mock platform.")

