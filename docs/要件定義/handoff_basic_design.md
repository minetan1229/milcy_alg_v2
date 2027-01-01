# 基本設計フェーズへの引き継ぎ事項（非規範・退避文書）

- `normative`: `false`
- `status`: `deferred_handover`
- `updated_at`: `2026-12-31T21:35:00Z`
- 上位目次: [main.md](./main.md)

本書は要件定義書（規範文書）から基本設計詳細を分離退避した非規範メモである。本 PR（要件定義フェーズ）では `docs/基本設計/` に着手せず、基本設計フェーズ開始時に本書の各項目を設計書へ取り込み確定する。

## 1. リファレンス検証環境（旧本文付録からの移管・参考情報）

本プロジェクトの初期開発・検証に用いる環境の一例を参考値として記録する（規範要件は特定ハードウェアや GPU アーキテクチャへ固定されない；関連: `REQ-ENV-001`, `REQ-RES-001`, `REQ-RES-004`, `REQ-EXP-005`）。

- **手元開発・検証機例**: Windows 11 または Linux / `Core i7-13700H` / `RTX 4060 Laptop (8 GB VRAM)` / `32 GB RAM` / 空き SSD（日常併用 `interactive`、単独計算時 `dedicated`）
- **任意クラウドバースト例（境界 3-b）**: 単一ノード Vast.ai `RTX 4090 (24 GB VRAM)`（チェックポイント引き継ぎ専用）
- **実機撮影機材例**: iPad（第 10 世代）× 2 台＋DC 駆動フリッカーレス照明（1 台目背面 4K 60fps 必須、2 台目欠損かつ画角外着地発生時はブロック単位隔離）

## 2. 既存要件定義からの移管事項（基本設計で確定）

- **タイブレーク辞書式順序**（元: `REQ-DOM-003`）: 主目的スコア差 `0.05 s` 以内の候補間での優先順序（例：工程数 → 最大層数）。
- **Top 50 全機 OOS 劣化超過時のフォールバック詳細**（元: `REQ-DOM-006`）: Top 50 枠拡大手順（未使用シード再検証および最終選出前 `seed_final_cert` 確定再評価は規範必須）および $N_{\text{oos}}$ 増加時の具体基準。
- **片持ち梁スクリーニング $I_{\text{eff}}$ 算定式・許容たわみ比の確定値**（元: `REQ-PHY-002`）: 規範上下界（無接着 $\sum I_i$ 〜 剛体接着）内の具体 $I_{\text{eff}}$ 算定式、射出時座屈ガード具体式、および許容たわみ比 $\delta_{\text{tip}}/L_{\text{wing}}$ の基本設計確定値。
- **Gate A+ / Gate B 厳密化詳細**（元: `REQ-PHY-001`, `REQ-RES-005`）: Gate A+ (2c) 独立 2D 剛体 3DoF 検算の定常滑空角・沈下率・ピッチ振動の許容誤差（境界 1 完了前までにオーナー承認により `physics_invariants.json` へ凍結）、Gate B 方式 (b) 無次元非保存仕事 $|\int P_{\text{nc}}\,dt|/E_0$ の上限値（境界 1 実測確定後に `gate_tuning_provisional.json` へ凍結）、FP64 対比の滞空時間誤差上限・順位相関下限の具体数値、不変仕様 `physics_invariants.json` と経験閾値 `gate_tuning_provisional.json` のスキーマ詳細、1 評価レイテンシ目標（ベンチマーク実測後設定）。
- **$\mu + 3\sigma$ 統計窓およびロバスト統計定数の具体設計**（元: `REQ-OPS-003`）: ウォームアップ 200 評価後の統計窓（全履歴 vs 直近窓長）、最小標本数 $n_{\min}$、`MAD_scaled` 正規換算係数（例: $1.4826$）、トリム率、および $\sigma = 0$ / $\sigma_{\text{trim}} = 0$ 時の最小マージン $\epsilon$ の具体値。
- **AC 抜去時の長時間ジョブ例外**（元: `REQ-RES-002`）: CFD 等の長時間単体ジョブ安全中断・次回再開例外の具体手順。
- **3 点編集ロック対象ディレクトリの具体パス**（元: `REQ-OPS-007`）: ①物理カーネル境界、②Gate 基準値・参照ポーラー・校正定数・CI 設定、③`holdout_final`・データ隔離ルールに対応する具体ディレクトリ／パス一覧。
- **秘密マスク正規表現単一リスト**（元: `REQ-OPS-002`, `REQ-OPS-005`, `REQ-SEC-001`）: 共通マスク対象パターン一覧と擬似シークレット単体テスト仕様。
- **PC 外バックアップ冗長構成詳細**（元: `REQ-DAT-005`）: 空間冗長（別媒体 2 箇所）×時間冗長（保持世代数）の具体構成。

