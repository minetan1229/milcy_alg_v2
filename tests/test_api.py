from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from email.message import Message

import pytest

from tools.github_pr.api import GitHubApiError, GitHubClient, _SameOriginRedirectHandler


class FakeResponse:
    def __init__(
        self,
        body: bytes,
        *,
        status: int = 200,
        headers: dict[str, str] | None = None,
    ) -> None:
        self._body = body
        self.status = status
        self.headers = headers or {}

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None


class FakeOpener:
    def __init__(self, responses: list[FakeResponse | Exception]) -> None:
        self._responses = list(responses)
        self.requests: list[tuple[urllib.request.Request, float]] = []

    def open(
        self,
        fullurl: urllib.request.Request,
        data: object = None,
        timeout: float = 30.0,
    ) -> FakeResponse:
        self.requests.append((fullurl, timeout))
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _http_error(
    code: int, body: str, headers: dict[str, str] | None = None
) -> urllib.error.HTTPError:
    msg = Message()
    for k, v in (headers or {}).items():
        msg[k] = v
    return urllib.error.HTTPError(
        "https://api.github.com/repos/o/r",
        code,
        "Error",
        msg,
        io.BytesIO(body.encode("utf-8")),
    )


def test_request_json_handles_204_and_timeout() -> None:
    opener = FakeOpener([FakeResponse(b"", status=204)])
    client = GitHubClient("tok_123", timeout=12.5, opener=opener)
    assert client.request_json("DELETE", "/repos/o/r/issues/1") is None
    req, timeout = opener.requests[0]
    assert timeout == 12.5
    assert req.get_header("Authorization") == "Bearer tok_123"


def test_get_paginated_follows_next_and_guards_origin_and_cycles() -> None:
    page1 = FakeResponse(
        json.dumps([{"number": 1}]).encode(),
        headers={"Link": '<https://api.github.com/repos/o/r/pulls?page=2>; rel="next"'},
    )
    page2 = FakeResponse(json.dumps([{"number": 2}]).encode())
    client = GitHubClient("tok_123", opener=FakeOpener([page1, page2]))
    assert client.get_paginated("/repos/o/r/pulls") == [{"number": 1}, {"number": 2}]

    evil = FakeResponse(
        json.dumps([{"number": 1}]).encode(),
        headers={"Link": '<https://evil.example.com/pulls?page=2>; rel="next"'},
    )
    with pytest.raises(GitHubApiError, match="non-API origin"):
        GitHubClient("tok_123", opener=FakeOpener([evil])).get_paginated(
            "/repos/o/r/pulls"
        )

    loop_url = "https://api.github.com/repos/o/r/pulls?per_page=100"
    loop = FakeResponse(
        json.dumps([{"number": 1}]).encode(),
        headers={"Link": f'<{loop_url}>; rel="next"'},
    )
    with pytest.raises(GitHubApiError, match="cycle"):
        GitHubClient("tok_123", opener=FakeOpener([loop, loop])).get_paginated(
            "/repos/o/r/pulls"
        )


def test_http_error_masks_token_and_reports_rate_limit() -> None:
    token = "secret_pat_999"
    err = _http_error(
        429,
        json.dumps({"message": f"rate limit hit for {token}"}),
        headers={"Retry-After": "60"},
    )
    client = GitHubClient(token, opener=FakeOpener([err]))
    with pytest.raises(GitHubApiError) as exc_info:
        client.request_json("GET", "/repos/o/r/pulls")
    assert exc_info.value.status == 429
    assert exc_info.value.retry_after == "60"
    assert token not in str(exc_info.value)
    assert "retry_after=60" in str(exc_info.value)


def test_same_origin_redirect_handler_blocks_cross_origin() -> None:
    handler = _SameOriginRedirectHandler(("https", "api.github.com"))
    req = urllib.request.Request("https://api.github.com/repos/o/r")
    with pytest.raises(GitHubApiError, match="cross-origin"):
        handler.redirect_request(
            req, None, 302, "Found", {}, "https://evil.example.com/steal"
        )


def test_get_paginated_respects_max_pages() -> None:
    p1 = FakeResponse(
        json.dumps([{"id": 1}]).encode(),
        headers={"Link": '<https://api.github.com/p?page=2>; rel="next"'},
    )
    p2 = FakeResponse(
        json.dumps([{"id": 2}]).encode(),
        headers={"Link": '<https://api.github.com/p?page=3>; rel="next"'},
    )
    client = GitHubClient("tok", max_pages=1, opener=FakeOpener([p1, p2]))
    with pytest.raises(GitHubApiError, match="Pagination limit"):
        client.get_paginated("/p")


def test_http_error_non_json_and_lowercase_headers_and_urlerror_masking() -> None:
    token = "pat_err_secret_77"
    err_html = _http_error(
        403,
        f"<html>rate limit {token}</html>",
        headers={"retry-after": "15", "x-ratelimit-remaining": "0"},
    )
    with pytest.raises(GitHubApiError) as exc_info:
        GitHubClient(token, opener=FakeOpener([err_html])).request_json("GET", "/p")
    assert exc_info.value.retry_after == "15"
    assert token not in str(exc_info.value)
    assert "retry_after=15" in str(exc_info.value)

    url_err = urllib.error.URLError(f"proxy refused {token}")
    with pytest.raises(GitHubApiError) as exc_url:
        GitHubClient(token, opener=FakeOpener([url_err])).request_json("GET", "/p")
    assert token not in str(exc_url.value)

    bad_json = FakeResponse(b"not-json")
    with pytest.raises(GitHubApiError, match="invalid JSON"):
        GitHubClient(token, opener=FakeOpener([bad_json])).request_json("GET", "/p")


def test_get_paginated_max_items_stops_early_and_validates_timeout() -> None:
    p1 = FakeResponse(
        json.dumps([{"id": 1}, {"id": 2}, {"id": 3}]).encode(),
        headers={"Link": '<https://api.github.com/p?page=2>; rel="next"'},
    )
    opener = FakeOpener([p1])
    client = GitHubClient("tok", max_pages=1, opener=opener)
    assert client.get_paginated("/p", max_items=2) == [{"id": 1}, {"id": 2}]
    assert len(opener.requests) == 1

    for bad_timeout in (0.0, -5.0, float("nan"), float("inf")):
        with pytest.raises(ValueError, match="timeout"):
            GitHubClient("tok", timeout=bad_timeout, opener=FakeOpener([]))


def test_get_paginated_validates_max_pages() -> None:
    opener = FakeOpener([])
    client = GitHubClient("tok", opener=opener)
    for bad_pages in (0, -1, False, True):
        with pytest.raises(ValueError, match="max_pages"):
            GitHubClient("tok", max_pages=bad_pages, opener=opener)
        with pytest.raises(ValueError, match="max_pages"):
            client.get_paginated("/p", max_pages=bad_pages)
    assert opener.requests == []
