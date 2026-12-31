# 基本設計フェーズへの引き継ぎ事項（非規範・退避文書）

- `normative`: `false`
- `status`: `deferred_handover`
- `updated_at`: `2026-12-31T16:30:00Z`
- 上位目次: [main.md](./main.md) / 設計入口: [docs/基本設計/main.md](../基本設計/main.md)

本書は要件定義書（規範文書）から基本設計・内部実装詳細（How）を分離退避した非規範メモである。基本設計フェーズ開始時に本書の各項目を [docs/基本設計/main.md](../基本設計/main.md) 配下の設計書へ取り込み確定する。

## 1. リファレンス検証環境（参考情報）

初期開発・検証に用いる構成例（規範要件は特定ハードウェアへ固定されない；関連: `REQ-ENV-001`, `REQ-RES-001`, `REQ-RES-004`, `REQ-EXP-005`）。

- **手元開発・検証機例**: Windows 11 または Linux / `Core i7-13700H` / `RTX 4060 Laptop (8 GB VRAM)` / `32 GB RAM` / 空き SSD（日常併用 `interactive`、単独計算時 `dedicated`）
- **任意クラウドバースト例（境界 3-b）**: 単一ノード Vast.ai `RTX 4090 (24 GB VRAM)`（チェックポイント引き継ぎ専用）
- **実機撮影機材例**: iPad（第 10 世代）× 2 台＋DC 駆動フリッカーレス照明（1 台目背面 4K 60fps 必須、2 台目欠損かつ画角外着地発生時はブロック単位隔離）

## 2. 既存要件定義からの移管事項（基本設計で確定）

- **球面多角形閉合・可展条件の数値許容誤差**（元: `REQ-DOM-002`）: 頂点周り総角和 $2\pi$・川崎/前川の定理および 2D→3D 投影時の浮動小数点比較に用いる数値許容誤差の具体値。
- **タイブレーク辞書式順序**（元: `REQ-DOM-003`）: 主目的スコア差 `0.05 s` 以内の候補間での優先順序（例：工程数 → 最大層数）。
- **Top 50 全機 OOS 劣化超過時のフォールバック詳細**（元: `REQ-DOM-006`）: Top 50→Top 100 枠拡大手順（未使用シード再検証・0 機時 Fail-Closed 停止・`seed_final_cert` 確定再評価は規範必須）、中点 4 点第 2 段階精検証の $N_{\text{mid,fine}}$・SE ガード係数・多重判定制御、および $N_{\text{oos}}$ 増加時の具体基準。
- **片持ち梁スクリーニング $I_{\text{eff}}$ 補間式・許容たわみ比**（元: `REQ-PHY-002`）: 境界 3-a 実測（2 層・4 層各 $n \ge 3$）から校正する有界補間経験係数の算定式（$\sum I_i \le I_{\text{eff}} \le I_{\text{bonded}}$ クランプ・6 層超保守適用）、射出時 $V_{\max}$ 軽量座屈/折損ガード具体式、および許容たわみ比 $\delta_{\text{tip}}/L_{\text{wing}}$ の確定値。
- **Gate A/B 数値許容値・スキーマ・レイテンシ目標**（元: `REQ-PHY-001`, `REQ-RES-005`）: Gate A の並進・全角インパルス相対保存許容値 $\epsilon_P, \epsilon_L$、Gate B の FP64 対比滞空時間誤差上限・順位相関下限、`physics_invariants.json` と `gate_tuning_provisional.json` のスキーマ詳細、および 1 評価レイテンシ目標（ベンチマーク実測後設定）。
- **異常検知のロバスト統計定数・退化閾値**（元: `REQ-OPS-003`）: ウォームアップ 200 評価後の統計窓長、最小標本数 $n_{\min}$、`MAD_scaled` 換算係数（例: `1.4826`）、トリム率、$\sigma = 0$ / $\sigma_{\text{trim}} = 0$ 時の最小マージン $\epsilon$、`degenerate_constant_output` 監視出力ベクトル一覧（既定: 主目的 `cvar_10`・速度別 `cvar_10`）と `atol > 0`・`rtol >= 0` 具体値（例: `atol = 1e-9 s`, `rtol = 1e-6`）。
- **監視ライブラリ・固定チャンクサイズ・長時間ジョブ例外**（元: `REQ-RES-001`, `REQ-RES-002`）: リソース監視ライブラリ（`psutil`, `pynvml`/`nvidia-smi`）の抽象実装、固定チャンク境界での簡易バッテリーポーリング（`psutil.sensors_battery()` 等；1 チャンク目安 `<= 60 秒`、専用 `PowerMonitor` 抽象・動的チャンク調整は不採用）、および CFD 等の長時間単体ジョブ安全中断・次回再開手順。
- **3 点編集ロック対象ディレクトリの具体パス**（元: `REQ-OPS-007`）: ①物理カーネル境界、②Gate 基準値・参照ポーラー・校正定数・CI 設定・統治ファイル・規範要件文書、③`holdout_final`・データ隔離ルールに対応する具体パス一覧。
- **秘密マスク正規表現単一リスト**（元: `REQ-OPS-002`, `REQ-OPS-005`, `REQ-SEC-001`）: 共通マスク対象パターン一覧と擬似シークレット単体テスト仕様。
- **PC 外バックアップ冗長構成詳細**（元: `REQ-DAT-005`）: 空間冗長（別媒体 2 箇所）×時間冗長（保持世代数）の具体構成。

