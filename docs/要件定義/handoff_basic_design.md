# 基本設計フェーズへの引き継ぎ事項（非規範・退避文書）

- `normative`: `false`
- `status`: `deferred_handover`
- `updated_at`: `2027-01-02T09:29:56Z`
- 上位目次: [main.md](./main.md)

本書は要件定義書（規範文書）から基本設計詳細を分離退避した非規範メモである。基本設計フェーズの開始時に、本書の各項目を `docs/基本設計/` の設計書へ取り込み確定する。委ねられた値の期限・決める条件・決まるまでの扱いは、[open_issues.md](./open_issues.md) 第 4 節（`DV-xx`）にまとめる。どの値も、第 4 節の `Track` が案を作り、オーナーが承認して凍結する。

## 1. リファレンス検証環境（旧本文付録からの移管・参考情報）

本プロジェクトの初期開発・検証に用いる環境の一例を参考値として記録する（規範要件は特定ハードウェアや GPU アーキテクチャへ固定されない；関連: `REQ-ENV-001`, `REQ-RES-001`, `REQ-RES-004`, `REQ-EXP-005`）。

- **手元開発・検証機例**: Windows 11 または Linux / `Core i7-13700H` / `RTX 4060 Laptop (8 GB VRAM)` / `32 GB RAM` / 空き SSD（日常併用 `interactive`、単独計算時 `dedicated`）
- **任意クラウドバースト例（境界 3-b）**: 単一ノード Vast.ai `RTX 4090 (24 GB VRAM)`（チェックポイント引き継ぎ専用）
- **実機撮影機材例**: iPad（第 10 世代）× 2 台＋DC 駆動フリッカーレス照明（2 台とも背面 4K 60fps。2 台目の記録が使えない投射は、着地した場所によらず主解析から外す；`[仮定/要確認]`［`OI-21`］）

## 2. 既存要件定義からの移管事項（基本設計で確定）

