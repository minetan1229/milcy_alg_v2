"""tools.github_pr.api の GitHub REST API クライアント向け単体テスト。
ページネーション・リダイレクト制御・HTTP エラー整形と秘密マスクの境界値を検証する。
"""

from __future__ import annotations

import http.client
import io
import json
import urllib.error
import urllib.request
from email.message import Message

import pytest

from tools.github_pr.api import (
    _MAX_ERROR_BODY_CHARS,
    _MAX_ERROR_READ_BYTES,
    GitHubApiError,
    GitHubClient,
    _SameOriginRedirectHandler,
)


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
    handler = _SameOriginRedirectHandler(("https", "api.github.com", 443))
    req = urllib.request.Request("https://api.github.com/repos/o/r")
    with pytest.raises(GitHubApiError, match="cross-origin"):
        handler.redirect_request(
            req, None, 302, "Found", {}, "https://evil.example.com/steal"
        )
    with pytest.raises(GitHubApiError, match="Invalid port"):
        handler.redirect_request(
            req, None, 302, "Found", {}, "https://api.github.com:abc/path"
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


def test_http_error_truncates_json_dict_and_masks_boundary_token() -> None:
    token = "secret_boundary_token_1234567890"
    prefix_len = _MAX_ERROR_BODY_CHARS - 8
    long_msg = ("x" * prefix_len) + token + ("y" * 200)
    err_dict = _http_error(
        422,
        json.dumps({"message": long_msg, "errors": [{"field": "z" * 200}]}),
    )
    with pytest.raises(GitHubApiError) as exc_dict:
        GitHubClient(token, opener=FakeOpener([err_dict])).request_json("GET", "/p")
    dict_text = str(exc_dict.value)
    assert len(dict_text) <= len("GitHub API HTTP 422: ") + _MAX_ERROR_BODY_CHARS
    assert "secret_b" not in dict_text
    assert token not in dict_text

    err_raw = _http_error(500, ("a" * prefix_len) + token + ("b" * 200))
    with pytest.raises(GitHubApiError) as exc_raw:
        GitHubClient(token, opener=FakeOpener([err_raw])).request_json("GET", "/p")
    raw_text = str(exc_raw.value)
    assert len(raw_text) <= len("GitHub API HTTP 500: ") + _MAX_ERROR_BODY_CHARS
    assert "secret_b" not in raw_text
    assert token not in raw_text


def test_http_error_repeated_tokens_and_errors_only_and_rate_limit_suffix() -> None:
    token = "secret_repeat_token_abcdef123456"
    err_rep = _http_error(500, token * 100)
    with pytest.raises(GitHubApiError) as exc_rep:
        GitHubClient(token, opener=FakeOpener([err_rep])).request_json("GET", "/p")
    rep_text = str(exc_rep.value)
    assert "secret_r" not in rep_text
    assert token not in rep_text
    assert "***" in rep_text

    err_only = _http_error(
        429,
        json.dumps({"errors": [{"field": "x", "code": "invalid"}]}),
        headers={"Retry-After": "120"},
    )
    with pytest.raises(GitHubApiError) as exc_only:
        GitHubClient(token, opener=FakeOpener([err_only])).request_json("GET", "/p")
    only_text = str(exc_only.value)
    assert ":  (" not in only_text
    assert "GitHub API HTTP 429: (" in only_text
    assert "[rate_limit: retry_after=120]" in only_text


class _CountingBytesIO(io.BytesIO):
    def __init__(self, initial_bytes: bytes) -> None:
        super().__init__(initial_bytes)
        self.read_sizes: list[int | None] = []
        self.bytes_read = 0

    def read(self, size: int | None = -1) -> bytes:
        self.read_sizes.append(size)
        chunk = super().read(size)
        self.bytes_read += len(chunk)
        return chunk


def test_http_error_caps_oversized_read_and_masks_encoded_boundary_token() -> None:
    token = "secret/token+with=chars_987654321"
    encoded = "secret%2Ftoken%2Bwith%3Dchars_987654321"
    prefix_len = _MAX_ERROR_BODY_CHARS - 8
    huge_payload = ("x" * prefix_len) + encoded + ("z" * (_MAX_ERROR_READ_BYTES * 2))
    stream = _CountingBytesIO(huge_payload.encode("utf-8"))
    err_huge = urllib.error.HTTPError(
        "https://api.github.com/repos/o/r",
        502,
        "Error",
        Message(),
        stream,
    )
    with pytest.raises(GitHubApiError) as exc_huge:
        GitHubClient(token, opener=FakeOpener([err_huge])).request_json("GET", "/p")
    huge_text = str(exc_huge.value)
    assert len(huge_text) <= len("GitHub API HTTP 502: ") + _MAX_ERROR_BODY_CHARS
    assert stream.read_sizes == [_MAX_ERROR_READ_BYTES + 1]
    assert stream.bytes_read == _MAX_ERROR_READ_BYTES + 1
    assert stream.closed
    assert "secret%2" not in huge_text
    assert encoded not in huge_text
    assert "***" in huge_text

    exact_prefix = '{"message": "exact_ok", "pad": "'
    exact_suffix = '"}'
    pad_len = _MAX_ERROR_READ_BYTES - len(exact_prefix) - len(exact_suffix)
    err_exact = _http_error(422, exact_prefix + ("p" * pad_len) + exact_suffix)
    with pytest.raises(GitHubApiError) as exc_exact:
        GitHubClient(token, opener=FakeOpener([err_exact])).request_json("GET", "/p")
    assert str(exc_exact.value) == "GitHub API HTTP 422: exact_ok"


def test_get_paginated_validates_max_pages() -> None:
    opener = FakeOpener([])
    client = GitHubClient("tok", opener=opener)
    for bad_pages in (0, -1, False, True):
        with pytest.raises(ValueError, match="max_pages"):
            GitHubClient("tok", max_pages=bad_pages, opener=opener)
        with pytest.raises(ValueError, match="max_pages"):
            client.get_paginated("/p", max_pages=bad_pages)
    assert opener.requests == []


def test_http_error_truncates_and_masks_reason_fallback() -> None:
    token = "secret_reason_token_987654321"
    long_reason = ("r" * (_MAX_ERROR_BODY_CHARS - 4)) + token + ("q" * 200)
    err = urllib.error.HTTPError(
        "https://api.github.com/repos/o/r",
        503,
        long_reason,
        Message(),
        io.BytesIO(b""),
    )
    with pytest.raises(GitHubApiError) as exc_info:
        GitHubClient(token, opener=FakeOpener([err])).request_json("GET", "/p")
    text = str(exc_info.value)
    assert len(text) <= len("GitHub API HTTP 503: ") + _MAX_ERROR_BODY_CHARS
    assert "secret_r" not in text
    assert token not in text


def test_get_paginated_handles_case_insensitive_link_header() -> None:
    p1 = FakeResponse(
        json.dumps([{"id": 1}]).encode(),
        headers={"LINK": '<https://api.github.com/p?page=2>; rel="next"'},
    )
    p2 = FakeResponse(json.dumps([{"id": 2}]).encode())
    client = GitHubClient("tok", opener=FakeOpener([p1, p2]))
    assert client.get_paginated("/p") == [{"id": 1}, {"id": 2}]


def test_get_paginated_rejects_bool_max_items() -> None:
    client = GitHubClient("tok", opener=FakeOpener([]))
    for bad_max_items in (True, False):
        with pytest.raises(ValueError, match="max_items"):
            client.get_paginated("/p", max_items=bad_max_items)


@pytest.mark.parametrize(
    "bad_base",
    [
        "",
        "http://api.github.com",
        "https://",
        "https://user:pass@api.github.com",
        "https://@api.github.com",
        "https://api.github.com?foo=1",
        "https://api.github.com?",
        "https://api.github.com#frag",
        "https://api.github.com#",
        "https://api.github.com:abc",
        "https://api.github.com:99999",
        "https://api.github.com/foo bar",
        "https://api.github.com/\x00",
    ],
)
def test_client_rejects_invalid_api_base(bad_base: str) -> None:
    with pytest.raises(ValueError):
        GitHubClient("tok", api_base=bad_base, opener=FakeOpener([]))


def test_client_normalizes_default_https_port_for_origin_checks() -> None:
    p1 = FakeResponse(
        json.dumps([{"id": 1}]).encode(),
        headers={"Link": '<https://api.github.com:443/p?page=2>; rel="next"'},
    )
    p2 = FakeResponse(json.dumps([{"id": 2}]).encode())
    client = GitHubClient("tok", opener=FakeOpener([p1, p2]))
    assert client.get_paginated("/p") == [{"id": 1}, {"id": 2}]


def test_request_raw_catches_incomplete_read_http_exception_and_unicode_error() -> None:
    token = "pat_transport_secret_42"
    inc = http.client.IncompleteRead(f"partial-{token}".encode(), expected=100)
    with pytest.raises(GitHubApiError) as exc_inc:
        GitHubClient(token, opener=FakeOpener([inc])).request_json("GET", "/p")
    assert "incomplete response" in str(exc_inc.value)
    assert token not in str(exc_inc.value)
    assert "partial-" not in str(exc_inc.value)

    http_exc = http.client.RemoteDisconnected(f"closed for {token}")
    with pytest.raises(GitHubApiError) as exc_http:
        GitHubClient(token, opener=FakeOpener([http_exc])).request_json("GET", "/p")
    assert token not in str(exc_http.value)

    bad_utf8 = FakeResponse(b"\xff\xfe\xfd")
    with pytest.raises(GitHubApiError, match="UTF-8"):
        GitHubClient(token, opener=FakeOpener([bad_utf8])).request_json("GET", "/p")
