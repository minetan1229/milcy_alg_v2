"""tools.github_pr.auth の認証トークン読込・マスキング向け単体テスト。
環境変数優先順位・Basic 認証値生成・複数エンコード形式の秘密マスクを検証する。
"""

from __future__ import annotations

import base64
import urllib.parse

import pytest

from tools.github_pr.auth import (
    build_basic_auth_value,
    load_github_token,
    mask_secrets,
)


def test_load_github_token_default_and_fallback() -> None:
    env_both = {"GITHUB_TOKEN": "tok_a", "GH_TOKEN": "tok_b"}
    assert load_github_token(environ=env_both) == "tok_a"
    assert (
        load_github_token(environ={"GITHUB_TOKEN": "", "GH_TOKEN": "tok_b"}) == "tok_b"
    )
    assert load_github_token(environ={"GH_TOKEN": "tok_b"}) == "tok_b"


def test_load_github_token_explicit_env_no_fallback() -> None:
    env = {"CUSTOM_PAT": "tok_c", "GH_TOKEN": "tok_b"}
    assert load_github_token("CUSTOM_PAT", environ=env) == "tok_c"
    with pytest.raises(ValueError, match="CUSTOM_PAT"):
        load_github_token("CUSTOM_PAT", environ={"GH_TOKEN": "tok_b"})


@pytest.mark.parametrize("bad_value", ["", "   ", "abc\ndef", "abc\rdef", "abc\x00def"])
def test_load_github_token_rejects_invalid_values(bad_value: str) -> None:
    with pytest.raises(ValueError) as exc_info:
        load_github_token("CUSTOM_PAT", environ={"CUSTOM_PAT": bad_value})
    if bad_value.strip():
        assert bad_value not in str(exc_info.value)


def test_mask_secrets_redacts_all_encoded_variants() -> None:
    token = "pat_secret+value/123=="
    basic_b64 = build_basic_auth_value(token)
    raw_b64 = base64.b64encode(token.encode()).decode("ascii")
    raw_url_b64 = base64.urlsafe_b64encode(token.encode()).decode("ascii").rstrip("=")
    url_quoted = urllib.parse.quote(token, safe="")
    sample = (
        f"raw={token} basic={basic_b64} b64={raw_b64} "
        f"u64={raw_url_b64} url={url_quoted}"
    )

    masked = mask_secrets(sample, token)
    for leaked in (token, basic_b64, raw_b64, raw_url_b64, url_quoted):
        assert leaked not in masked
    assert masked == "raw=*** basic=*** b64=*** u64=*** url=***"


def test_mask_secrets_empty_inputs() -> None:
    assert mask_secrets("", "secret") == ""
    assert mask_secrets("plain", "") == "plain"