## 3. 新規申し送り事項（要件分割・監査で抽出した基本設計詳細）

- **コンパイラフラグ具体文字列と実効ログ検証実装**（元: `REQ-ENV-001`）: `REQ-ENV-001` の規範要件（`compile_commands.json`/詳細ログからの `-Xcompiler`・`-ftz=false -prec-div=true -prec-sqrt=true --fmad=false`・`-ffp-contract=off` / `/fp:strict`・浮動小数点 `atomicAdd` 禁止・推移的 Eigen 時のみ `-DEIGEN_MPL2_ONLY` 検証）を実装する具体 CMake/CI パーサ詳細（Windows では Ninja または詳細ビルドログを使用）。
- **Python バインディング方式**（元: `REQ-ENV-001`, `REQ-ENV-002`）: C++20/CUDA 単一ソースを Python 3.12 から呼び出すバインディング手段（例：nanobind / pybind11 / ctypes 等）の選定。
- **6×6 連立方程式ソルバ方式**（元: `REQ-PHY-001`, `REQ-SCP-007`）: Eigen 直接依存禁止下で $(\mathbf{M}_b + \mathbf{M}_a)\dot{\boldsymbol{\nu}} = \mathbf{f}$ を解く小規模 6×6 固定サイズソルバ（例：部分ピボット付きガウス消去／Cholesky 等）の実装詳細。
- **JSON 正規化シリアライザ選定**（元: `REQ-RES-003`, `REQ-PHY-005`）: `cal_set_hash` の RFC 8785 JCS 正規化を実装するライブラリまたは自前最小実装の選定。
- **Windows アトミック置換リトライ詳細**（元: `REQ-DAT-004`）: `os.replace()` 実行時のウイルススキャナ等による一時ロックに対するリトライ回数・バックオフ間隔。
- **Damm 準群（order 32）テーブル実装詳細**（元: `REQ-DAT-003`）: 単一仕様定数として固定する 32×32 弱完全反対称準群表（または $\mathbb{F}_{32}$ 原始多項式＋生成式）の具体定義と版数・ハッシュ管理。
- **3 点ロックの人間専用承認機構設定**（元: `REQ-OPS-007`）: `REQ-OPS-007` の脅威モデル（Private Free の検知限定 vs Pro/Public サーバ側ロック／トークン権限剥奪＋外部鍵許可リスト）に対応する具体 GitHub 設定手順。
- **本番はりぼて静的検査の除外実装**（元: `REQ-SCP-004`, `REQ-OPS-007`）: `Protocol` や `@abstractmethod` 等の正当な抽象定義を誤検知しない AST 検査除外ルール。
- **CLI 具体終了コード番号割り当て**（元: `REQ-OPS-001`）: 非ゼロ 3 区分（設定/スキーマ Fail Fast・システム/実行エラー・ドメイン/物理棄却）への具体整数値マッピング。
- **外部同期ツール実装・設計空間構成的表現・QD アーカイブ構造**（元: `REQ-DOM-002`, `REQ-DOM-007`, `REQ-RES-004`）: クラウドチェックポイント外部同期ツール選定、折り紙設計空間の具体的パラメータ化、Quality-Diversity アーカイブ構造。
- **Reward Hacking ソフト閾値・CRN 更新周期・クラウド異常親凍結 TTL の具体値**（元: `REQ-DOM-006`, `REQ-OPS-003`, `REQ-RES-004`）: ハード上限 `L/D > 25` 未満のソフト要確認閾値、CRN スクランブルシードの有限更新周期（世代数または評価数）、瞬時 $L/D$ 判定用の最小対気速度/動圧ガード具体値、およびクラウド実行時に異常親昇格凍結後アイドル／未解消状態から自動 `destroy` へ連動する事前定義 TTL。
- **停滞判定ローリング窓下限 `W_min`・強制 `destroy` 保守上界式**（元: `REQ-SCP-005`, `REQ-RES-004`）: `clamp(0.25 * n_eval_in_epoch, W_min, 10_000)` の `W_min` 具体値、および強制 `destroy` 復旧時の評価カウンタ未反映分保守上界加算式。
- **多層封じ込めハーネス具体実装・運用目安**（元: `REQ-OPS-008`）: `blast_radius` 単一設定ファイル（`snake_case` キー・正本パス）の具体初期閾値・例外検証条件、`core.hooksPath` による Windows 11 / Linux 共通 POSIX `sh` hook セットアップ手順、Trusted Check / Untrusted Test 物理分離の GitHub Actions 実装詳細、機械可読出力の最小キー（`layer`, `scenario_id`, `status`, `reason_code`）および `DEFERRED_TO_LAYER2` 表現、毎 PR 軽量スモーク vs フル故障注入の対照表、ローカル pre-commit レイテンシ目標（例: 10 秒以内）と CI 実行時間・コスト棚卸し基準、Rulesets 設定ドリフト確認手順（手動チェックまたは `Administration: read` 権限前提の定期監査）、および境界 1〜3 段階有効化時の物理・研究故障注入カタログ詳細。
- **テストディレクトリ分類・決定論的記述規約ゲート・退役承認契約の具体仕様**（元: `REQ-OPS-007`, `REQ-OPS-008`）: 許可リスト 3 Tier 6 カテゴリ案（実ファイル発生時に段階有効化；Tier 1 強ロック: `tests/harness/`, `tests/physics/`；Tier 2 通常保護: `tests/tools/`, `tests/core/`［Python 制御コア］, `tests/peripheral/`；Tier 3 時限・原則空: `tests/ephemeral/`［作成時に廃止条件・確認期限・人間承認者メタデータ必須、恒久回帰テスト配置禁止、期限超過時は自動削除せず CI 警告／棚卸し Issue 促し］；ルート直下許可は `tests/conftest.py` および必要時の `tests/__init__.py` のみ；境界 1 以降の C++20/CUDA テストは `ctest -N` 等の別カウンタで監視）、`tools/verify.py` の軽量 AST／ヘッダー検査仕様（`encoding="utf-8"` 明示・BOM なし、Python は shebang/encoding cookie 直後かつ `from __future__ import` 前 docstring・空／再 export のみ `__init__.py` 除外、非 Python 設定／スクリプトは先頭コメント、初回導入時は整備済みディレクトリ＋新規ファイル対象または既存 `.gitignore`/`pyproject.toml` 等の明示除外リストで偽陽性防止）、確定スキーマ／監査ログ必須日時キー（`created_at`, `updated_at`, `submitted_at`, `timestamp_utc` 等）限定の ISO8601 UTC 検査（`tzinfo` 必須・`utcoffset() == 0`・暦日パース、異常系ネガティブテスト入力除外）、および `pytest --collect-only -q` 1 回実行出力の POSIX `/` 正規化による全体＋Tier 別累積件数・`nodeid` 差分比較（`before == 0 && after == 0` の未作成 Tier 許容・Tier 降格を強承認対象扱い）・独立退役 PR の監査メタデータ書式。
- **Spearman $\rho$ 分散ゼロ判定閾値 `eps` の具体値**（元: `REQ-SCP-001`）: 平均順位ベクトル間の Pearson 相関係数算出時に定数配列・数値退化を不合格とする `var <= eps`（FP64 評価前提、`eps > 0`）の具体値（境界 1 完了前までにオーナー承認により固定）。