- **タイブレーク辞書式順序**（元: `REQ-DOM-003`）: 主目的スコア差 `0.05 s` 以内の候補間での優先順序（例：工程数 → 最大層数）。
- **Top 50 全機 OOS 劣化超過時のフォールバック詳細**（元: `REQ-DOM-006`）: Top 50 枠拡大手順（未使用シード再検証・Top 100 拡大後 0 機時の Fail-Closed 停止・優勝機の決定後に 1 回だけ行う `seed_final_cert` の検証は規範必須；検証を決定の後に行うことは `[仮定/要確認]`［`OI-17`］）、中点 4 点第 2 段階精検証の $N_{\text{mid,fine}}$・SE ガード係数・多重判定制御、および $N_{\text{oos}}$ 増加時の具体基準。
- **片持ち梁スクリーニング $I_{\text{eff}}$ 補間式・許容たわみ比の確定値**（元: `REQ-PHY-002`）: 境界 3-a 時の代表折り返し試験片（2 層・4 層、各 $n \ge 3$ 試験片の中央値・ばらつき）実測から校正する有界補間経験係数の具体算定式（8〜12 層等への外挿時は必ず $\sum I_i \le I_{\text{eff}} \le I_{\text{bonded}}$ にクランプし、6 層超への外挿時は無接着下界側の保守的適用または外挿不確かさ注記を付与）、射出時 $V_{\max}$ の軽量座屈/折損ガード具体式、および許容たわみ比 $\delta_{\text{tip}}/L_{\text{wing}}$ の基本設計確定値。
- **ULP の数え方と自由度の計算手順**（元: `REQ-RES-005` (a), `REQ-PHY-005` (3b)）: ULP は $m = \max(|a|, |b|)$ の刻みで数え、FP64 は `math.ulp(m)`、FP32 は binary32 の `ulp_f32(m)` を使う（$m = \pm 0.0$ は最小の正の非正規化数：FP32 $2^{-149}$・FP64 $2^{-1074}$、最大有限値では下位隣接間隔 `m - nextafter(m, 0)`。`np.spacing(FLT_MAX)` が `inf` を返す場合を避ける）。$\nu_{\text{eff}}$ は、二乗で桁があふれないように $s_{\max} = \max(\text{SE}_{\text{sim}}, \text{SE}_{\text{real}})$ で正規化した $r_i = \text{SE}_i / s_{\max},\ u_i = r_i^2$ から $\nu_{\text{eff}} = (u_{\text{sim}} + u_{\text{real}})^2 / (u_{\text{sim}}^2/\nu_{\text{sim}} + u_{\text{real}}^2/\nu_{\text{real}})$ で求める。
- **離手条件の 2 次 OLS の計算式**（元: `REQ-EXP-006` (3b)）: 中点で正規化した時刻 $u = (t - t_{\text{mid}}) / (\Delta t_{\text{ols}}/2)$（$t_{\text{mid}} = (t_{\min} + t_{\max})/2,\ \Delta t_{\text{ols}} = t_{\max} - t_{\min} > 0,\ u \in [-1, 1]$）で水平・鉛直の 2 次 OLS を解く。離手評価点 $u_0 = (t_0 - t_{\text{mid}})/(\Delta t_{\text{ols}}/2)$ で、速度は $\hat{v}_x(t_0) = \frac{2}{\Delta t_{\text{ols}}}(\hat{\beta}_{x,1} + 2\hat{\beta}_{x,2} u_0)$（$\hat{v}_z(t_0)$ も同様）、加速度は $\hat{a}_z = \frac{8}{\Delta t_{\text{ols}}^2}\hat{\beta}_2,\ \text{SE}(\hat{a}_z) = \frac{8}{\Delta t_{\text{ols}}^2}\text{SE}(\hat{\beta}_2)$（$n \ge 4,\ \nu = n-3 \ge 1$ のとき）とする。`fit_residual_px` は $\text{fit\_residual\_m} \times \text{scale\_px\_per\_m}$ で求める。
- **ID 台帳とカタログの保存設定**（元: `REQ-DAT-002`, `REQ-DAT-003`）: SQLite の WAL モード、主要キーへのインデックス、制約の書き方。
- **Gate A 保存許容値・Gate A+ および Gate B 厳密化詳細**（元: `REQ-PHY-001`, `REQ-RES-005`）: Gate A 無重力無空力時の並進インパルス・全角インパルス相対保存許容値 $\epsilon_P, \epsilon_L$ の具体値、Gate A 主慣性モーメント正定値下限 $\epsilon_{\min}$（$I_{\min} \ge \epsilon_{\min} I_{\max} > 0$；薄板機体の最小主慣性比および FP64 数値条件数評価に基づき物理検証担当［Track P］が案を作り、境界 1 暫定構造凍結前までにオーナー承認のうえ `physics_invariants.json` へ凍結）、Gate A の積分時間・初期条件と短時間対称試験の長さ、Gate A+ の古典解析解（(2a)〜(2d)）のうち、Phugoid 周期（(2c)）以外の 3 点（円盤/楕円体形状の $\mathbf{M}_a$ 解析解一致・定常直線滑空平衡解・真空放物線および終端落下速度一致）の FP64 定量許容誤差（基本設計時の積分器・形状離散化精度に基づき物理検証担当［Track P］が案を作り、境界 1 暫定構造凍結前までにオーナー承認のうえ `physics_invariants.json` へ凍結）と Phugoid 試験の縦静安定の下限、Gate A+ (2f) 独立 2D 剛体 3DoF 検算の定常滑空角・沈下率・ピッチ振動の比較量の定義と許容誤差（物理検証担当［Track P］が案を作り、境界 1 暫定構造凍結前までにオーナー承認のうえ `physics_invariants.json` へ凍結）、Gate B の軌道異常とみなす条件と刻み幅を半分にした再計算とのずれの許容値、Gate B 方式 (b) 無次元非保存仕事 $|\int P_{\text{nc}}\,dt|/E_0$ の上限値（境界 1 実測確定後に `gate_tuning_provisional.json` へ凍結）、Gate B の FP64 対比滞空時間誤差上限・順位相関下限の具体数値、不変仕様 `physics_invariants.json` と経験閾値 `gate_tuning_provisional.json` のスキーマ詳細、および 1 評価レイテンシ目標（ベンチマーク実測後設定）。
- **$\mu + 3\sigma$ 統計窓・ロバスト統計定数・定数出力退化閾値の具体設計**（元: `REQ-OPS-003`）: ウォームアップ 200 評価後の統計窓（全履歴 vs 直近窓長）、上限 `robust_upper` の式（例: `median + 3*MAD_scaled`、またはトリム $\mu + 3\sigma$。`MAD == 0` かつ $\sigma > 0$ のタイ集中時はトリム $\mu + 3\sigma$ へ切り替える）、最小標本数 $n_{\min}$、`MAD_scaled` 正規換算係数（例: $1.4826$）、トリム率、$\sigma = 0$ / $\sigma_{\text{trim}} = 0$ 時の最小マージン $\epsilon$、ならびに定数出力退化検知（`degenerate_constant_output`）の監視対象出力ベクトル一覧（既定: 主目的 `cvar_10` および速度別 `cvar_10`）と `atol > 0`・`rtol >= 0` 具体値（例: `atol = 1e-9 s`, `rtol = 1e-6`）。
- **固定チャンクサイズおよび AC 抜去時の長時間ジョブ例外**（元: `REQ-RES-002`）: 簡易バッテリーポーリング（`psutil.sensors_battery()` 等；専用の `PowerMonitor` 抽象および動的チャンク調整は不採用）の固定チャンクサイズ具体値（1 チャンク目安 `<= 60 秒`）、および CFD 等の長時間単体ジョブ安全中断・次回再開例外の具体手順。
- **3 点編集ロック対象ディレクトリの具体パス**（元: `REQ-OPS-007`）: ①物理カーネル境界、②Gate 基準値・参照ポーラー・校正定数・CI 設定、③`holdout_final`・データ隔離ルールに対応する具体ディレクトリ／パス一覧。
- **秘密マスク正規表現単一リスト**（元: `REQ-OPS-002`, `REQ-OPS-005`, `REQ-SEC-001`）: 共通マスク対象パターン一覧と擬似シークレット単体テスト仕様。
- **PC 外バックアップ冗長構成詳細**（元: `REQ-DAT-005`）: 空間冗長（別媒体 2 箇所）×時間冗長（保持世代数；`DV-46`）の具体構成。
- **低 Re 参照データセットと最大積分時間**（元: `REQ-PHY-002`）: 参照する風洞データの選定と利用条件の確認、回帰の誤差指標と合格基準、および最大積分時間 $T_{\text{int,max}}$ の値。
- **6 機体校正の条件数上限**（元: `REQ-PHY-005`）: 校正行列の数値条件の評価方法と上限値。
- **折り可能性検査の数値許容誤差**（元: `REQ-DOM-002`）: 内部頂点の角度条件と閉合条件を浮動小数点で比べるときの許容誤差。
- **別シード比較の方法と基準**（元: `REQ-RES-005` (c)）: $\text{CVaR}_{10}$ の許容差と対応なし TOST のどちらを使うか、同等性区間・有意水準・最小標本数。