## 3. 実装詳細・技術選定の申し送り事項（How 移管集約）

- **ビルド定義必須フラグ検査・丸め差回帰許容差・`-DEIGEN_MPL2_ONLY` 常時付与**（元: `REQ-ENV-001`, `REQ-SCP-007`）:
  - `CMakeLists.txt` 等のビルド定義に対し、`-ffp-contract=off`（GCC/Clang）・`/fp:strict`（MSVC）・`-ftz=false -prec-div=true -prec-sqrt=true --fmad=false`（`nvcc`）・浮動小数点 `atomicAdd` 禁止・C++20/CUDA 全翻訳単位への `-DEIGEN_MPL2_ONLY` 無条件常時付与を自動検査するテスト実装（独自の `compile_commands.json` パーサおよび `.d` depfile / `/showIncludes` ヘッダ走査は Stage 1 不採用）。
  - 丸め差回帰テストのクロスプラットフォーム `rtol`/`atol` 許容差の具体値。
- **Python バインディング方式**（元: `REQ-ENV-001`, `REQ-ENV-002`）: C++20/CUDA 単一ソースを Python 3.12 から呼び出すバインディング手段（例：nanobind / pybind11 / ctypes 等）の選定。
- **6×6 連立方程式ソルバ方式**（元: `REQ-PHY-001`, `REQ-SCP-007`）: Eigen 直接依存禁止下で $(\mathbf{M}_b + \mathbf{M}_a)\dot{\boldsymbol{\nu}} = \mathbf{f}$ を解く小規模 6×6 固定サイズソルバ（例：部分ピボット付きガウス消去／Cholesky 等）の実装詳細。
- **IEEE 754 ULP 算出実装詳細**（元: `REQ-RES-005`）: 対象精度に応じた ULP 算出（FP64: Python 標準 `math.ulp(m)`、FP32: C++/CUDA `std::nextafterf` 等、$m = \text{max\_float}$ 時の `np.spacing(FLT_MAX)` 相当 `inf` 返却を回避し下位隣接間隔を使用）の実装。
- **JSON 正規化シリアライザ選定（`cal_set_hash`）**（元: `glossary.md`, `REQ-RES-003`, `REQ-PHY-005`）: RFC 8785 JCS 正規化ライブラリまたは自前最小実装の選定、および先頭 UTF-8 BOM バイト列（`0xEF 0xBB 0xBF`）検出・単独 `\r` 拒否・LF 正規化・重複キー検出のパーサ実装手順。
- **オフラインデータカタログ（SQLite WAL）および排他・耐久性設定**（元: `REQ-DAT-002`, `REQ-OPS-002`, `REQ-OPS-004`）: SQLite WAL モード・主要キーインデックス定義、`PRAGMA synchronous=FULL`・`busy_timeout` 設定、同一ボリューム一時ファイル経由の `os.replace()` 原子置換（Windows ウイルススキャナ一時ロックに対するリトライ回数・バックオフ間隔含む）の実装詳細。
- **標準ライブラリ境界・リンク拒否ヘルパ**（元: `REQ-DAT-001`, `REQ-OPS-002`）: `..`／UNC／ADS 拒否後、`resolve()` 前に `allowed_root` 自身から対象パスまでの全要素を Python 3.12+ 標準ライブラリの `is_symlink()` / `os.path.isjunction()` で拒否し、最後に `target.resolve(strict=False).is_relative_to(allowed_root.resolve())` で境界検査する共通ヘルパ実装（Win32 リパースタグ個別走査は Stage 1 不採用）。
- **4 階層小文字固定 ASCII ID バリデータ・排他ファイル作成**（元: `REQ-DAT-003`）: 規範正規表現の Python `re.fullmatch`（または `\Z` 終端）バリデータ、SQLite `CHECK (id = lower(id) AND id NOT GLOB '*[^a-z0-9_]*')`＋`UNIQUE`＋外部キー制約、および不変新規ファイルの非上書き排他作成（`os.link(tmp, dst)` 成功後に `tmp` 削除、または `O_CREAT | O_EXCL` 直書き；`os.replace` は可変キャッシュ／最新チェックポイントポインタのみ）。
- **CLI 具体終了コード番号割り当て**（元: `REQ-OPS-001`）: 非ゼロ 3 区分（設定/スキーマ Fail Fast・システム/実行エラー・ドメイン/物理棄却）への具体整数値マッピング。
- **初期主探索アルゴリズム族・外部同期・設計空間・QD アーカイブ**（元: `REQ-SCP-001`, `REQ-DOM-002`, `REQ-DOM-007`, `REQ-RES-004`）: Stage 1 初期の単一進化的／QD 探索アルゴリズム族 1 系統とハイパーパラメータ受け皿、クラウドチェックポイント外部同期ツール、折り紙設計空間パラメータ化、および QD アーカイブ構造。
- **Reward Hacking ソフト閾値・CRN 更新周期・クラウド異常親凍結 TTL**（元: `REQ-DOM-006`, `REQ-OPS-003`, `REQ-RES-004`）: 暫定ハード上限 `L/D > 18` 未満のソフト要確認閾値（目安 `12`）、CRN スクランブルシード有限更新周期、瞬時 $L/D$ 判定用の最小対気速度/動圧ガード具体値、およびクラウド異常親凍結後の自動 `destroy` 事前定義 TTL。
- **停滞判定エポック設定スキーマ・`W_min`・強制 `destroy` 保守上界式**（元: `REQ-SCP-005`, `REQ-RES-004`）: `eval_since_cal_reset` 増分統一の `epoch_length_evals`・`epoch_warmup_evals`（既定 `0`）・`W_min`（`1 <= W_min <= 10_000`、`epoch_length_evals - epoch_warmup_evals >= 2 * W_min`［比例追従域確保時は `>= 4 * W_min` 推奨］）の設定スキーマ、エポック境界方針（`reset` 既定／`carry-over` 時同一 CRN 再評価）、末尾端数エポック非対象ログ仕様、および強制 `destroy` 復旧時の評価カウンタ保守上界加算式。
- **3 点ロックの人間運用防壁（Stage 1）と Stage 2 完全封じ込め拡張**（元: `REQ-OPS-007`, `REQ-OPS-008`）:
  - Stage 1 Phase 0 運用設定: GitHub Pro Rulesets 段階適用（`RS-1`→`CI-1`→`RS-2`、`Required approvals = 0`・`Code Owners = OFF`）、AI 用 PAT 権限剥奪、評価系・ロックパス変更時の `tools/pr_ops.py` 自動マージ拒否＋人間手動レビュー・マージ、基本 CI、`holdout_final` 物理分離、`git worktree` 分離。
  - Stage 2 送り拡張: サーバ側強制承認（AI 用別アカウント移行時）、`blast_radius` 単一設定、`core.hooksPath` POSIX `sh` hook、二重隔離 `git archive` Trusted Check / Untrusted Test 物理分離、SSH `allowed_signers` CI 照合、Layer 4 フル 6 系統故障注入スイート。
