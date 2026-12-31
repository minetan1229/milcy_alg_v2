# 基本設計フェーズへの引き継ぎ事項（非規範・退避文書）

- `normative`: `false`
- `status`: `deferred_handover`
- `updated_at`: `2026-12-31T16:16:00Z`
- 上位目次: [main.md](./main.md)

本書は要件定義書（規範文書）から基本設計詳細を分離退避した非規範メモである。本 PR（要件定義フェーズ）では `docs/基本設計/` に着手せず、基本設計フェーズ開始時に本書の各項目を設計書へ取り込み確定する。

## 1. リファレンス検証環境（旧本文付録からの移管・参考情報）

本プロジェクトの初期開発・検証に用いる環境の一例を参考値として記録する（規範要件は特定ハードウェアや GPU アーキテクチャへ固定されない；関連: `REQ-ENV-001`, `REQ-RES-001`, `REQ-RES-004`, `REQ-EXP-005`）。

- **手元開発・検証機例**: Windows 11 または Linux / `Core i7-13700H` / `RTX 4060 Laptop (8 GB VRAM)` / `32 GB RAM` / 空き SSD（日常併用 `interactive`、単独計算時 `dedicated`）
- **任意クラウドバースト例（境界 3-b）**: 単一ノード Vast.ai `RTX 4090 (24 GB VRAM)`（チェックポイント引き継ぎ専用）
- **実機撮影機材例**: iPad（第 10 世代）× 2 台＋DC 駆動フリッカーレス照明（1 台目背面 4K 60fps 必須、2 台目欠損かつ画角外着地発生時はブロック単位隔離）

## 2. 既存要件定義からの移管事項（基本設計で確定）

- **タイブレーク辞書式順序**（元: `REQ-DOM-003`）: 主目的スコア差 `0.05 s` 以内の候補間での優先順序（例：工程数 → 最大層数）。
- **Top 50 全機 OOS 劣化超過時のフォールバック詳細**（元: `REQ-DOM-006`）: Top 50 枠拡大手順（未使用シード再検証・Top 100 拡大後 0 機時の Fail-Closed 停止・最終選出前 `seed_final_cert` 確定再評価は規範必須）、中点 4 点第 2 段階精検証の $N_{\text{mid,fine}}$・SE ガード係数・多重判定制御、および $N_{\text{oos}}$ 増加時の具体基準。
- **片持ち梁スクリーニング $I_{\text{eff}}$ 補間式・許容たわみ比の確定値**（元: `REQ-PHY-002`）: 境界 3-a 時の代表折り返し試験片（2 層・4 層、各 $n \ge 3$ 試験片の中央値・ばらつき）実測から校正する有界補間経験係数の具体算定式（8〜12 層等への外挿時は必ず $\sum I_i \le I_{\text{eff}} \le I_{\text{bonded}}$ にクランプし、6 層超への外挿時は無接着下界側の保守的適用または外挿不確かさ注記を付与）、射出時 $V_{\max}$ の軽量座屈/折損ガード具体式、および許容たわみ比 $\delta_{\text{tip}}/L_{\text{wing}}$ の基本設計確定値。
- **Gate A 保存許容値および Gate B 厳密化詳細**（元: `REQ-PHY-001`, `REQ-RES-005`）: Gate A 無重力無空力時の並進インパルス・全角インパルス相対保存許容値 $\epsilon_P, \epsilon_L$ の具体値、Gate B の FP64 対比滞空時間誤差上限・順位相関下限の具体数値、不変仕様 `physics_invariants.json` と経験閾値 `gate_tuning_provisional.json` のスキーマ詳細、および 1 評価レイテンシ目標（ベンチマーク実測後設定）。
- **$\mu + 3\sigma$ 統計窓・ロバスト統計定数・定数出力退化閾値の具体設計**（元: `REQ-OPS-003`）: ウォームアップ 200 評価後の統計窓（全履歴 vs 直近窓長）、最小標本数 $n_{\min}$、`MAD_scaled` 正規換算係数（例: $1.4826$）、トリム率、$\sigma = 0$ / $\sigma_{\text{trim}} = 0$ 時の最小マージン $\epsilon$、ならびに定数出力退化検知（`degenerate_constant_output`）の監視対象出力ベクトル一覧（既定: 主目的 `cvar_10` および速度別 `cvar_10`）と `atol > 0`・`rtol >= 0` 具体値（例: `atol = 1e-9 s`, `rtol = 1e-6`）。
- **固定チャンクサイズおよび AC 抜去時の長時間ジョブ例外**（元: `REQ-RES-002`）: 簡易バッテリーポーリング（`psutil.sensors_battery()` 等；専用の `PowerMonitor` 抽象および動的チャンク調整は不採用）の固定チャンクサイズ具体値（1 チャンク目安 `<= 60 秒`）、および CFD 等の長時間単体ジョブ安全中断・次回再開例外の具体手順。
- **3 点編集ロック対象ディレクトリの具体パス**（元: `REQ-OPS-007`）: ①物理カーネル境界、②Gate 基準値・参照ポーラー・校正定数・CI 設定、③`holdout_final`・データ隔離ルールに対応する具体ディレクトリ／パス一覧。
- **秘密マスク正規表現単一リスト**（元: `REQ-OPS-002`, `REQ-OPS-005`, `REQ-SEC-001`）: 共通マスク対象パターン一覧と擬似シークレット単体テスト仕様。
- **PC 外バックアップ冗長構成詳細**（元: `REQ-DAT-005`）: 空間冗長（別媒体 2 箇所）×時間冗長（保持世代数）の具体構成。