## 3. 新規申し送り事項（要件分割・監査で抽出した基本設計詳細）

- **ビルド定義必須フラグ検査・丸め差回帰許容差・`-DEIGEN_MPL2_ONLY` 常時付与**（元: `REQ-ENV-001`, `REQ-SCP-007`）: `CMakeLists.txt` 等のビルド定義に対する必須フラグ（`-ftz=false -prec-div=true -prec-sqrt=true --fmad=false`・`-ffp-contract=off` / `/fp:strict`・浮動小数点 `atomicAdd` 禁止・C++20/CUDA 全翻訳単位への `-DEIGEN_MPL2_ONLY` 無条件常時付与）の自動検査テスト実装、および丸め差回帰テストにおけるクロスプラットフォーム `rtol`/`atol` 許容差の具体値（独自の `compile_commands.json` パーサおよび `.d` depfile / `/showIncludes` ヘッダ走査は Stage 1 不採用）。
- **Python バインディング方式**（元: `REQ-ENV-001`, `REQ-ENV-002`）: C++20/CUDA 単一ソースを Python 3.12 から呼び出すバインディング手段（例：nanobind / pybind11 / ctypes 等）の選定。
- **6×6 連立方程式ソルバ方式**（元: `REQ-PHY-001`, `REQ-SCP-007`）: Eigen 直接依存禁止下で $(\mathbf{M}_b + \mathbf{M}_a)\dot{\boldsymbol{\nu}} = \mathbf{f}$ を解く小規模 6×6 固定サイズソルバ（例：部分ピボット付きガウス消去／Cholesky 等）の実装詳細。
- **JSON 正規化シリアライザ選定**（元: `REQ-RES-003`, `REQ-PHY-005`）: `cal_set_hash` の RFC 8785 JCS 正規化を実装するライブラリまたは自前最小実装の選定。
- **設定のハッシュ（`config_hash`）に含める項目の一覧**（元: `REQ-RES-003` (3)）: 探索の結果を変える設定（手法、初期集団の作り方、エポック、しきい値、探索シード）を含め、端末の運転の設定・ログの詳しさ・出力先のように結果を変えないものは含めない。正規化の方法は `cal_set_hash` と同じにする。
- **Windows アトミック置換リトライと標準ライブラリ境界検査詳細**（元: `REQ-DAT-001`, `REQ-DAT-004`, `REQ-OPS-002`）: `os.replace()` 実行時のウイルススキャナ等による一時ロックに対するリトライ回数・バックオフ間隔、および `resolve()` 前全要素の `is_symlink()`/`os.path.isjunction()`＋`resolve(strict=False).is_relative_to()` 共通ヘルパ実装（Win32 リパースタグ個別走査は Stage 1 不採用）。
- **4 階層小文字固定 ASCII ID バリデータ・採番実装詳細**（元: `REQ-DAT-003`）: 規範正規表現（`design_id`=`^d[0-9]{4}\Z`、`print_batch_id`=`^d[0-9]{4}_b[0-9]{2}\Z`、`specimen_id`=`^d[0-9]{4}_b[0-9]{2}_s[0-9]{2}\Z`、`flight_trial_id`=`^d[0-9]{4}_b[0-9]{2}_s[0-9]{2}_[tm][0-9]{2}\Z`；`re.fullmatch` または `\Z` 終端必須）の採番・検証ユーティリティ詳細（Crockford Base32・Damm 準群 order 32・7 段正規化・`slate_alias` 二重管理は Stage 1 廃止）。
- **3 点ロックの人間運用防壁設定（Stage 1）およびサーバ側強制承認（Stage 2）**（元: `REQ-OPS-007`）: 個人 1 アカウント運用における GitHub Pro Rulesets 段階適用（`RS-1`→`CI-1`→`RS-2`、`Required approvals = 0`・`Code Owners = OFF`）・AI 用 PAT 権限剥奪・評価系およびロック対象パス変更時の `tools/pr_ops.py` 自動マージ拒否＋人間手動レビュー・マージ手順。AI 用 PAT には `actions:write` / `workflows:write` / `administration:write` を付けない（サーバ側強制承認・人間専用 SSH 署名鍵の `allowed_signers` CI 照合・Trusted Base 分離は、`REQ-OPS-008` と整合して別アカウント移行または Stage 2 送り。ローカル AI プロファイルおよび Windows GCM 分離手順の正本は `.agents/projects.md`）。
- **本番はりぼて静的検査の除外実装**（元: `REQ-SCP-004`, `REQ-OPS-007`）: `Protocol` や `@abstractmethod` 等の正当な抽象定義を誤検知しない AST 検査除外ルール。
- **人間専用操作の確認手段の選定**（元: `REQ-OPS-002` (6)）: AI エージェントの実行環境から使えない確認手段の候補（対話端末での確認入力、AI に渡さない確認用の秘密、別の OS アカウントなど）の比較と選定。
- **CLI 具体終了コード番号割り当て**（元: `REQ-OPS-001`）: 非ゼロ 3 区分（設定/スキーマ Fail Fast・システム/実行エラー・ドメイン/物理棄却）への具体整数値マッピング。
- **Spearman $\rho$ 算出（FP64 評価前提）の分散下限 `eps > 0` 確定値**（元: `REQ-SCP-001`）: 平均順位ベクトル間の Pearson 相関係数算出時に定数配列や全同順位配列による丸め誤差での誤通過を遮断する `var <= eps` の具体値 `eps > 0`（基本設計で決定し、境界 1 完了前までにオーナー承認により固定する）。
- **初期主探索アルゴリズム族・外部同期ツール・設計空間構成的表現・QD アーカイブ構造**（元: `REQ-SCP-001`, `REQ-DOM-002`, `REQ-DOM-007`, `REQ-RES-004`）: Stage 1 初期の単一進化的／品質多様性（QD）探索アルゴリズム族 1 系統の具体選定とハイパーパラメータ受け皿、クラウドチェックポイント外部同期ツール選定、折り紙設計空間の具体的パラメータ化、および Quality-Diversity アーカイブ構造（手法の選定とアーカイブの軸は `DV-48`）。
- **Reward Hacking ソフト閾値・CRN 更新周期・クラウド異常親凍結 TTL の具体値**（元: `REQ-DOM-006`, `REQ-OPS-003`, `REQ-RES-004`）: 暫定ハード上限 `L/D > 18`（対象 $Re, AR$ 確定時に再計算・凍結）未満のソフト要確認閾値（目安 `12`）、CRN スクランブルシードの有限更新周期（世代数または評価数）、瞬時 $L/D$ 判定用の最小対気速度/動圧ガード具体値、およびクラウド実行時に異常親昇格凍結後アイドル／未解消状態から自動 `destroy` へ連動する事前定義 TTL。
- **停滞判定エポック設定スキーマ・`W_min`・強制 `destroy` 保守上界式**（元: `REQ-SCP-005`, `REQ-RES-004`）: すべてその探索の候補バッチ評価回数（主探索では `eval_since_cal_reset` の増分）単位で統一する `epoch_length_evals`・`epoch_warmup_evals`（既定 `0`）・`W_min`（`1 <= W_min <= 10_000`、起動時 Fail Fast 不変条件 `epoch_length_evals - epoch_warmup_evals >= 2 * W_min`［比例追従域確保時は `>= 4 * W_min` 推奨］と `epoch_length_evals >= 1_000`）の設定スキーマ、正常評価が 200 に届くまでエポックの切り替えを延ばす処理、エポック境界方針（`reset` 既定／`carry-over` 時同一 CRN シード再評価）と末尾端数エポック非対象ログ仕様、および強制 `destroy` 復旧時の評価カウンタ未反映分保守上界加算式。
- **Phase 0 最小防壁運用詳細（Stage 1）および多層封じ込めハーネス完全版（Stage 2 送り）**（元: `REQ-OPS-008`）: Stage 1 Phase 0 で稼働する最小 AI バイパス防壁（`RS-1`/`RS-2`・AI 用 PAT `workflows:write = None`・評価系パス変更時 `tools/pr_ops.py` 自動マージ拒否＋人間手動マージ・基本 CI・`holdout_final` 物理分離・`git worktree` 分離）の運用設定、ならびに Stage 2 送りとなる完全封じ込め拡張（`blast_radius` 単一設定ファイル、`core.hooksPath` POSIX `sh` hook、二重隔離 `git archive` Trusted Check / Untrusted Test 物理分離、SSH `allowed_signers` CI 照合、Layer 4 フル 6 系統故障注入スイートおよび機械可読出力・段階有効化カタログ詳細）。
- **テストディレクトリ分類・決定論的記述規約ゲート・退役承認契約の具体仕様**（元: `REQ-OPS-007`, `REQ-OPS-008`）: 許可リスト 3 Tier 6 カテゴリ案（実ファイル発生時に段階有効化；Tier 1 強ロック: `tests/harness/`, `tests/physics/`；Tier 2 通常保護: `tests/tools/`, `tests/core/`［Python 制御コア］, `tests/peripheral/`；Tier 3 時限・原則空: `tests/ephemeral/`［作成時に廃止条件・確認期限・人間承認者メタデータ必須、恒久回帰テスト配置禁止、期限超過時は自動削除せず CI 警告／棚卸し Issue 促し］；ルート直下許可は `tests/conftest.py` および必要時の `tests/__init__.py` のみ；境界 1 以降の C++20/CUDA テストは `ctest -N` 等の別カウンタで監視）、`tools/verify.py` の軽量 AST／ヘッダー検査仕様（`encoding="utf-8"` 明示・BOM なし、Python は shebang/encoding cookie 直後かつ `from __future__ import` 前 docstring・空／再 export のみ `__init__.py` 除外、非 Python 設定／スクリプトは先頭コメント、初回導入時は整備済みディレクトリ＋新規ファイル対象または既存 `.gitignore`/`pyproject.toml` 等の明示除外リストで偽陽性防止）、確定スキーマ／監査ログ必須日時キー（`created_at`, `updated_at`, `submitted_at`, `timestamp_utc` 等）限定の ISO8601 UTC 検査（`tzinfo` 必須・`utcoffset() == 0`・暦日パース、異常系ネガティブテスト入力除外）、および `pytest --collect-only -q` 1 回実行出力の POSIX `/` 正規化による全体＋Tier 別累積件数・`nodeid` 差分比較（`before == 0 && after == 0` の未作成 Tier 許容・Tier 降格を強承認対象扱い・Tier をまたぐ移動は `--no-renames` の差分で $\text{count}(\text{Tier} \le k)$ が減らないことを確認）・独立退役 PR の監査メタデータ書式。