- **テストディレクトリ分類・検証ツール実装・退役承認契約**（元: `REQ-OPS-007`, `REQ-OPS-008`）:
  - 許可リスト 3 Tier 6 カテゴリ案（実ファイル発生時に段階有効化）：Tier 1 強ロック（`tests/harness/`, `tests/physics/`）、Tier 2 通常保護（`tests/tools/`, `tests/core/`, `tests/peripheral/`）、Tier 3 時限・原則空（`tests/ephemeral/`；廃止条件・期限・承認者必須、恒久回帰禁止、期限超過は CI 警告／棚卸し促し）；ルート直下は `tests/conftest.py`（および必要時の `tests/__init__.py`）のみ；C++20/CUDA は `ctest -N` 等の別カウンタ監視。
  - `tools/verify.py` 実装詳細: シェル/`LC_ALL=C` 非依存実行、`pytest --collect-only -q` 1 回出力の POSIX `/` 正規化＋`--no-renames` 差分比較、本番はりぼて AST 検査の `Protocol`/`@abstractmethod` 除外、冒頭役割記述検査（`encoding="utf-8"` 明示・BOM なし・docstring/コメント配置・空 `__init__.py` 除外）、必須日時キー限定 ISO8601 UTC 検査（`tzinfo`・`utcoffset() == 0`・暦日パース）、および独立退役 PR の監査メタデータ書式。
