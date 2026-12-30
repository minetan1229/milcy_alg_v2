# `tools/verify.py`・`verify-ci`（`CI-1`）実装計画書（v3）

- **位置づけ**: 非規範の実装計画書（Phase 0 / `CI-1` 実装エージェント向け実行仕様）
- **改訂履歴**:
  - v2: Round 1 独立監査 6 観点の P0/P1/P2 指摘を反映
  - v3: Round 2 独立監査 6 観点（4/6 PASS）の残存 P1（物理 2 件・設計 2 件）および P2 指摘を全面反映
- **規範正本**:
  - [docs/要件定義/01_scope_and_roadmap.md](../要件定義/01_scope_and_roadmap.md)（`REQ-SCP-004`, `REQ-SCP-007`）
  - [docs/要件定義/06_data_operations_security.md](../要件定義/06_data_operations_security.md#req-ops-007)（`REQ-OPS-007`）
  - [docs/要件定義/acceptance_checklist.md](../要件定義/acceptance_checklist.md)（L10 Phase 0 移行チェックリスト）
  - [docs/要件定義/traceability_matrix.md](../要件定義/traceability_matrix.md) / [docs/要件定義/calibration_parameters.md](../要件定義/calibration_parameters.md)
  - [.agents/projects.md](../../.agents/projects.md) / [CONTRIBUTING.md](../../CONTRIBUTING.md) / [pyproject.toml](../../pyproject.toml) / [AGENTS.md](../../AGENTS.md)

---

## 1. 目的・前提条件・スコープ境界（2W1H）

### 1.1 Why（背景・目的）
`REQ-OPS-007` に基づき、AI エージェントや開発者が規約ドキュメントを読まない場合でも、秘密漏洩・改行/移植性破綻・規範文書の不整合・ロック対象の無承認変更・テスト形骸化・物理境界違反を PR マージ前に機械的に遮断する単一検証エントリポイント（`tools/verify.py`）および GitHub Actions CI（`.github/workflows/verify.yml`）を導入する。

### 1.2 前提依存関係と適用順序（重要: PAT 権限分離）
1. **`RS-1`（先行前提）**: `master` Ruleset で direct/force push 禁止、Secret Scanning / Push Protection が有効であること。
2. **`AGENTS.md` 修復 PR（PR #8 相当）の先行マージ必須**: 現行 `master`（`f18be40` 時点）の `AGENTS.md` には CRLF 改行と未記入プレースホルダ `[このリポジトリの実行コマンドを記入]`（5 行目）が残存している。`CI-1` の初回 green 確認は、`AGENTS.md` 修復 PR マージ後に実施する。
3. **Commit 1〜10 と `.github/workflows/verify.yml` の push 権限分離（P0 対策）**:
   - AI 用 fine-grained PAT は `contents:write` + `pull_requests:write` のみ（`workflows:write` なし）であるため、`.github/workflows/verify.yml` を含むコミットの push は GitHub により拒否される。
   - **Commit 1〜10（`tools/`, `pyproject.toml`, `uv.lock`, `tests/`）** を AI PAT で作成・push し、**Commit 11（`.github/workflows/verify.yml`）** はオーナー個人の別認証（`workflow` スコープを持つローカル credential / `gh auth login -s workflow` または GitHub Web UI）で追加・push する。
   - **AI PAT へ `workflows:write` を付与することは権限分離原則違反のため禁止する。**
4. **既存 `tools/` ツールとの共存**: 先行 PR（例: `tools/pr_ops.py`）が `master` にマージ済みの場合、`tools/`・`tests/` 配下のファイルは `ruff` および `pytest` の検査対象へ自然に包含される。
5. **後続タスク（`CI-1` 受入条件外）**:
   - `RS-2`（`master` 上で `verify-ci` の初回 green 確認後に `master` Ruleset へ必須ステータスチェック `verify-ci` を追加）。
   - `.agents/projects.md` の CI 契約文言（`--locked`・`--timings`・`workflow_dispatch`）の同期更新。

### 1.3 スコープ境界（`acceptance_checklist.md` L10 との完全整合）
- **In Scope（Phase 0 / `CI-1` で実装＋故意違反 fixture 自己テスト稼働確認）**:
  - `tools/verify.py`・`tools/verify_policy.json`・`tools/verify_checks/` パッケージ（純 Python 3.12 標準ライブラリのみ）
  - `.github/workflows/verify.yml`（`verify-ci`・オーナー別認証で配置）
  - `pyproject.toml` 開発依存（`pytest`, `ruff`、`[dependency-groups] dev`）＋ `uv.lock` ＋ `[tool.pytest.ini_options] pythonpath = ["tools"]`
  - **単方向依存 AST 検査器**（`physics_guards.py`）＋違反サンプル fixture 自己テスト
  - **はりぼて禁止 AST 検査器**（`physics_guards.py`、`typing.Protocol`/`@abstractmethod`/`@overload`/`*.pyi` 除外）＋違反サンプル fixture 自己テスト
  - **軽量ネガティブ物理テスト契約スイート**（`tests/test_physics_negative_contract.py`、必須 9 ケースをテスト内リファレンス検証関数で実際に実行・アサートする非空テスト）
  - 全検査モジュールの違反サンプル fixture 自己テスト（`tests/test_verify_*.py`）
- **Out of Scope（境界 1 以降で段階有効化）**:
  - 物理カーネル（C++20/CUDA）のコンパイルビルド・コンパイラフラグ検証・`#include` 単方向依存検査
  - Python＋C++20/CUDA 推移的依存 SPDX 自動検査（`CI-1` の `uv.lock` には開発依存 `pytest`/`ruff` のみのため、本番ランタイム依存導入の境界 1 で全面有効化。Phase 0 の `pytest`/`ruff` はライセンス目視確認のみ）
  - 3 点ロックの無承認変更 CI ブロック本有効化（Phase 0 は空疎通・検知報告、`--enforce-lock` でブロック検証可能）
  - Git 履歴全体の秘密スキャン（`content_scan.py` は作業ツリー / `HEAD` のみを高速スキャンし、履歴スキャンは GitHub Secret Scanning / Push Protection を一次防波堤とする）
  - `holdout_final` の Read アクセス監査・クエリ予算・`calibrated` 以外からの CLI Fail-Closed 拒否（境界 3-a/3-c。ただし Phase 0 からリポジトリ内混入禁止トリップワイヤーを常時有効）
  - `RS-2` GitHub Ruleset への必須チェック登録

### 1.4 規範要件・規約トレーサビリティ表

| 規範・規約 | 対応する本計画書の要素 | 有効化段階 |
| --- | --- | --- |
| `REQ-OPS-007 (1)`（基本品質・文書・高速モード・Fail-on-Flake） | Stage 0〜6、`fetch-depth: 0`、厳密 TBD 許可リスト、外部 URL 非ブロッキング、`docs_fast` 除外条件 | Phase 0 |
| `REQ-OPS-007 (2)`（3 点ロック・権限分離・`holdout_final` 遮断） | Stage 1 `governance_lock.py`、PAT 分離、バイパス禁止、`verify_policy.json`、トリップワイヤー | Phase 0（空疎通＋混入禁止）→ 境界 1/3-a/3-c |
| `REQ-OPS-007 (3)`（テスト健全性・はりぼて・ネガティブ検証） | Stage 5 `skip`/`xfail` AST・`physics_guards.py`、Stage 6 件数/削除検査、9 種契約テスト | Phase 0（検査器＋契約テスト）→ 境界 1（本番常時適用） |
| `REQ-SCP-004`（構造分離 5 原則・Fail Fast・はりぼて禁止） | `physics_guards.py`（単方向依存＋はりぼて禁止）、DI・純粋関数設計、終了コード `2` Fail Fast | Phase 0（検査器＋自己テスト）→ 境界 1（`src/` 適用） |
| `REQ-SCP-007`（SPDX・Eigen 直接依存禁止） | `pyproject.toml` ランタイム依存 0 維持、トリップワイヤーによるネイティブ混入検知 | 境界 1（C++20/CUDA＋ランタイム依存導入時） |
| `REQ-PHY-001`〜`005` / `CAL-001`〜`003` | Point 1/2 保護パターン、`calibration_parameters.md` `what_tbd` 免除、9 種ネガティブ契約テスト | Phase 0（保護・免除・契約）→ 境界 1/3-a/3-c |
| `CONTRIBUTING.md`（2W1H・`snake_case`・ISO8601 UTC・LF・UTF-8 BOM無・ruff） | Stage 2/3 検査、`models.py` スキーマ、JSON 出力、`pyproject.toml` 準拠 | Phase 0 |
| `AGENTS.md`（1 コミット 1 変更理由・DI/SRP・はりぼて禁止・サーキットブレーカー） | Section 2 アーキテクチャ、Section 8 コミット分割（11 コミット） | Phase 0 |

### 1.5 段階有効化マトリクス（`tools/verify_policy.json` 単一信頼源）

| 項目 | `phase_0`（本計画） | `boundary_1`（境界 1 出口） | `boundary_3a`（境界 3-a 出口） | `boundary_3c`（境界 3-c 出口） |
| --- | --- | --- | --- | --- |
| 基本品質・秘密・文書・テスト健全性 | 常時 FAIL | 常時 FAIL | 常時 FAIL | 常時 FAIL |
| 物理単方向依存 / はりぼて AST | 自己テスト FAIL（`src/` 混入はトリップワイヤー FAIL） | 本番 `src/`＋C++ `#include` 常時 FAIL | 常時 FAIL | 常時 FAIL |
| 軽量ネガティブ物理テスト（9 種） | 契約スイート FAIL（テスト内検証関数） | 実物理カーネル接続（`mock=False`）常時 FAIL | 常時 FAIL | 常時 FAIL |
| 3 点ロック ①（物理カーネル境界） | 検知ログのみ（空疎通） | CI ブロック（人間専用承認証跡必須） | 同左 | 同左 |
| 3 点ロック ②（不変基準・CI・統治・規範） | 検知ログのみ（空疎通） | CI ブロック（校正定数以外） | 校正定数も凍結ブロック | 同左 |
| 3 点ロック ③（`holdout_final`） | リポジトリ混入トリップワイヤー即 FAIL | 同左 | Read 監査・クエリ予算・CLI Fail-Closed | リポジトリ外物理隔離（混入即 FAIL 維持） |

- **自己解除防止ルール（本番限定・実カーネル接続強制）**:
  - `tools/verify_policy.json` の `gate_phase` を `boundary_1` 以上へ引き上げる際は、フラグ変更だけでなく以下を Fail-Closed 条件として強制する:
    1. `physics_guards.py` の `evaluated_count` が **`tests/`・fixture を除外した本番コード（`src/physics/**`, `cpp/**`, `cuda/**`）で 1 件以上** であり、かつ PASS していること。
    2. ネガティブ物理テスト必須 9 ケースが **実物理カーネル接続モード（`mock=False` / 本番モジュール import 必須）で 9/9 件すべて期待エラー終了を検証完了** していること。

---

## 2. アーキテクチャと設計原則

- **純 Python 3.12 標準ライブラリ中心**: `tools/verify.py`・`tools/verify_checks/*.py` は外部パッケージに依存しない（`ruff`・`pytest`・`git` は共通 `CommandRunner` 経由で引数リスト実行）。
- **シェル・ロケール・OS 非依存**: `shell=True` 禁止、POSIX 専用コマンド（`grep`, `find`, `awk` 等）禁止。全 Git 呼出に `-c core.quotepath=false` と `-z`（NUL 区切り）を強制し、日本語パス（`docs/要件定義/...`）を正確に扱う。Python 3.12 必須（`requires-python = ">=3.12,<3.13"`、`os.path.isjunction` 使用前提）。
- **DI と SRP**: `tools/verify_checks/runner.py` に `CommandRunner` `Protocol` と tz-aware UTC 時刻プロバイダ（`Callable[[], datetime]`、`datetime.now(UTC)`）を定義し、各チェック関数へ注入する。タイムスタンプ出力には `.isoformat()`、`expires` 期限比較には `.date()` を用いる。`FileNotFoundError` / `TimeoutExpired` の終了コード `2` マッピングを `runner.py` へ集約する。
- **import 経路の一本化**: `[tool.pytest.ini_options]` に `pythonpath = ["tools"]` を設定し、`python tools/verify.py` と `pytest` の双方で `verify_checks.*` import を統一する。

### 2.1 ディレクトリ・ファイル構成

```text
.github/
  workflows/
    verify.yml                      # CI 契約（name: verify-ci、オーナー別認証で配置）
tools/
  verify.py                         # 単一エントリポイント CLI・パイプライン実行
  verify_policy.json                # 段階状態（gate_phase）とロック/許可リスト定義（SSoT）
  verify_checks/
    __init__.py
    models.py                       # @dataclass(frozen=True, slots=True) の flat 型定義
    runner.py                       # CommandRunner Protocol・UTC datetime DI・exit 2 集約
    git_diff.py                     # Stage 0: 変更集合取得・docs_fast 判定（-c core.quotepath=false -z）
    governance_lock.py              # Stage 1: 3 点ロック検知＆トリップワイヤー（最軽量・メモリのみ）
    path_hygiene.py                 # Stage 2: symlink/junction・NFC+casefold 衝突・Windows 互換パス検査
    content_scan.py                 # Stage 3: シングルパス（git check-attr 統合）LF/BOM/絶対パス/秘密検査
    docs_integrity.py               # Stage 4: ID 動的照合・DAG・リンク/アンカー・TBD 厳密許可リスト
    physics_guards.py               # Stage 5: 単方向依存 AST・はりぼて AST（Protocol 等除外）
    code_quality.py                 # Stage 5/6: ruff・AST skip/xfail・ベース比較・pytest JSON フック実行
    _pytest_json_hook.py            # Stage 6: pytest -p プラグイン（収集件数/結果 JSON 出力）
tests/
  test_verify_git_diff.py
  test_verify_governance_lock.py
  test_verify_path_hygiene.py
  test_verify_content_scan.py
  test_verify_docs_integrity.py
  test_verify_physics_guards.py
  test_verify_code_quality.py
  test_verify_cli_e2e.py
  test_physics_negative_contract.py # 必須 9 ケースの軽量ネガティブ物理テスト契約スイート
```

---

## 3. CLI・終了コード・出力契約

### 3.1 コマンド・オプション表
- 標準実行: `python tools/verify.py`（CI: `uv run --no-cache --locked python tools/verify.py --timings`）

| オプション | 既定値 | 用途（CI / ローカル） |
| --- | --- | --- |
| `--mode {auto,full,docs}` | `auto` | `auto`: 差分判定に従い `docs_fast` / `full` を選択。`full`: Stage 0〜6 強制実行。`docs`: `docs_fast` 条件充足時のみ高速モード |
| `--base-ref <git_ref>` | 自動解決 | 差分比較ベース参照。未指定時は `GITHUB_BASE_REF` → `origin/<GITHUB_BASE_REF>` → `<GITHUB_BASE_REF>` → `origin/master` → `master` の順で `git rev-parse --verify` 確認 |
| `--root <path>` | リポルート自動 | テスト DI 用のリポジトリルートパス |
| `--json` | `false` | flat な `snake_case` JSON を標準出力（`generated_at_utc` は ISO8601 UTC） |
| `--enforce-lock` | `false` | 3 点編集ロックを強制ブロックモードで実行（自己テスト・故意違反検証用） |
| `--timings` | `false` | ステージ別所要時間（ms）サマリを標準エラーへ出力（終了コードに影響なし） |

### 3.2 終了コード（3 区分）と Fail-Fast 挙動
- `0`: 実行対象の全ステージが PASS。
- `1`: いずれかのステージで検証違反（FAIL）を検出（最初の FAIL ステージ完了時点で即停止）。
- `2`: 実行前提エラー（不正引数、`--root` 非存在、`ruff`/`pytest`/`git` 欠落、タイムアウト、`verify_policy.json` 破損等の前提不整合）。即停止。

### 3.3 秘密情報の出力ルール（Public リポジトリ漏洩防止）
- 秘密スキャン違反時は **`rule_id`・`path`・`line` のみ出力**し、該当行の生テキストは一切出力しない（JSON 上も `message` は `***REDACTED***` 固定とする）。

---

## 4. コスト昇順（Fail-Fast）パイプライン詳細仕様

計算コストの低い順に実行し、最小 I/O で最速 FAIL させる。

### Stage 0: 変更ファイル集合取得 & `docs_fast` 判定（`git_diff.py`）
1. **Git 呼出共通フラグ**: `-c core.quotepath=false` と `-z`（NUL 区切り）を必須とし、UTF-8（`errors="surrogateescape"`）でパースする。
2. **変更ファイル集合の合算**:
   - コミット差分: `git diff --name-status -M50% --no-ext-diff -z <merge_base>...HEAD`
   - ローカル差分（staged＋unstaged）: `git diff --name-status -M50% --no-ext-diff -z HEAD`
   - 未追跡ファイル: `git ls-files --others --exclude-standard -z`
   - ステータス解釈: `R<score>` は **変更前（old）・変更後（new）両方**、`C<score>` はコピー先（new）、`D` は削除パスを含める。
3. **ベース参照解決 & `base == HEAD` 時の明示挙動**:
   - `push` 時は CI から `env: BEFORE_SHA` 経由で `--mode full --base-ref "$BEFORE_SHA"`（all-zero SHA 時を除く）を渡す。
   - `workflow_dispatch`（`master` 上）等で解決したベース参照が `HEAD` と同一コミットである場合は、**明示的な警告ログを出力したうえで `full` モードを強制し、Stage 6 のベース比較のみスキップ（非エラー完了・サイレント通過禁止）** とする。
4. **フェイルクローズ原則**:
   - `git rev-parse --is-shallow-repository` が `true`、merge-base 解決不能、`git` 失敗、`--mode full` 指定、または変更ファイル 0 件の場合は無条件で `full` モードとする。
5. **`docs_fast` 適用条件（厳密 AND）**:
   - `--mode auto`（または `docs`）、変更ファイル 1 件以上、**全変更パス**が `docs/` 配下であり、かつ禁止パス（`docs/要件定義/01_*.md`〜`06_*.md`, `docs/要件定義/acceptance_checklist.md`, `tools/**`, `.github/**`, `AGENTS.md`, `.agents/**`, `pyproject.toml`, `uv.lock`, `.gitattributes`, `.gitignore`, `.coderabbit.yaml`）に 1 件も該当しない。
   - `docs_fast` 時は **Stage 0・Stage 1・Stage 2 を必須実行**、Stage 3/4 は**変更された `.md`（`docs/要件定義/` 変更時は横断整合全体）へスコープダウン**、Stage 5・Stage 6 をスキップする（未変更 `.md` からの被リンク切れは `master` マージ後の `full` 実行で担保）。

### Stage 1: 3 点編集ロック検知 & 段階有効化トリップワイヤー（`governance_lock.py` / メモリのみ・数 ms）
1. **独自 POSIX グロブマッチャ**: Python 3.12 の `PurePosixPath.match('**/...')` のルート直下不一致問題を回避するため、`**` / `*` / `?` を正規表現へ変換する自前マッチャを使用する。
2. **3 点ロック対象マニフェスト（`tools/verify_policy.json` 定義・ルート直下／多階層を `**/` で統一）**:
   - **Point 1（物理カーネル境界）**: `src/physics/**`, `cpp/**`, `cuda/**`
   - **Point 2（不変基準・CI・統治・規範文書）**: `AGENTS.md`, `.agents/**`, `tools/**`, `pyproject.toml`, `uv.lock`, `**/*.lock`, `**/requirements*.txt`, `**/CMakeLists.txt`, `**/*.cmake`, `.gitattributes`, `.gitignore`, `.coderabbit.yaml`, `.github/workflows/**`, `docs/要件定義/**`（非規範 `docs/要件定義/handoff_*.md` は「規範要件の代替記述にしない」運用制約下で除外）, `**/acceptance_checklist.md`, `**/physics_invariants.json`, `**/reference_polars*`, `**/calibration_constants*`, `**/CAL-00[1-3]*`
   - **Point 3（`holdout_final`・データ隔離ルール）**: `**/*holdout_final*`（大文字小文字無視）
3. **承認バイパス禁止**: PR ラベル・本文・コミットメッセージによる承認機構は実装しない。`phase_0` 既定では検知ログのみ（空疎通）、`--enforce-lock` 指定時または `boundary_1` 以降では承認証跡未確認なら即 FAIL。
4. **常時トリップワイヤー（全 tracked＋untracked ファイル名に対して実行）**:
   - 大文字小文字無視の `**/*holdout_final*` 存在 → 即 FAIL。
   - `gate_phase == "phase_0"` のまま以下が 1 件でも出現 → 「境界 1 ゲート未有効」として Fail-Closed で FAIL（`docs/**/*.md` の設計メモのみ誤検知防止のため除外し、`.json`/`.yaml`/`.yml`/`.toml`/`.csv` 等は `docs/` 配下でも検知）:
     - `src/physics/**`, `cpp/**`, `cuda/**` 配下の全ファイル（拡張子不問）
     - リポジトリ全体の `**/*.{cu,cuh,cpp,cc,cxx,hpp,h,hh,hxx,inl}`
     - `docs/**/*.md` 以外の `**/physics_invariants.json`, `**/reference_polars*`, `**/calibration_constants*`, `**/CAL-00[1-3]*`
   - `**/*.h` は Phase 0 では一律 Fail-Closed を維持し、境界 1 移行時に非物理系ヘッダの有無を棚卸しする。

### Stage 2: パス衛生・symlink/junction・衝突検査（`path_hygiene.py` / 本体読込ゼロ）
対象: `git ls-files -s -z`（追跡ファイル＋git mode）＋ `git ls-files --others --exclude-standard -z`（未追跡ファイル）。
1. **symlink / NTFS junction 非追従検査**:
   - `git ls-files -s` のモード `120000`、およびディスク走査時の `os.path.islink(p) or os.path.isjunction(p)`（Python 3.12 必須前提）で検知し無条件 FAIL。解決パスが `repo_root` 外（`not p.resolve().is_relative_to(repo_root.resolve())`）でも FAIL。
2. **NFC + 大文字小文字衝突検査（ディレクトリセグメント含む）**:
   - 各ファイルパスおよび**すべての親ディレクトリパス**について、セグメントごとに `unicodedata.normalize("NFC", seg).casefold()` で正規化した集合で衝突を検査し、衝突があれば FAIL。
3. **Windows 11 互換パス検査**:
   - 予約デバイス名（`CON`, `PRN`, `AUX`, `NUL`, `COM1`–`COM9`, `LPT1`–`LPT9`、拡張子付き含む）、禁止文字（`< > : " | ? *`）、末尾ドット・スペース、パス長 240 文字以上を FAIL。

### Stage 3: シングルパス・テキスト衛生 & 秘密情報スキャン（`content_scan.py`）
対象: 追跡＋未追跡（`.gitignore` 準拠、`docs_fast` 時は変更テキストファイルのみ）。**各テキストファイルは 1 回だけ読み込む（シングルパス）**。
1. **属性判定バッチ化**: `git check-attr --stdin -z text eol binary` を 1 プロセスで呼び、独自 `.gitattributes` パーサは実装しない。作業ツリーに存在しない削除済み追跡ファイルはスキップする。
2. **バイナリ・大容量除外と可観測性**: `binary == set`、`text == unset`、先頭 8192 バイトに `\x00` を含むファイル、および **2 MB 超**のファイルはテキスト/秘密正規表現スキャンから除外し、除外件数をサマリーに 1 行出力する。
3. **LF 改行 & UTF-8（BOM なし）検査**:
   - 全テキスト対象（`eol=crlf` 含む）で先頭 `\xef\xbb\xbf`（BOM）・UTF-8 デコード不能・孤立 `\r` を FAIL。
   - `eol=crlf`（現行 `*.bat`, `*.cmd`）以外は `\r\n` も FAIL。
4. **ローカル絶対パス混入検査**:
   - 検出正規表現: `[A-Za-z]:(?:\\{1,2}|/)Users(?:\\{1,2}|/)`, `/(?:Users|home)/[A-Za-z0-9._-]+/`, サンドボックス作業パス（文字列連結でパターン構築）（`例: C:\milcy_data` は非誤検知）。
   - 自己誤検知防止: `content_scan.py` およびテストの検出パターンは文字列連結で構成し、ドキュメント内の例示もプレースホルダ表記（例: `<username>`）に統一する。
5. **秘密情報スキャン**:
   - `.env` / `.env.*`（`.env.example`, `.env.template` はファイル名のみ許可、中身はスキャン対象）の存在・追跡は即 FAIL。
   - 検出パターン（線形時間・バックトラッキング禁止）:
     - GitHub: `ghp_[A-Za-z0-9]{36,}`, `github_pat_[A-Za-z0-9_]{20,}`, `gh[ousr]_[A-Za-z0-9]{36,}`
     - Discord Webhook: `https://(?:ptb\.|canary\.)?discord(?:app)?\.com/api/webhooks/\d+/[A-Za-z0-9_-]+`
     - AWS: `AKIA[0-9A-Z]{16}`
     - 秘密鍵: `-----BEGIN [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----`（1 行エスケープ `\n` 内も含む）
     - 高確度キー代入: `(?:GH_TOKEN|GITHUB_TOKEN|DISCORD_WEBHOOK_URL|API_KEY|SECRET_KEY)\s*=\s*["']([^"'\s]{12,})["']`（`<...>`, `${...}`, `***`, `YOUR_...`, `EXAMPLE` 等のプレースホルダ除外）
   - 出力は `rule_id`, `path`, `line` のみ（値非露出）。

### Stage 4: 横断文書整合ゲート（`docs_integrity.py`）
**前処理**: フェンスドコードブロック（```` ``` ```` / `~~~`）はすべての ID・リンク・TBD 検査から除外する。
1. **動的規範 ID 一意性 & 100% 照合（ハードコード `52` 禁止）**:
   - 定義元: `docs/要件定義/0[1-6]_*.md` の `^###\s+(REQ-[A-Z]+-\d{3})\s*$` ＋ `docs/要件定義/calibration_parameters.md` の `^###\s+(CAL-\d{3})\s*$`（重複 FAIL）。
   - `traceability_matrix.md`: テーブル行 `^\|\s*`((?:REQ-[A-Z]+|CAL)-\d{3})`\s*\|` を抽出し、重複・定義元との差分（`REQ-* ∪ CAL-*` 全体）0 件を検証。`priority` 列は小文字 `{must, should, could, conditional_must}` 単一値、`CAL-*` の `depends_on` は `-`（バッククォート除去後）であること。
   - `acceptance_checklist.md`: チェック行 `^- \[[ xX]\]\s+`((?:REQ-[A-Z]+|CAL)-\d{3})`` を抽出し、重複・定義元との差分 0 件を検証。
2. **DAG 無循環検査**: `depends_on` をカンマ分割（`` ` `` 除去）し、未定義 ID 参照・Kahn 法による循環（未処理ノード残存）を FAIL。
3. **相対リンク切れ & アンカー検査**:
   - インラインコード除外後、`[text](target)` からタイトル部分・外側 `<...>`・クエリ `?.*` を除去。`http://`, `https://`, `mailto:` は非ブロッキング除外。
   - `urllib.parse.unquote` 後、`path.resolve().is_relative_to(repo_root.resolve())` で脱出禁止し、Windows でも Linux 同様に**追跡ファイル集合との大文字小文字完全一致**で実在確認する。
   - 画像 `![...]` 以外の `#anchor` は、遷移先 `.md` の GitHub slug（インラインコード/HTML タグのテキスト化 → 記号除去 → 小文字化 → 空白→`-` → 重複時 `-1`, `-2`）および明示 HTML `id="..."` / `id='...'` / `name="..."` と照合する。
4. **確定文書プレースホルダ・TBD 検出（厳密パス許可リスト＋優先順位明記）**:
   - **厳密パス許可リスト（frontmatter 非参照）**:
     1. `docs/要件定義/handoff_*.md` 全文免除。
     2. `docs/要件定義/calibration_parameters.md` の `### CAL-\d{3}` セクション内 `- **what_tbd**:` 行免除（無条件 FAIL パターン含め許可）。
   - **検査対象（許可外ファイル・許可外行）**:
     - フェンスドコードブロックのみ除去（インラインコード内の `` `[TBD]` `` は捕捉するため残す）。
     - 無条件 FAIL: `\[(?:TBD|TODO|FIXME|要記入|未記入|Insert [^\]]+)\]`, `\[このリポジトリの実行コマンドを記入\]`, 行頭/値位置の `(?:TODO|FIXME|XXX):`。
     - メタ言及許可（明示辞書のみ）: `意図的\s*`?TBD`?` および `TBD\s*(?:免除|検出|許可|判定|検査|管理)` を除去したうえで、残存する単独値 `TBD`（`:\s*TBD\b`, `\|\s*TBD\s*\|`, `^\s*[-*]\s*TBD\b`）を FAIL。

### Stage 5: 静的解析・テスト健全性 AST・物理境界 AST（`docs_fast` 時スキップ）
1. **フォーマット・lint（`code_quality.py`）**: `ruff check <targets>` および `ruff format --check <targets>`。
2. **AST `skip`/`xfail` 検査（`code_quality.py`）**:
   - ファイル内の `Import`/`ImportFrom` エイリアス表を構築したうえで、`pytest.mark.{skip,skipif,xfail}`, `pytest.skip`, `pytest.importorskip`, `pytest.param(marks=...)`, モジュールレベル `pytestmark = ...`, `unittest.skip*`, `unittest.expectedFailure`, `self.skipTest` を検出。
   - 承認メタデータ `# skip-approved: reason=<非空> expires=YYYY-MM-DD approver=<非空>` が**対象ノード開始行または直前行**に存在し、`datetime.date.fromisoformat(expires) >= today_utc.date()`（当日 UTC 以降・実在日検証）を満たさない限り FAIL。
3. **物理境界・はりぼて AST 検査器（`physics_guards.py`）**:
   - **単方向依存 AST 検査**: 物理カーネル対象ファイルから周辺パッケージ（`cli`, `print`, `mivio`, `opt`, `tools`）やファイル I/O（`pathlib`, `os`, `open`, `subprocess`, `shutil`）への import を禁止。
   - **はりぼて禁止 AST 検査**: 本番コード領域の `pass` / `...` / `raise NotImplementedError` / ダミー固定値のみ返す関数を検出。`typing.Protocol` 継承クラス、`@abstractmethod`、`@overload`、`*.pyi` は除外。
   - Phase 0 では `src/` 不在のため自己テスト fixture に対して常時実行し、境界 1 突入時に `src/physics/**` へ自動適用される。

### Stage 6: 自動テスト実行 & ベース比較・Fail-on-Flake（`code_quality.py` / `docs_fast` 時スキップ）
1. **リトライ系プラグイン禁止**: 実行時プラグイン（`config.pluginmanager.list_name_plugin()`）および `importlib.metadata` に `pytest-rerunfailures` / `pytest-retry` / `flaky` が存在すれば FAIL。
2. **シングルパス実行（収集重複回避）**: `tools/verify_checks/_pytest_json_hook.py`（`-p verify_checks._pytest_json_hook` 指定）を用い、`pytest -q` を **1 回だけ** 実行して収集件数・`passed`・`failed`・`skipped`・`xfailed`・`xpassed` を JSON で取得する。`collected == 0`、`failed > 0`、`skipped > 0`、`xfailed > 0`、`xpassed > 0` は即 FAIL。
3. **ベース参照との件数・削除比較（`tests/`・`pyproject.toml`・`conftest.py` 変更時のみ実行）**:
   - ベース参照に `tests/` が存在し、かつ `base != HEAD` の場合のみ、`tempfile.TemporaryDirectory` 上へ隔離 `git worktree add --detach`（`try...finally` で必ず `git worktree remove --force`）を作成して `pytest --collect-only -q` を実行。
   - **重要（プラグイン解決）**: ベース参照側に `_pytest_json_hook.py` や `pythonpath = ["tools"]` が存在しない過去コミットでも確実に動作するよう、**`str(head_repo.resolve() / "tools")` を既存 `PYTHONPATH` の先頭へ `os.pathsep` で連結付与し `-p verify_checks._pytest_json_hook` で HEAD 側フックを呼び出す**。
   - 終了コード解釈: `0`（成功）、`5`（0 件収集 → 件数 `0`）、その他（実行エラー → exit `2`）。
   - ベース参照に対して収集件数が減少しているか、または rename（`R`）以外のテストファイル削除（`D`）があれば FAIL。

---

## 5. 違反サンプル Fixture & 自己テスト仕様

| テストファイル | 必須検証ケース（正常系 exit `0` / 違反 exit `1` / 前提エラー exit `2`） |
| --- | --- |
| `tests/test_verify_git_diff.py` | 日本語パス（`docs/要件定義/...`）NUL 区切り / staged＋unstaged 捕捉 / rename(R) old・new 両方 / copy(C) / shallow clone フェイルクローズ / `GITHUB_BASE_REF` プレフィックス有無 / 差分 0 件時 full / `base == HEAD` 警告＋Stage 6 スキップ |
| `tests/test_verify_governance_lock.py` | 独自 POSIX グロブ（ルート直下 `holdout_final/a.csv`・サブディレクトリ `cpp/CMakeLists.txt` 含む） / `--enforce-lock` ブロック / バイパス不可 / 大文字小文字無視 `Holdout_Final` / C++ ヘッダ・`src/physics/**`・`**/CAL-00[1-3]*` トリップワイヤー / `docs/` メモ非誤検知 / `verify_policy.json` 自己解除防止（本番対象のみカウント） |
| `tests/test_verify_path_hygiene.py` | symlink & junction 検知 / 親ディレクトリ単位 NFC+casefold 衝突 / Windows 予約名（`NUL`, `CON.txt`）・禁止文字・末尾ドット・パス長 >= 240 / `repo_root` 外脱出 |
| `tests/test_verify_content_scan.py` | `git check-attr` 経由 LF 正常 / CRLF FAIL / `.bat` CRLF PASS / BOM・非 UTF-8 FAIL / バイナリ・2 MB 超除外＆サマリー出力 / 動的合成 PAT（`ghr_` 含む）・Discord・AWS・秘密鍵（1 行 `\n` 含む）FAIL かつログに値非露出 / `.env` FAIL・`.env.example` 内容検査 |
| `tests/test_verify_docs_integrity.py` | 動的 ID 照合 / コードブロック内 ID・TBD 除外 / 重複・欠落・DAG 循環 / 日本語見出し slug & `CONTRIBUTING.md` `<h2 id="...">` / 大文字小文字区別リンク確認 / 外部 URL 非ブロッキング / `handoff_*.md`・`CAL-*` `what_tbd` 免除 / `TBD 検出` 等メタ言及非誤検知 / インライン `` `[TBD]` `` 捕捉 |
| `tests/test_verify_physics_guards.py` | 単方向依存違反（`pathlib`, `os`, `tools` import）FAIL / はりぼて（`pass`, `...`, `NotImplementedError`）FAIL / `Protocol`・`@abstractmethod`・`@overload` 除外 PASS |
| `tests/test_physics_negative_contract.py` | 必須 9 ケース（負質量・単位 1000 倍・`deg ↔ rad`・動圧 `0.5` 欠落・$c \leftrightarrow b$ 入替・`°C ↔ K`・モーメント符号反転・Munk 項二重計上・保存則破り）をテスト内リファレンス検証関数で実行し、期待ドメイン例外で終了することを検証（空関数・skip なし） |
| `tests/test_verify_code_quality.py` | `ruff` 違反 FAIL / エイリアス・`pytestmark`・`importorskip`・`skipTest`・`expectedFailure` 検出 FAIL / 不正日付・期限切れ `skip-approved` FAIL / 有効承認 PASS / リトライプラグイン検出 FAIL / `xpassed > 0` FAIL / ベース参照側にフックや `pythonpath` が無い状態での隔離 worktree 比較 PASS/FAIL / `pyproject.toml` 変更時の比較発火 |
| `tests/test_verify_cli_e2e.py` | 正常 fixture exit `0` / コスト昇順 fail-fast（Stage 1 失敗で後続未実行） / `--json`（`snake_case`, ISO8601 UTC） / `--timings` / 不正 `--root`・コマンド欠落 exit `2` |

---

## 6. GitHub Actions CI 契約（`.github/workflows/verify.yml`）

```yaml
name: verify-ci

on:
  pull_request:
    branches:
      - master
  push:
    branches:
      - master
  workflow_dispatch:

permissions:
  contents: read

concurrency:
  group: verify-ci-${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: ${{ github.event_name == 'pull_request' }}

jobs:
  verify-ci:
    name: verify-ci
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - name: Checkout repository
        uses: actions/checkout@<pinned-40-char-sha>
        with:
          fetch-depth: 0

      - name: Install uv
        uses: astral-sh/setup-uv@<pinned-40-char-sha>
        with:
          enable-cache: false

      - name: Set up Python 3.12
        run: uv python install 3.12

      - name: Run single verification entrypoint (pull_request / workflow_dispatch)
        if: github.event_name != 'push'
        run: uv run --no-cache --locked python tools/verify.py --timings

      - name: Run single verification entrypoint (push)
        if: github.event_name == 'push'
        env:
          BEFORE_SHA: ${{ github.event.before }}
        run: |
          if [ "$BEFORE_SHA" = "0000000000000000000000000000000000000000" ]; then
            uv run --no-cache --locked python tools/verify.py --mode full --timings
          else
            uv run --no-cache --locked python tools/verify.py --mode full --base-ref "$BEFORE_SHA" --timings
          fi
```

### CI 契約の厳守事項
1. **必須ステータスチェック名の一致**: `name: verify-ci` および `jobs.verify-ci.name: verify-ci`。
2. **`paths:` フィルタ禁止・`pull_request_target` 禁止**: 必須ステータスチェックの skipped デッドロック防止および Public リポの権限昇格防止。
3. **`fetch-depth: 0`・`--no-cache`・`--locked`**: 規範契約を維持しつつ `--locked` で `uv.lock` 乖離を強制エラー化。将来、クローン＋環境構築が 3 分超または全体 7 分超が連続発生した場合は、規範改訂の上でキャッシュ解禁・ジョブ分割・`filter: blob:none` を検討する。
4. **`cancel-in-progress`**: `pull_request` のみ `true` とし、`master` への `push` 証跡はキャンセルさせない。
5. **SHA ピン留め**: `actions/checkout`・`astral-sh/setup-uv` は最新安定版の 40 桁コミット SHA で固定（バージョン番号をコメント併記）。

---

## 7. `pyproject.toml` 変更方針

```toml
[dependency-groups]
dev = [
  "pytest>=8.3,<9.0",
  "ruff>=0.8,<1.0",
]

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["tools"]
addopts = "--strict-markers --strict-config"
```

- `dependencies = []`（本番依存 0）および既存の `[tool.ruff]` 厳格設定を維持する。
- `uv lock` で `uv.lock` を生成してコミットする。

---

## 8. 実装ステップ・コミット分割計画（1 コミット = 1 変更理由）

| Commit | 変更対象 | 主な検証コマンド |
| --- | --- | --- |
| 1 | `pyproject.toml`, `uv.lock` | `uv run --no-cache --locked ruff --version && uv run --no-cache --locked pytest --version` |
| 2a | `tools/verify_checks/__init__.py`, `models.py`, `runner.py` | `uv run --no-cache --locked ruff check tools` |
| 2b | `tools/verify_checks/git_diff.py`, `tests/test_verify_git_diff.py` | `uv run --no-cache --locked pytest tests/test_verify_git_diff.py -v` |
| 3 | `tools/verify_policy.json`, `tools/verify_checks/governance_lock.py`, `tests/test_verify_governance_lock.py` | `uv run --no-cache --locked pytest tests/test_verify_governance_lock.py -v` |
| 4 | `tools/verify_checks/path_hygiene.py`, `tests/test_verify_path_hygiene.py` | `uv run --no-cache --locked pytest tests/test_verify_path_hygiene.py -v` |
| 5 | `tools/verify_checks/content_scan.py`, `tests/test_verify_content_scan.py` | `uv run --no-cache --locked pytest tests/test_verify_content_scan.py -v` |
| 6 | `tools/verify_checks/docs_integrity.py`, `tests/test_verify_docs_integrity.py` | `uv run --no-cache --locked pytest tests/test_verify_docs_integrity.py -v` |
| 7 | `tools/verify_checks/physics_guards.py`, `tests/test_verify_physics_guards.py` | `uv run --no-cache --locked pytest tests/test_verify_physics_guards.py -v` |
| 8 | `tests/test_physics_negative_contract.py` | `uv run --no-cache --locked pytest tests/test_physics_negative_contract.py -v` |
| 9 | `tools/verify_checks/_pytest_json_hook.py`, `code_quality.py`, `tests/test_verify_code_quality.py` | `uv run --no-cache --locked pytest tests/test_verify_code_quality.py -v` |
| 10 | `tools/verify.py`, `tests/test_verify_cli_e2e.py` | `uv run --no-cache --locked python tools/verify.py --mode full --timings` |
| 11（オーナー別認証） | `.github/workflows/verify.yml` | PR 上の `verify-ci` 初回 green 確認 |

### サーキットブレーカー規約
- 自動修正ループは **最大 3 試行（2 リトライ）** までとし、同一エラーシグネチャ 2 連続またはテスト弱体化・規範文書変更が必要な時点で即停止して人間へエスカレーションする。

---

## 9. 受け入れ条件（`CI-1` Definition of Done）

1. **[自動]** `uv run --no-cache --locked python tools/verify.py --mode full --timings` が `master`（`AGENTS.md` 修復 PR マージ後）ベースで終了コード `0` を返すこと。
2. **[自動]** `ruff check tools tests` および `ruff format --check tools tests` が違反 0 件であること。
3. **[自動]** Section 5 の全自己テスト（正常系・故意違反 FAIL・前提エラー exit `2`・9 種ネガティブ契約テスト）が 100% PASS し、未承認 `skipped`・`xfailed`・`xpassed` が 0 件であること。
4. **[CI 実証]** Commit 11（オーナー別認証）配置後、`verify-ci` ワークフローが PR 上および `master` マージ後に green になること。
5. **[CI 実証 / `how_verify`]** 故意違反ブランチ（ロック対象無承認変更［`--enforce-lock` 確認］、無承認 `skip` 追加、確定文書 TBD 違反、LF 違反）で `verify-ci`（または同等の実行）が確実に FAIL することを確認・記録すること（物理系 3 項目［依存違反・はりぼて・壊れた物理入力］は Phase 0 では fixture 自己テストで確認し、境界 1 出口で故意違反ブランチ CI FAIL 確認を実施）。
6. **[独立レビュー / 手動]** 実装履歴を持たない独立サブエージェントによる差分レビューで、P0/P1 指摘 0 件および不要な What コメント・本番はりぼて 0 件を確認すること。