## 4. 並列開発 5 トラック編成・Sync ポイント・単機 GPU 排他スロット

複数人・複数 AI エージェント（`git worktree` 並列ブランチ）での並行開発を前提に、1〜53 位の直線連番は置かず **[traceability_matrix.md](./traceability_matrix.md) の `exit_boundary`（`phase_0a`〜`boundary_3c`）× 並列 Wave（DAG 自動導出）× 分野別 5 トラック** でスケジューリングする（規範 SSOT へ可変な担当列は混ぜず、本節を非規範運用ガイドとして分離する）。

### 4.1 分野別 5 トラック主担当（全 53 ID 排他割当）

| Track | 主責務 | 件数 | 主担当要件 ID | 主な所有ディレクトリ（`tests/` は既存 3-Tier 6 カテゴリ準拠） |
| --- | --- | --- | --- | --- |
| **Track G** | ガバナンス・CI・ハーネス | 8 | `REQ-SCP-003, 004, 006, 007`, `REQ-OPS-006, 007, 008`, `REQ-ENV-001`（`phase_0a/0b` Python 部） | `tools/`, `.github/workflows/`, `pyproject.toml`, `uv.lock`, `tests/harness/`, `tests/tools/` |
| **Track P** | 幾何・物理・数値検証 | 12 | `REQ-DOM-001, 002, 003, 004, 005`, `REQ-ENV-002`, `REQ-PHY-001, 002, 003, 004, 005`, `REQ-RES-005` | `CMakeLists.txt`, `src/milcy/geometry/`, `src/milcy/physics/kernel/`, `src/milcy/physics_verify/`, `tests/physics/` |
| **Track O** | 探索・最適化・安全床・予算 | 7 | `REQ-DOM-006, 007`, `REQ-SCP-005`, `REQ-OPS-003`, `REQ-RES-001, 002, 004` | `src/milcy/search/`, `src/milcy/guard/`, `tests/core/` |
| **Track D** | データ・永続化・CLI・運用 | 13 | `REQ-DAT-001, 002, 003, 004, 005`, `REQ-SEC-001`, `REQ-RES-003, 006`, `REQ-OPS-001, 002, 004, 005`, `REQ-SCP-008` | `src/milcy/data/`, `src/milcy/cli/`, `tests/core/`, `tests/peripheral/` |
| **Track E** | 印刷・実機実験・撮影・校正 | 13 | `REQ-PRT-001, 002`, `REQ-EXP-001, 002, 003, 004, 005, 006`, `CAL-001, 002, 003`, `REQ-SCP-001, 002` | `src/milcy/print/`, `src/milcy/experiment/`, `tests/peripheral/` |

