# ADR-20270101-05: 3 資源カウンタ・停滞不変条件・統一停止式・RQMC/CRN/OOS 予算契約

- `adr_id`: `20270101-05`
- `created_at`: `2027-01-01T09:30:00Z`
- `status`: `accepted`
- `binding_role`: `adr`
- `supersedes`: `none`
- `source_requirements`: `REQ-SCP-005, REQ-DOM-006, REQ-RES-004, REQ-OPS-003, REQ-OPS-004`

## 1. 背景・課題（Why）

- 探索予算の青天井化、CRN エポック切替による停滞判定の永久抑止、固定乱数への過学習（SAA overfitting）、および非有限値混入や再起動ループによる停止条件すり抜けを、実装開始前に単一の数値・状態契約としてロックする必要がある（[REQ-SCP-005](../要件定義/01_scope_and_roadmap.md#req-scp-005), [REQ-RES-004](../要件定義/05_runtime_and_compute.md#req-res-004)）。
- 異常機体隔離（`REQ-OPS-003`）やシステム/ドメイン失敗分離（`REQ-OPS-004`）とクラウド自動 `destroy` の連動境界が曖昧だと、課金暴走または未審査証跡の誤消失を招く。

## 2. 決定内容（What）

- **3 資源カウンタと 2 系統分離・単調永続化**:
  - 評価粒度を (i) 候補バッチ評価カウンタ（`eval_total_global` / `eval_total_cloud`：後者は前者に包含、未使用シード再検証・CRN 再評価・Gate B/NaN/Inf 棄却を含む）、(ii) 軌道換算カウンタ（`trajectory_equiv_count`）、(iii) GPU 実稼働時間（`gpu_wall_hours`）の 3 指標で分離記録する。
  - 境界 1〜3 通算・リセット不可の資源上限カウンタおよび課金累計 `usd_spent`（外部追記台帳＋保守上界加算で単調非減少、物理改訂時もリセット不可）と、同一 `(physics_version, cal_set_hash)` 内の停滞判定カウンタ（`eval_since_cal_reset`）を分離する（[REQ-SCP-005](../要件定義/01_scope_and_roadmap.md#req-scp-005), [REQ-RES-004](../要件定義/05_runtime_and_compute.md#req-res-004)）。
- **停滞判定エポック不変条件**:
  - `epoch_length_evals`・`epoch_warmup_evals`・`W_min` をすべて候補バッチ評価回数単位で統一し、起動時に不変条件 `epoch_length_evals - epoch_warmup_evals >= 2 * W_min` 等を Fail Fast 検証する。`n_eval_in_epoch < W_min` の未充填中および予算到達時の末尾端数エポックは停滞判定を抑止・非対象とし、エポック境界は既定 `reset`（`carry-over` 時は新エポック同一 CRN シード再評価値のみ引継、異シード直接比較禁止）とする（閾値正本は [REQ-SCP-005](../要件定義/01_scope_and_roadmap.md#req-scp-005)）。
- **ソフト/ハード停止分離・統一停止式・運用異常連動**:
  - **ソフト停止 vs ハード停止**: 起動時に有効な上限の `grace_*` を `isfinite` Fail Fast 検証（非クラウド時はクラウド系 3 組を除外）し、ソフト停止到達時は新規投入を止めてドレイン・チェックポイント退避を行う（ローカル時の `destroy` は禁止）。ハード停止は [REQ-RES-004](../要件定義/05_runtime_and_compute.md#req-res-004) の統一論理和式で即時停止し、クラウド時は `stop` でなく課金停止を最優先した `destroy` を実行する。セッション種別未設定・未知値、または評価対象項・上限のいずれか 1 項でも `!isfinite`・負値（上限は `<= 0`）の場合は即時フェイルセーフ停止する。
  - **異常隔離・失敗分離との連動**: 異常 3 レーン隔離・`degenerate_constant_output` 検知・`pending` バックプレッシャ（ローカルは一時停止、クラウドは異常親凍結＋診断出力抑制→TTL 超過で `destroy` 連動、[REQ-OPS-003](../要件定義/06_data_operations_security.md#req-ops-003)）、およびシステムエラーとドメイン棄却の分離・エラー監視状態のリトライ前即時アトミック保存・簡易全滅ガード（[REQ-OPS-004](../要件定義/06_data_operations_security.md#req-ops-004)）を統一停止制御へ統合する。
- **RQMC / CRN / OOS 予算設計**:
  - 主目的は 5 速度グリッドの重み付き $\text{CVaR}_{10}$（昇順線形補間直接平均）とし、スクランブル Sobol RQMC（$2^p$ ブロック構成、SE 算出時は $B_{\text{num}} \ge 2$）＋有限周期 CRN（`crn_epoch_id` 記録）＋$\pm 3\sigma$ 切断正規分布で評価する。
  - 上位候補は別名前空間シードで OOS 再評価および中点 4 点 2 段階確認を実施し、拡大は最大 1 回・上限到達後 0 機通過時は Fail-Closed 停止、最終選出は選定非関与の第 3 シード `seed_final_cert` で確定する（全数値・丸め許容・3 手法比較ベースラインの正本は [REQ-DOM-006](../要件定義/02_aircraft_domain.md#req-dom-006)）。
- **不採用とした代替案**:
  - **単一評価回数カウンタのみによる上限管理**: 軌道数（探索 vs OOS）や GPU 実稼働時間との乖離を見逃し課金・時間予算を逸脱するため不採用。
  - **無期限固定 CRN シード・OOS 再検証なし**: 特定乱数への過学習と多重検定バイアスを遮断できないため不採用。
  - **クラウド異常時の即時無条件 `destroy` や非重複 2 連続タンブリング窓**: 一時スパイクでの誤破棄や過剰状態機械を招くため不採用。

## 3. 影響範囲と検証基準（How Verify）

- **影響範囲**: `src/` の探索ループ・予算/停止コントローラ・RQMC/CRN サンプラー・異常隔離/エラー監視層・チェックポイント/外部台帳、および [docs/基本設計/main.md](../基本設計/main.md)。
- **検証手段**:
  - エポック不変条件・`grace_*` の起動時 Fail Fast テスト、統一停止式への `NaN`/`Inf`/負値・未知セッション注入による即時フェイルセーフ停止テスト（非クラウド時クラウド 3 項除外・ソフトドレイン／ハード `destroy` 分離・`usd_spent` および通算カウンタ巻き戻り防止を含む）。
  - `REQ-OPS-003`（3 レーン・定数出力退化・クラウド異常親凍結→TTL 超過 `destroy`）・`REQ-OPS-004`（システム/ドメイン分離・`err_window` 即時アトミック保存・全滅ガード）・`REQ-DOM-006`（$\text{CVaR}_{10}$・RQMC $2^p$ ブロック・シード分離・0 機通過時 Fail-Closed 停止）の自動テスト。
- **再検討トリガー**: 境界 3-a 実測校正後の `CAL-002` 確定時、クラウドバースト Unlock 4/4 初期上限確定時、または Stage 2 で多目的評価へ拡張する場合に新 ADR を起票する。