## 3. 新規申し送り事項（要件分割・監査で抽出した基本設計詳細）

- **ビルド定義必須フラグ検査・丸め差回帰許容差・`-DEIGEN_MPL2_ONLY` 常時付与**（元: `REQ-ENV-001`, `REQ-SCP-007`）: `CMakeLists.txt` 等のビルド定義に対する必須フラグ（`-ftz=false -prec-div=true -prec-sqrt=true --fmad=false`・`-ffp-contract=off` / `/fp:strict`・浮動小数点 `atomicAdd` 禁止・C++20/CUDA 全翻訳単位への `-DEIGEN_MPL2_ONLY` 無条件常時付与）の自動検査テスト実装、および丸め差回帰テストにおけるクロスプラットフォーム `rtol`/`atol` 許容差の具体値（独自の `compile_commands.json` パーサおよび `.d` depfile / `/showIncludes` ヘッダ走査は Stage 1 不採用）。
- **Python バインディング方式**（元: `REQ-ENV-001`, `REQ-ENV-002`）: C++20/CUDA 単一ソースを Python 3.12 から呼び出すバインディング手段（例：nanobind / pybind11 / ctypes 等）の選定。
- **6×6 連立方程式ソルバ方式**（元: `REQ-PHY-001`, `REQ-SCP-007`）: Eigen 直接依存禁止下で $(\mathbf{M}_b + \mathbf{M}_a)\dot{\boldsymbol{\nu}} = \mathbf{f}$ を解く小規模 6×6 固定サイズソルバ（例：部分ピボット付きガウス消去／Cholesky 等）の実装詳細。
- **JSON 正規化シリアライザ選定**（元: `REQ-RES-003`, `REQ-PHY-005`）: `cal_set_hash` の RFC 8785 JCS 正規化を実装するライブラリまたは自前最小実装の選定。
- **Windows アトミック置換リトライと標準ライブラリ境界検査詳細**（元: `REQ-DAT-001`, `REQ-DAT-004`, `REQ-OPS-002`）: `os.replace()` 実行時のウイルススキャナ等による一時ロックに対するリトライ回数・バックオフ間隔、および `resolve()` 前全要素の `is_symlink()`/`os.path.isjunction()`＋`resolve(strict=False).is_relative_to()` 共通ヘルパ実装（Win32 リパースタグ個別走査は Stage 1 不採用）。
- **4 階層小文字固定 ASCII ID バリデータ・採番実装詳細**（元: `REQ-DAT-003`）: 規範正規表現（`design_id`=`^d[0-9]{4}\Z`、`print_batch_id`=`^d[0-9]{4}_b[0-9]{2}\Z`、`specimen_id`=`^d[0-9]{4}_b[0-9]{2}_s[0-9]{2}\Z`、`flight_trial_id`=`^d[0-9]{4}_b[0-9]{2}_s[0-9]{2}_[tm][0-9]{2}\Z`；`re.fullmatch` または `\Z` 終端必須）の採番・検証ユーティリティ詳細（Crockford Base32・Damm 準群 order 32・7 段正規化・`slate_alias` 二重管理は Stage 1 廃止）。
- **3 点ロックの人間運用防壁設定（Stage 1）およびサーバ側強制承認（Stage 2）**（元: `REQ-OPS-007`）: 個人 1 アカウント運用における GitHub Pro Rulesets 段階適用（`RS-1`→`CI-1`→`RS-2`、`Required approvals = 0`・`Code Owners = OFF`）・AI 用 PAT 権限剥奪・評価系およびロック対象パス変更時の `tools/pr_ops.py` 自動マージ拒否＋人間手動レビュー・マージ手順（サーバ側強制承認および人間専用 SSH 署名鍵の `allowed_signers` CI 照合は別アカウント移行または Stage 2 送り）。
- **本番はりぼて静的検査の除外実装**（元: `REQ-SCP-004`, `REQ-OPS-007`）: `Protocol` や `@abstractmethod` 等の正当な抽象定義を誤検知しない AST 検査除外ルール。
- **CLI 具体終了コード番号割り当て**（元: `REQ-OPS-001`）: 非ゼロ 3 区分（設定/スキーマ Fail Fast・システム/実行エラー・ドメイン/物理棄却）への具体整数値マッピング。
- **初期主探索アルゴリズム族・外部同期ツール・設計空間構成的表現・QD アーカイブ構造**（元: `REQ-SCP-001`, `REQ-DOM-002`, `REQ-DOM-007`, `REQ-RES-004`）: Stage 1 初期の単一進化的／品質多様性（QD）探索アルゴリズム族 1 系統の具体選定とハイパーパラメータ受け皿、クラウドチェックポイント外部同期ツール選定、折り紙設計空間の具体的パラメータ化、および Quality-Diversity アーカイブ構造。
- **Reward Hacking ソフト閾値・CRN 更新周期・クラウド異常親凍結 TTL の具体値**（元: `REQ-DOM-006`, `REQ-OPS-003`, `REQ-RES-004`）: 暫定ハード上限 `L/D > 18`（対象 $Re, AR$ 確定時に再計算・凍結）未満のソフト要確認閾値（目安 `12`）、CRN スクランブルシードの有限更新周期（世代数または評価数）、瞬時 $L/D$ 判定用の最小対気速度/動圧ガード具体値、およびクラウド実行時に異常親昇格凍結後アイドル／未解消状態から自動 `destroy` へ連動する事前定義 TTL。
- **停滞判定エポック設定スキーマ・`W_min`・強制 `destroy` 保守上界式**（元: `REQ-SCP-005`, `REQ-RES-004`）: すべて候補バッチ評価回数（`eval_since_cal_reset` 増分）単位で統一する `epoch_length_evals`・`epoch_warmup_evals`（既定 `0`）・`W_min`（`1 <= W_min <= 10_000`、起動時 Fail Fast 不変条件 `epoch_length_evals - epoch_warmup_evals >= 2 * W_min`［比例追従域確保時は `>= 4 * W_min` 推奨］）の設定スキーマ、エポック境界方針（`reset` 既定／`carry-over` 時同一 CRN シード再評価）と末尾端数エポック非対象ログ仕様、および強制 `destroy` 復旧時の評価カウンタ未反映分保守上界加算式。
- **Phase 0 最小防壁運用詳細（Stage 1）および多層封じ込めハーネス完全版（Stage 2 送り）**（元: `REQ-OPS-008`）: Stage 1 Phase 0 で稼働する最小 AI バイパス防壁（`RS-1`/`RS-2`・AI 用 PAT `workflows:write = None`・評価系パス変更時 `tools/pr_ops.py` 自動マージ拒否＋人間手動マージ・基本 CI・`holdout_final` 物理分離・`git worktree` 分離）の運用設定、ならびに Stage 2 送りとなる完全封じ込め拡張（`blast_radius` 単一設定ファイル、`core.hooksPath` POSIX `sh` hook、二重隔離 `git archive` Trusted Check / Untrusted Test 物理分離、SSH `allowed_signers` CI 照合、Layer 4 フル 6 系統故障注入スイートおよび機械可読出力・段階有効化カタログ詳細）。
- **テストディレクトリ分類・決定論的記述規約ゲート・退役承認契約の具体仕様**（元: `REQ-OPS-007`, `REQ-OPS-008`）: 許可リスト 3 Tier 6 カテゴリ案（実ファイル発生時に段階有効化；Tier 1 強ロック: `tests/harness/`, `tests/physics/`；Tier 2 通常保護: `tests/tools/`, `tests/core/`［Python 制御コア］, `tests/peripheral/`；Tier 3 時限・原則空: `tests/ephemeral/`［作成時に廃止条件・確認期限・人間承認者メタデータ必須、恒久回帰テスト配置禁止、期限超過時は自動削除せず CI 警告／棚卸し Issue 促し］；ルート直下許可は `tests/conftest.py` および必要時の `tests/__init__.py` のみ；境界 1 以降の C++20/CUDA テストは `ctest -N` 等の別カウンタで監視）、`tools/verify.py` の軽量 AST／ヘッダー検査仕様（`encoding="utf-8"` 明示・BOM なし、Python は shebang/encoding cookie 直後かつ `from __future__ import` 前 docstring・空／再 export のみ `__init__.py` 除外、非 Python 設定／スクリプトは先頭コメント、初回導入時は整備済みディレクトリ＋新規ファイル対象または既存 `.gitignore`/`pyproject.toml` 等の明示除外リストで偽陽性防止）、確定スキーマ／監査ログ必須日時キー（`created_at`, `updated_at`, `submitted_at`, `timestamp_utc` 等）限定の ISO8601 UTC 検査（`tzinfo` 必須・`utcoffset() == 0`・暦日パース、異常系ネガティブテスト入力除外）、および `pytest --collect-only -q` 1 回実行出力の POSIX `/` 正規化による全体＋Tier 別累積件数・`nodeid` 差分比較（`before == 0 && after == 0` の未作成 Tier 許容・Tier 降格を強承認対象扱い）・独立退役 PR の監査メタデータ書式。