- **所有境界の細則**: Track P 内で純粋物理カーネル（`src/milcy/physics/kernel/`）と検証ハーネス（`src/milcy/physics_verify/`：`REQ-RES-005` TOST / `REQ-PHY-004`）を物理分離し、`REQ-SCP-004` (1) の静的検査対象を純粋カーネルへ厳密限定する。`boundary_1` で `REQ-ENV-001` の C++/CUDA バインディング追加に伴い `pyproject.toml`/`uv.lock` を更新する場合は「Track P 提案＋Track G レビュー」で処理する。
- **跨ぎ要件の副担当引継**: `REQ-DOM-001`（幾何定義=P / 実紙保管ラベル隔離・0.01 g 検品=E）、`REQ-DAT-005`（検証スクリプト=D / SSD 調達・実録画退避=E）、`REQ-OPS-005`（基盤=D / クラウド時 `.cloud_alerts` 疎通=O）。
- **並列 PR・worktree 運用規律**: 作業ツリーは `../worktrees/<branch>`（`/`→`-`）へ統一し、1 トラック同時オープン PR 上限を 1〜2 件とする。並行 PR で同日連番 ADR が衝突した場合は後続 PR がマージ前にリベース再採番＋`docs/adr/README.md` 更新を行う。`tools/verify.py` は「全 53 ID 網羅（重複/欠落 fail-closed）＋DAG Wave 自動導出」を強制し、PR パス所有境界はレビュー運用側で管理する。

