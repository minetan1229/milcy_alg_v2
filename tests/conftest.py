"""pytest 実行時にリポジトリルートを sys.path へ追加する共通設定。
tools パッケージの直接 import 解決を全テスト配下へ提供する。
"""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)
