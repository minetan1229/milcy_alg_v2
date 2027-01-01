"""GitHub REST API client built strictly on urllib.request."""

from __future__ import annotations

import http.client
import json
import math
import re
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Mapping
from typing import Any, Protocol

from .auth import mask_secrets

DEFAULT_API_BASE = "https://api.github.com"
DEFAULT_TIMEOUT_SECONDS = 30.0
DEFAULT_MAX_PAGES = 20
DEFAULT_PER_PAGE = 100
USER_AGENT = "milcy-alg-v2-pr-ops/1.0"
_NEXT_LINK_RE = re.compile(r'<([^>]+)>\s*;\s*rel="next"')
_MAX_ERROR_BODY_CHARS = 400
_MAX_ERROR_READ_BYTES = 65536


class GitHubApiError(RuntimeError):
    """Raised when a GitHub API request fails or returns an error status."""

    def __init__(
        self,
        message: str,
        *,
        status: int | None = None,
        retry_after: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


class HttpResponse(Protocol):
    """Minimal response interface returned by urllib opener."""

    status: int
    headers: Mapping[str, str]

    def read(self) -> bytes: ...
    def __enter__(self) -> HttpResponse: ...
    def __exit__(self, *args: object) -> None: ...


class UrlOpener(Protocol):
    """Injectable opener interface for urllib.request."""

    def open(
        self,
        fullurl: urllib.request.Request,
        data: Any = ...,
        timeout: float = ...,
    ) -> Any: ...


def _origin(url: str) -> tuple[str, str, int]:
    parsed = urllib.parse.urlsplit(url)
    scheme = parsed.scheme.lower()
    hostname = (parsed.hostname or "").lower()
    if (
        not scheme
        or not hostname
        or parsed.username is not None
        or parsed.password is not None
        or "@" in parsed.netloc
    ):
        raise GitHubApiError("Invalid or unsafe URL origin.")
    try:
        port = parsed.port
    except ValueError as exc:
        raise GitHubApiError("Invalid port in URL.") from exc
    if port is not None:
        effective_port = port
    elif scheme == "https":
        effective_port = 443
    elif scheme == "http":
        effective_port = 80
    else:
        raise GitHubApiError("Unsupported URL scheme.")
    return scheme, hostname, effective_port


def _validate_api_base(api_base: str) -> tuple[str, tuple[str, str, int]]:
    if (
        not api_base
        or any(ch.isspace() or ord(ch) < 0x20 or ch == "\x7f" for ch in api_base)
        or "?" in api_base
        or "#" in api_base
    ):
        raise ValueError(
            "api_base must be a clean https URL without whitespace, "
            "control characters, query, or fragment."
        )
    parsed = urllib.parse.urlsplit(api_base)
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError("api_base contains an invalid port.") from exc
    hostname = (parsed.hostname or "").lower()
    if (
        parsed.scheme.lower() != "https"
        or not hostname
        or parsed.username is not None
        or parsed.password is not None
        or "@" in parsed.netloc
    ):
        raise ValueError(
            "api_base must use https with a valid hostname and no userinfo."
        )
    if port is not None and not (1 <= port <= 65535):
        raise ValueError("api_base port must be between 1 and 65535.")
    cleaned = api_base.rstrip("/")
    return cleaned, ("https", hostname, port or 443)


class _SameOriginRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(self, allowed_origin: tuple[str, str, int]) -> None:
        self._allowed_origin = allowed_origin

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> urllib.request.Request | None:
        if _origin(newurl) != self._allowed_origin:
            raise GitHubApiError(
                f"Blocked cross-origin redirect (HTTP {code}).", status=code
            )
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _extract_next_url(link_header: str | None) -> str | None:
    if not link_header:
        return None
    match = _NEXT_LINK_RE.search(link_header)
    return match.group(1) if match else None


def _format_http_error(exc: urllib.error.HTTPError, token: str) -> GitHubApiError:
    raw_bytes = b""
    try:
        raw_bytes = exc.read(_MAX_ERROR_READ_BYTES + 1)
    except (OSError, http.client.HTTPException):
        raw_bytes = b""
    finally:
        exc.close()
    oversized = len(raw_bytes) > _MAX_ERROR_READ_BYTES
    raw_body = (
        raw_bytes[:_MAX_ERROR_READ_BYTES].decode("utf-8", errors="replace")
        if raw_bytes
        else ""
    )
    detail = ""
    if raw_body:
        if oversized:
            detail = raw_body
        else:
            try:
                parsed = json.loads(raw_body)
                if isinstance(parsed, dict):
                    msg = str(parsed.get("message", "")).strip()
                    errors = parsed.get("errors")
                    if msg and errors:
                        detail = f"{msg} ({errors})"
                    elif errors:
                        detail = f"({errors})"
                    else:
                        detail = msg
                else:
                    detail = raw_body
            except json.JSONDecodeError:
                detail = raw_body
    if detail:
        detail = mask_secrets(detail, token)[:_MAX_ERROR_BODY_CHARS]

    headers: dict[str, str] = (
        {k.lower(): v for k, v in exc.headers.items()}
        if exc.headers is not None
        else {}
    )
    retry_after = headers.get("retry-after")
    rate_reset = headers.get("x-ratelimit-reset")
    rate_rem = headers.get("x-ratelimit-remaining")
    suffix = ""
    if exc.code in (403, 429) and (retry_after or rate_rem == "0"):
        hint = (
            f"retry_after={retry_after}" if retry_after else f"reset={rate_reset or ''}"
        )
        suffix = f" [rate_limit: {hint}]"

    summary = detail or mask_secrets(str(exc.reason), token)[:_MAX_ERROR_BODY_CHARS]
    text = f"GitHub API HTTP {exc.code}: {summary}{suffix}"
    return GitHubApiError(
        mask_secrets(text, token), status=exc.code, retry_after=retry_after
    )


class GitHubClient:
    """Thin urllib.request client for GitHub REST API v3."""

    def __init__(
        self,
        token: str,
        *,
        api_base: str = DEFAULT_API_BASE,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        max_pages: int = DEFAULT_MAX_PAGES,
        opener: UrlOpener | None = None,
    ) -> None:
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout must be a finite number > 0.")
        if isinstance(max_pages, bool) or max_pages < 1:
            raise ValueError("max_pages must be >= 1.")
        cleaned_base, allowed_origin = _validate_api_base(api_base)
        self._token = token
        self._api_base = cleaned_base
        self._allowed_origin = allowed_origin
        self._timeout = timeout
        self._max_pages = max_pages
        if opener is not None:
            self._opener: UrlOpener = opener
        else:
            self._opener = urllib.request.build_opener(
                _SameOriginRedirectHandler(self._allowed_origin)
            )

    def _build_url(
        self, path_or_url: str, params: Mapping[str, str | int] | None
    ) -> str:
        if path_or_url.startswith(("http://", "https://")):
            if _origin(path_or_url) != self._allowed_origin:
                raise GitHubApiError("Refused request to non-API origin.")
            base_url = path_or_url
        else:
            path = path_or_url if path_or_url.startswith("/") else f"/{path_or_url}"
            base_url = f"{self._api_base}{path}"
        if not params:
            return base_url
        query = urllib.parse.urlencode(params)
        sep = "&" if "?" in base_url else "?"
        return f"{base_url}{sep}{query}"

    def _request_raw(
        self,
        method: str,
        path_or_url: str,
        *,
        payload: Mapping[str, Any] | None = None,
        params: Mapping[str, str | int] | None = None,
    ) -> tuple[Any, Mapping[str, str]]:
        url = self._build_url(path_or_url, params)
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {
            "Authorization": f"Bearer {self._token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": USER_AGENT,
        }
        if data is not None:
            headers["Content-Type"] = "application/json; charset=utf-8"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with self._opener.open(req, timeout=self._timeout) as resp:
                raw = resp.read()
                resp_headers = dict(resp.headers.items())
                if resp.status == 204 or not raw:
                    return None, resp_headers
                return json.loads(raw.decode("utf-8")), resp_headers
        except urllib.error.HTTPError as exc:
            raise _format_http_error(exc, self._token) from None
        except urllib.error.URLError as exc:
            safe = mask_secrets(f"GitHub API network error: {exc.reason}", self._token)
            raise GitHubApiError(safe) from None
        except http.client.IncompleteRead as exc:
            safe = mask_secrets(
                f"GitHub API incomplete response ({len(exc.partial)} bytes read).",
                self._token,
            )
            raise GitHubApiError(safe) from None
        except (http.client.HTTPException, OSError) as exc:
            safe = mask_secrets(
                f"GitHub API transport error ({type(exc).__name__}): {exc}",
                self._token,
            )
            raise GitHubApiError(safe) from None
        except UnicodeDecodeError as exc:
            safe = mask_secrets(
                f"GitHub API invalid UTF-8 response: {exc.reason}", self._token
            )
            raise GitHubApiError(safe) from None
        except json.JSONDecodeError as exc:
            safe = mask_secrets(f"GitHub API invalid JSON: {exc.msg}", self._token)
            raise GitHubApiError(safe) from None

    def request_json(
        self,
        method: str,
        path_or_url: str,
        *,
        payload: Mapping[str, Any] | None = None,
        params: Mapping[str, str | int] | None = None,
    ) -> Any:
        """Send a single JSON request and return decoded JSON or None."""
        body, _ = self._request_raw(method, path_or_url, payload=payload, params=params)
        return body

    def get_paginated(
        self,
        path: str,
        *,
        params: Mapping[str, str | int] | None = None,
        max_pages: int | None = None,
        max_items: int | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch paginated list items with origin, cycle, page, and item guards."""
        limit = self._max_pages if max_pages is None else max_pages
        if isinstance(limit, bool) or limit < 1:
            raise ValueError("max_pages must be >= 1.")
        if max_items is not None and (isinstance(max_items, bool) or max_items < 1):
            raise ValueError("max_items must be >= 1.")
        merged_params: dict[str, str | int] = {"per_page": DEFAULT_PER_PAGE}
        if params:
            merged_params.update(params)

        next_url: str | None = self._build_url(path, merged_params)
        visited: set[str] = set()
        items: list[dict[str, Any]] = []
        pages = 0

        while next_url is not None:
            if pages >= limit:
                raise GitHubApiError(f"Pagination limit exceeded ({limit} pages).")
            if next_url in visited:
                raise GitHubApiError("Pagination cycle detected.")
            visited.add(next_url)
            body, resp_headers = self._request_raw("GET", next_url)
            if not isinstance(body, list):
                raise GitHubApiError("Expected list response for paginated endpoint.")
            if not body:
                break
            items.extend(body)
            if max_items is not None and len(items) >= max_items:
                return items[:max_items]
            pages += 1
            link_header = next(
                (v for k, v in resp_headers.items() if k.lower() == "link" and v),
                None,
            )
            next_url = _extract_next_url(link_header)
        return items