### 4.2 境界別 Sync ポイントと単機 GPU 排他スロット

- **Sync-0（`phase_0a` 出口）**: `REQ-OPS-008`＋`REQ-OPS-007` 合格で全トラックの `src/` マージ解禁（ハーネス沼防止タイムボックス目安: 3〜5 PR または 1 週間）。
- **Sync-1（`boundary_1` Wave 0〜1 契約先行ロック）**: `DAT-001/003`/`SEC-001`、`DOM-001/002/005`、`ENV-001/002`、`RES-001` に加え、**共有定数（$T_{\text{floor}}=0.05\text{ s}, g, R_d$, Sutherland）・`FRD↔NED↔mivio` 4 象限ゴールデン fixture・バッチ物理評価 ABI（乱数種生成は Track O 側、`CG/AC`・$\partial C_m/\partial\alpha$ 出力・FP32/FP64 精度境界）・`CAL-003`/退避ハッシュ台帳フォーマット** を最小 PR で先行マージする。
- **Sync-2（`boundary_1` Wave 2〜3 中間合流）**: `EXP-001 -> PRT-001/PHY-002/DOM-003`、`RES-003 -> RES-005/004`、`PHY-001a -> OPS-003`、`PRT-001 -> OPS-001`、および実務引き渡し `REQ-EXP-005 (E) -> REQ-DAT-005 (D)`（無投擲 1 クリップ）を合流させる。併せて Track O 内部の極小契約 1 PR（`REQ-SCP-005`/`REQ-OPS-003`/`REQ-RES-004` 共通の 3 資源カウンタ schema・`!isfinite` 停止則・`pending` 100 件/500 MB 凍結→出力抑制→TTL `destroy` 状態遷移・原因コード enum）を先行固定する。
- **Sync-3（`boundary_1` 後半収束）**: `REQ-DOM-006`/`REQ-OPS-003` は前半 Wave で純数理・ルール単体検証に留め、Track P が `REQ-PHY-001` 有空力・Gate B → `REQ-PHY-005` 暫定構造凍結を収束させた後に実カーネル結合を行う。
- **単機 GPU 排他スロットと実行順**: `REQ-PHY-001`（Gate B）, `REQ-RES-005`, `REQ-RES-001`（2 時間負荷）, `REQ-RES-002`（固定チャンク境界［目安 `<= 60 s`］・簡易バッテリーポーリング・熱保護）, `REQ-RES-004`（ローカル参考ベンチ）, `REQ-OPS-003`, `REQ-DOM-006` は単一 GPU 排他ロック配下（`dedicated` 固定＋熱クールダウン）で実行する。境界 1 結合段の実行順は **① ローカル `provisional` 参考スループット計測 → ② `REQ-RES-002`（固定チャンク確定）→ ③ `REQ-OPS-003`（誤発火校正）→ ④ `REQ-DOM-006`（試行探索・スクランブル間分散実測・FP64 OOS 結合）** とし、境界 3-a ベースライン凍結直後に `calibrated` 条件で再ベンチマークして `Unlock 4/4` ③ の 6 上限を確定する。
- **Sync-B3a（`boundary_3a` 科学 3 ステップ）**: `Step 1: CAL-001 / CAL-003(SE_real)` → `Sync-B3a (CAL-001 -> REQ-PHY-004)` → `Step 2: REQ-PHY-004 / CAL-003(SE_sim)` → `Step 3: REQ-SCP-001 MVP -> REQ-PHY-005 Phase (2) 凍結 -> CAL-002 & calibrated 再ベンチ` を厳守する。
- **境界 3-b クラウド解禁順**: `REQ-OPS-005` クラウド緊急アラート疎通 → `REQ-RES-004` 最短 TTL 自動 `destroy` スモークテスト（実発報確認含む）→ 本探索解禁。
