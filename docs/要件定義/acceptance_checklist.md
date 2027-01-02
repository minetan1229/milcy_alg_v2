# Stage 1 完了受入チェックリスト（全 50 要件＋3 CAL 100% 網羅）

上位目次: [main.md](./main.md) / 追跡: [traceability_matrix.md](./traceability_matrix.md) / 校正項目: [calibration_parameters.md](./calibration_parameters.md)

各チェック項目の詳細仕様・合格基準は対応する規範要件ファイル（`01`〜`06`）および [calibration_parameters.md](./calibration_parameters.md) を単一正本（DRY）とする。枝番ごとの合否は検証の記録（テスト結果・レポート）に残し、本書では、その境界で確かめる範囲がすべて合格したときに、ID の欄へ印を 1 つ付ける。研究の仮説を確かめる要件（`REQ-SCP-001` の論文ゲートと `REQ-SCP-002` の優越性検定だけ）は、仮説が成り立ったかどうかによらず、登録した手順で判定して結果を報告したときに合格とし、仮説の判定（達成・未達・判定できない）は分けて記録する。Smoke Gate と MVP ゲートは、基準に届いたときだけ合格とする（[main.md](./main.md) の読み方）。

## 境界別の出口判定

各境界の出口では、次の 5 点がそろったことをオーナーが確かめ、合否・日付・根拠の場所を記録する（`REQ-SCP-003`）。①初回に合格させる要件がすべて合格（`should` の要件と枝番は、オーナーが見送りと理由を記録すれば外せる）、②下の「複数の境界で確かめる要件」のうち、その境界の範囲がすべて合格、③その境界を期限とする未決事項（`OI-xx`）と後決めの値（`DV-xx`）がすべて決定済みで、前回の判定からの `open_issues.md` の差分も確認済み、④監査ログの人間専用操作の点検が完了（`REQ-OPS-002` (6)）、⑤確かめる時期を迎えた前提（`ASM-xx`）が成り立つか、成り立たない前提の影響を受ける要件と計画を直した記録があり、リスク（`RSK-xx`）の一覧も見直した。

| 境界 | 初回に合格させる要件（追跡マトリクスの `exit_boundary`） | その境界に固有の判定 |
| --- | --- | --- |
| `phase_0a` | `REQ-SCP-003`, `004`, `006`, `007`, `REQ-OPS-006`, `007`, `008`（7 件） | 下の Phase 0 移行チェックリストの完了 |
| `phase_0b` | 割り当てなし | 追補の整備だけで、通過は境界 1 へ進む条件にしない |
| `boundary_1` | `REQ-DOM-001`〜`007`, `REQ-PHY-001`〜`004`, `REQ-EXP-001`, `005`, `006`, `REQ-PRT-001`, `002`, `REQ-ENV-001`, `002`, `REQ-RES-001`, `002`, `003`, `005`, `006`, `REQ-DAT-001`〜`005`, `REQ-OPS-001`〜`005`, `REQ-SEC-001`（34 件） | 物理カーネルの暫定構造凍結（`REQ-PHY-005` (1)） |
| `boundary_2` | `REQ-EXP-002`, `003`, `004`（3 件） | Smoke Gate（`REQ-EXP-002`）の合格。未達なら境界 1 へ戻る（戻れる回数は `REQ-SCP-003` (4)） |
| `boundary_3a` | `REQ-SCP-001`, `REQ-PHY-005`, `CAL-001`, `002`, `003`（5 件） | MVP ゲートの合格とベースライン凍結。未達なら物理モデルか実験条件を直して 3-a をやり直す（改訂の回数の上限は `DV-34`、計測のやり直しは 1 回まで。届かなかったときの終わり方は `REQ-SCP-003` (5)） |
| `boundary_3b` | `REQ-SCP-005`, `REQ-RES-004`（2 件；クラウドを使わない場合、後者はスキップを記録） | 本探索の完了条件（`REQ-SCP-003` (6a)）と優勝機の決定。決まらないときと、不具合が見つかったときは、同 (6b) に従う（やり直しは 1 回だけ） |
| `boundary_3c` | `REQ-SCP-002`, `REQ-SCP-008`（2 件） | 論文ゲートと優越性検定の判定完了（仮説が成り立ったかどうかを問わない；対決を行わない場合と未達の扱いは `REQ-SCP-002` (5)(6)） |

## 複数の境界で確かめる要件（再検証ポインタ）

初回の境界では、右の欄に挙げたものを除くすべての検証に合格すれば合格とする（「初回に確かめる範囲」は、その主なもの）。右の欄のものは、そこに書いた境界で確かめる。表にない要件は、初回の境界で全体を確かめ、以後は変更があったときに確かめ直す。

| req_id | 初回に確かめる範囲 | 後の境界（または前倒し）で確かめる範囲 |
| --- | --- | --- |
| `REQ-SCP-001` | `boundary_3a`: MVP ゲートと副指標 | `boundary_3c`: 独立ホールドアウトの論文ゲート（投射条件の分布の求め直しを含む） |
| `REQ-SCP-003` | `phase_0a`: 段階の定義と Phase 0 の出口 | すべての境界: 出口判定の記録、スコープ外の機能の混入なし |
| `REQ-SCP-004` | `phase_0a`: 規則と、違反サンプルの検知 | `boundary_1` 以降: 実際のコードの静的検査 |
| `REQ-SCP-005` | `boundary_3b`: 本探索での (1)〜(4) | `boundary_1`（前倒し）: カウンタの加算、エポックの切替、停滞判定を、模擬データで確かめるテスト |
| `REQ-SCP-006` | `phase_0a`: 方針と引用の記録 | `boundary_1`・`boundary_3c`: 実際のコードの非複製の照合 |
| `REQ-SCP-007` | `phase_0a`: 許可リストと Python の依存検査 | `boundary_1`: C++20/CUDA の依存検査、`boundary_3c`: 公開物への通知の同梱 |
| `REQ-SCP-008` | `boundary_3c`: 第 1 段階 | 論文の投稿時: 第 2 段階（ライセンスの切替と DOI） |
| `REQ-DOM-001` | `boundary_1`: 幾何の自動検査と印刷確認 | `boundary_2`・`boundary_3a`・`boundary_3c`: 製作した全個体の質量と検品 |
| `REQ-DOM-002` | `boundary_1`: 検査プログラムと試行探索の通過機 | `boundary_3b`: 本探索の通過機の違反 0 件 |
| `REQ-DOM-003` | `boundary_1`: 検査プログラムと定番 6 機体の適合（上限に合わない項目の記録を含む） | `boundary_3b`: 優勝機の決定でのタイブレーク |
| `REQ-DOM-005` | `boundary_1`: 座標規約の一致 | `boundary_3a`: 5 点初速グリッドの確定 |
| `REQ-DOM-006` | `boundary_1`: (1)〜(4d) の単体テストと試行探索、(5)(6) の決定規則と比較を模擬データで確かめるテスト | `boundary_3b`: 本探索での (4a)〜(6) |
| `REQ-PHY-001` | `boundary_1`: Gate A / A+ / B | `boundary_3a`: 付加質量の連成項を省くかどうかの正式判定 |
| `REQ-PHY-002` | `boundary_1`: 大気・計算の条件と終了・低 Re 回帰・連続性・スクリーニングの動作、定番 6 機体の計算 | `boundary_3a`: 剛性の実測校正、地面効果の採否、離手時の左右方向の誤差の影響の計算 |
| `REQ-PHY-004` | `boundary_1`: 仮設定での試行（(4) は、要素を外した探索が小さな評価数で動くこと） | `boundary_3a`: 確定した $\sigma_{t,\text{floor}}$ での正式判定、`boundary_3b`: (4) 探索のアブレーション |
| `REQ-PHY-005` | `boundary_3a`: (2a)〜(2c) ベースライン凍結と校正 | `boundary_1`（前倒し）: (1) 暫定構造凍結、`boundary_3b` 以降: (3) 再オープンの判定 |
| `REQ-EXP-001` | `boundary_1`: 台帳と設計データの登録 | `boundary_2`・`boundary_3a`・`boundary_3c`: 使った機体と台帳の一致 |
| `REQ-EXP-002`〜`004` | `boundary_2`: 境界 2 の投射への適用 | `boundary_3a`・`boundary_3c`: 本計測への適用（24 時間静置を含む） |
| `REQ-EXP-005` | `boundary_1`: 撮影リグ・歪み・照明・不確かさ表・2 台の時刻換算（投射なしの試し撮り） | `boundary_2` 以降の各計測: 同期・再ラベリング・投射高さの記録 |
| `REQ-EXP-006` | `boundary_1`: 紙片 1 クリップの疎通と異常注入（加速度の上下限は試験用の値） | `boundary_2` 以降の各計測: 登録した上下限（`DV-30`）での全投射の取込記録 |
| `REQ-PRT-001` | `boundary_1`: 定番 6 機体とサンプルの探索機体の印刷 | `boundary_2`・`boundary_3a`・`boundary_3c`: 製作に使う印刷ごとのスケールバーの実測 |
| `REQ-PRT-002` | `boundary_1`: 手順書と寸法表の同梱、手順書だけの製作確認（トリムの前に測れる項目） | `boundary_2`・`boundary_3a`・`boundary_3c`: 使った全個体の検品の記録（トリムの後の重心距離と開き角、許容範囲を外れた個体の作り直しを含む） |
| `REQ-RES-003` | `boundary_1`: 手元の 3 上限と停止の動作 | `boundary_3b` の開始前: 確定した上限の設定と、所要時間の見積もり |
| `REQ-RES-005` | `boundary_1`: (a) 同機種の一致とシード空間の分離 | `boundary_3b` の開始前: (b) 異機種（クラウドを含む、別の機種の GPU で続ける場合だけ）と (c) 別シードの比較 |
| `REQ-RES-006`, `REQ-DAT-005` | `boundary_1`: 再開時間の計測、退避と復元の手順 | すべての境界: 復元テスト、`boundary_3b` の完了時: 再開時間の再計測（別の端末で） |
| `REQ-OPS-001` | `boundary_1`: 15 操作の結合テスト（(8) の優勝機の決定・最終検証と (14) は模擬データで行う） | `boundary_3c`: (14) 独立ホールドアウトの抽出を、事前登録 1 件につき 1 回だけ実行した記録 |
| `REQ-OPS-002` | `boundary_1`: 権限と監査ログの動作 | すべての境界: 人間専用操作の点検 |
| `REQ-OPS-005` | `boundary_1`: 通知と秘密の保護の動作 | `boundary_3b` の開始前: クラウドを使う場合の緊急の通知の疎通 |
| `REQ-OPS-007` | `phase_0a`: 単一検証コマンドと最小限の保護 | `boundary_1`・`boundary_3a`・`boundary_3c`: (2c) の段階有効化 |
| `REQ-SEC-001` | `boundary_1`: 時刻・通信・資格情報の規則の動作 | `boundary_3b` の完了時: 計算用のクラウドの鍵の失効の記録（クラウドを使った場合） |
| `CAL-003` | `boundary_3a`: 定番 6 機体の標準誤差 | `boundary_3c`: ホールドアウトと対決の標準誤差 |

## 計測開始前の確認（境界 2・3-a・3-c の各計測を始める条件）

- [ ] [handoff_experiment_protocol.md](./handoff_experiment_protocol.md) 第 1 節の項目と、各要件で「事前登録」とした項目（`REQ-SCP-003` (10)）のうち、その境界を対象とするものがすべて登録済みで、登録先（Issue・コミット・タグ）とハッシュが記録されている
- [ ] 解析の手順が、登録した版（ハッシュ）だけを参照している（`REQ-OPS-007` (2a)）
- [ ] その境界の判定に使う統計計算が、答えの分かっているデータのテストに合格している（`REQ-SCP-001`, `REQ-SCP-002`）
- [ ] その計測の開始前か、それより前を期限とする未決事項と後決めの値が決定済みである（`open_issues.md`）
- [ ] 撮影の同意と会場の条件を確かめた（`REQ-EXP-003`, `REQ-EXP-005`）
- [ ] 確かめる時期を迎えた前提（`open_issues.md` の `ASM-xx`）が成り立っているか、影響を受ける要件と計画を直した記録がある（`REQ-SCP-003` (9)）

## 本探索開始前の確認（境界 3-b を始める条件）

- [ ] 境界 3-a の出口判定が済み、`CAL-001` の凍結（`cal_set_hash`）と、`CAL-002`・`CAL-003` の版と日時が記録されている
- [ ] 本探索の比較の条件、独立ホールドアウトの抽出方法、各要件で「事前登録」とした本探索の項目が登録済みで、実行する設定の `config_hash` と予定評価数が、登録した値と一致する（[handoff_experiment_protocol.md](./handoff_experiment_protocol.md) 第 1 節、`REQ-RES-003` (4)）
- [ ] 優勝機の決定、3 手法の比較、探索のアブレーション（見送る場合は、その記録）、エポックの切替と停滞判定のテストが、模擬データで合格している（`REQ-DOM-006` (5)(6), `REQ-PHY-004` (4), `REQ-SCP-005`）
- [ ] 確かめる時期を迎えた前提（`ASM-xx`）が成り立っているか、影響を受ける要件と計画を直した記録がある（`REQ-SCP-003` (9)）
- [ ] 止まったときの通知を送れることを確かめた（`REQ-OPS-005` (2)；見送った場合は、見送りの記録がある）
- [ ] 境界 3-b の開始前を期限とする未決事項（`OI-03`, `OI-12`, `OI-17`, `OI-22`, `OI-29`, `OI-35`, `OI-36`, `OI-37`）と後決めの値（`DV-16`, `DV-19`, `DV-20`, `DV-22`, `DV-24`, `DV-42`）が決定済みである（期限の正本は `open_issues.md`）
- [ ] 手元の 3 上限を設定し、所要時間の見積もりが `30 日` 以内であるか、超える場合はオーナーの延長の決定と理由が記録されている（`REQ-RES-003` (5)(6)）
- [ ] クラウドを使う場合は Unlock 4/4 を満たした（`REQ-RES-004`）

## Phase 0 移行チェックリスト（53 ID 外の 1 回限りセットアップゲート）

- [ ] 人間承認による現行 `AGENTS.md` の整合確認（作成済み `.agents/projects.md` との参照整合・未記入実行コマンドプレースホルダの確定）
- [ ] 単一検証エントリポイント（`tools/`）、3 点編集ロック（空疎通）、物理単方向依存検査（違反サンプル FAIL 確認）、はりぼて禁止検査、軽量ネガティブテスト骨格、および `REQ-OPS-008` Phase 0 最小 AI バイパス防壁（`RS-1`/`RS-2`・AI 用 PAT `workflows:write = None`・評価系パス変更時 `tools/pr_ops.py` 自動マージ拒否＋人間手動レビュー/マージ・基本 CI・`holdout_final` 物理分離・`git worktree` 分離）の本流着手前稼働確認
- [ ] 要件定義書の承認（条件は [main.md](./main.md) の「版と承認」、承認者はオーナー）

## Must（第 1 論文提出までに確認を終える必須要件）

- [ ] `REQ-SCP-001`（[01](./01_scope_and_roadmap.md#req-scp-001)）: RQ/仮説/反証条件・「自動発見」の条件・初期単一進化的/QD 探索族固定、境界 3-a MVP ゲートの合格、および境界 3-c 独立ホールドアウト論文ゲート（$T_{\text{floor}} = 0.05\text{ s}$ 適用・95% CI・副指標）の判定完了（未達の場合は `REQ-SCP-002` の扱いを記録）
- [ ] `REQ-SCP-002`（[01](./01_scope_and_roadmap.md#req-scp-002)）: 探索優勝機 vs スカイキング（Sky King）の `specimen_id` 単位タイ補正付き両側 MWU・方向性 $\Delta_{\text{HL}} > 0$・Cliff's $\delta_{\text{Cliff}}$・HL 95% CI・ITT 主解析固定・`structural_unreliable` 除外・Blinded SSR 有限標本補正・副次 LMM の判定完了（比較相手と主張の範囲の決定、未達の場合に選んだ扱いを記録）
- [ ] `REQ-SCP-003`（[01](./01_scope_and_roadmap.md#req-scp-003)）: Phase 0＋3 層境界（垂直スライス段階検収・状態タグ隔離）遵守、差し戻しと終わり方の規則、各計測と本探索の前の事前登録、およびスコープ外機能未混入確認
- [ ] `REQ-SCP-004`（[01](./01_scope_and_roadmap.md#req-scp-004)）: 単方向依存・単一評価器・フラグ 0 件・校正定数外部化＆Fail Fast・モック禁止・本番はりぼて 0 件監査合格
- [ ] `REQ-SCP-005`（[01](./01_scope_and_roadmap.md#req-scp-005)）: 分離予算カウンタ（バッチ・軌道換算・GPU 時間論理和）・`1 <= W_min <= 10_000`、`epoch_length_evals - epoch_warmup_evals >= 2 * W_min`、`epoch_length_evals >= 1_000` の起動時 Fail Fast・3-a MVP 通過後の同一 `crn_epoch_id` 窓解禁ゲート確認
- [ ] `REQ-SCP-006`（[01](./01_scope_and_roadmap.md#req-scp-006)）: 旧 `Milcy-algorithm`（v1）からのクリーンルーム非複製確認・引用出典記録完了
- [ ] `REQ-SCP-007`（[01](./01_scope_and_roadmap.md#req-scp-007)）: Python＋C++20/CUDA 推移的依存 SPDX・Eigen 直接依存 0 件・C++20/CUDA 全翻訳単位への `-DEIGEN_MPL2_ONLY` 無条件常時付与・`MPL-2.0` 例外台帳・ライセンス通知生成合格
- [ ] `REQ-SCP-008`（[01](./01_scope_and_roadmap.md#req-scp-008)）: 論文再現パッケージ二段階公開（境界 3-c 完了時の再現スクリプト通し実行＆自動秘密スキャン 0 件［再現メタデータ保持］・個人情報の除去・折り図と参照データの権利確認、および論文投稿時の公開ライセンス切替＆DOI 付与）合格
- [ ] `REQ-DOM-001`（[02](./02_aircraft_domain.md#req-dom-001)）: ISO A4・`80 g/m²` 隔離・Y 目・無切断・おもり `0.0 g`・全個体の質量の記録と、許容幅に応じた扱いの合格
- [ ] `REQ-DOM-002`（[02](./02_aircraft_domain.md#req-dom-002)）: 直線折り・対称・後縁曲面カール禁止・自動トポロジー/自己交差/層貫通/2D→3D 投影バリデータ 100% 合格
- [ ] `REQ-DOM-003`（[02](./02_aircraft_domain.md#req-dom-003)）: 製作性上限（`5.0 mm`・主要部 8 層・機首 `15.0 mm` 12 層例外・20 ステップ［左右対称の同じ折りは 1 工程］）・6 機体の適合（合わない項目は記録し、比較用に限り使う）・`0.05 s` タイブレーク合格
- [ ] `REQ-DOM-004`（[02](./02_aircraft_domain.md#req-dom-004)）: 設計空間と物理評価摂動（スプリングバック）の分離監査合格
- [ ] `REQ-DOM-005`（[02](./02_aircraft_domain.md#req-dom-005)）: FRD/NED/`mivio` 単一座標規約一致テスト（4 象限検証）および境界 3-a 5 点初速グリッド 1 回ロック確認
- [ ] `REQ-DOM-006`（[02](./02_aircraft_domain.md#req-dom-006)）: 5 速度別 `cvar_10`・RQMC $N=128$・有限周期 CRN・Top 50 $N_{\text{oos}} \ge 512$（$T_{\text{floor}}$ 片側劣化 $\le 3\%$・拡大時未使用シード再検証・Top 100 拡大後 0 機時 Fail-Closed 停止・共通シードで測り直して全探索を 1 つにまとめた順位表・審査待ちと棄却の除外・試し折りを含む優勝機の決定規則と `seed_final_cert` 単発検証）・計算機内比較ベースライン（ランダム探索・期待値最大化 vs `cvar_10`、各 3 シード以上）の実施と記録
- [ ] `REQ-DOM-007`（[02](./02_aircraft_domain.md#req-dom-007)）: CG/AC 目標ペナルティ 0 件および多様性軸仕様確認
- [ ] `REQ-PHY-001`（[03](./03_physics_and_gates.md#req-phy-001)）: 方式 (b) 二重計上禁止・Gate A（並進/全角インパルス相対保存 $\epsilon_P, \epsilon_L$・慣性乗積 $I_{xz} = -\int xz\,dm$・主慣性モーメント三角不等式 Fail Fast 含む）・Gate A+（Phugoid $\le 5\%$ 含む）・Gate B（FP64 パリティ・無次元非保存仕事有界監視含む）100% 合格（枝番 (0a)〜(0c)・(1a)〜(1g)・(2a)〜(2f)・(3a)(3b) のすべて）
- [ ] `REQ-PHY-002`（[03](./03_physics_and_gates.md#req-phy-002)）: 乾燥空気 $R_d$＋Sutherland・計算の条件と終了（$g$・床面への接触・最大積分時間に達した候補の棄却）・低 Re 参照ポーラー回帰・全迎え角連続性・スプリングバック・2 軸片持ち梁剛性（境界 3-a 2 層/4 層各 $n \ge 3$ の $I_{\text{eff}}$ 有界補間校正・6 層超保守的外挿注記）・地面効果感度確認完了
- [ ] `REQ-PHY-004`（[03](./03_physics_and_gates.md#req-phy-004)）: Morris→Sobol 感度分析・離散物理項アブレーション（順位逆転の数え方と LHS 32 設計を含む）・$\sigma_{t,\text{floor}}$ 打ち切り・計算内探索アブレーション（2 通り × 3 シード）＆簡易製造公差 UQ（$\pm 1\sigma/\pm 2\sigma$＋上位 2 変数同時コーナーケース）完了（(4) と (5) は、見送りと理由の記録でもよい）
- [ ] `REQ-PHY-005`（[03](./03_physics_and_gates.md#req-phy-005)）: 2 段階フリーズ・`cal_set_hash` 確定・6 機体校正（登録した 1 組のパラメータと目的関数・$k_{\text{fit}} \le 2$・リークなし 6-fold LOAO・ヤコビアンレバレッジ $h_{ii}$・条件数検査）・RQMC $R \ge 8$・正式再オープン $N_{\text{specimen}} \ge 5$（$N = 2\text{–}4$ `exploratory_insufficient_n` 隔離・ピーキング拡張禁止）・再オープンの 2 条件（(3a) 順位の逆転、(3b) 平均のずれ）と自由度の境界条件の判定ログ検証完了
- [ ] `REQ-EXP-001`（[04](./04_experiment_and_print.md#req-exp-001)）: 定番 6 機体（3 番＝スカイキング（Sky King）、6 番＝高抗力機）および境界 2 対象 4 機の固定 `design_id` 台帳登録完了
- [ ] `REQ-EXP-002`（[04](./04_experiment_and_print.md#req-exp-002)）: 境界 2/3 反復試行数・別枠トリム最大 3 投・本計測 8 投上限・相対引退（ドリフト超過時 2 回計測平均確定）・`+50%` 予備機上限＆`structural_unreliable`・投射ごとの引退基準の点検・補填の対象と数え方・最低完了基準（有効 3 投以上の個体が 8 機以上）・早期引退データ保持＆3 系統解析（主解析 ITT＋PP/bounds 感度解析）・本計測前の引退の報告・境界 2 の機種別判定の監査合格
- [ ] `REQ-EXP-003`（[04](./04_experiment_and_print.md#req-exp-003)）: 境界 3 の 24h 静置（または代替条件の記録）・ロット開封時繊維方向確認・セッション 10 分静置＋気流確認・計測前 15〜30 分機体調湿・温湿度記録（ブロック内ドリフト警告/ハード中断→`imbalanced_block`・ブロック間 LMM 共変量投入）・同一ブロック割付・離手共変量バランス表（SMD 主診断・MWU $p$ 参考）＆`Threats to Validity` 記載・直線折りトリム制限確認
- [ ] `REQ-EXP-004`（[04](./04_experiment_and_print.md#req-exp-004)）: 無効試行欠番ゼロ・理由コード 7 種以外の除外 0 件・`damage_retired` を付けるのは引退の基準を超えた後の投射だけ・`bad_release` の除外は事前登録した OLS の範囲だけで判定（離手直後 `0.2 s` の目視は感度解析用のラベル）・設計別の無効率の報告・`REQ-DAT-003` 準拠 `specimen_id` 直接スレート提示（盲検限界の `Threats to Validity` 記載含む）確認
- [ ] `REQ-EXP-005`（[04](./04_experiment_and_print.md#req-exp-005)）: iPad 2 台＋DC フリッカーレス照明運用（1 台目背面 4K 60fps CFR・チェッカーボード歪み `< 1%`＆簡易 RSS 不確かさ表・AF/AWB/EIS OFF・PTS `±1 ms`・1 投 1 本の録画と各動画の同期点 2 つ（間隔の差は 1 フレーム以内）・層化再ラベリング（$t_0$・$t_1$・$T$ のどれも最大絶対誤差 $\le 0.034\text{ s}$）＆`ICC(A,1)`・2 台目の記録が使えない投射の除外（着地した場所によらない）・2 台の時刻換算の最大ずれ $\le 0.051\text{ s}$・投射ごとの必須記録項目の欠落 0 件）確認
- [ ] `REQ-EXP-006`（[04](./04_experiment_and_print.md#req-exp-006)）: 白 A4 紙片 1 クリップ `mivio` 疎通（受け入れる `schema_version` 以外は Fail Fast）・11 列の表の行の順序と数の検査・2 台目の必須フィールド・生座標（左上原点・下向き・SAR 未補正）の変換・Python 2 次 OLS 4 区分（`+y_img = -Z_D` 写像・`scale_px_per_m > 0`・`ols_low_dof_warning`・`n>=14` 窓＋`0 <= frame_idx - t0_idx <= 12` 切り出し＆切り出し後 $\Delta t_{\text{ols}}$ 再検証）＆異常注入（(6a) 滞空時間が使えない異常: 必須欠損・形式不正・`schema_version` 不一致・単位規約違反・座標規約の不一致・VFR［`cfr_valid=false`］・PTS 非単調・`!isfinite(T) || T <= 0`・必須数値非有限値、(6b) 離手条件だけが使えない異常: フレーム不足・$\theta_0$ 算出元欠損/縮退・加速度異常、(7) 手で記録した値の欠落・未登録の ID・範囲外）が区分どおりに 100% 記録・隔離されること
- [ ] `REQ-PRT-001`（[04](./04_experiment_and_print.md#req-prt-001)）: 探索機・定番 6 機体の A4 100% 実寸 PDF 印刷パック（スケール実測 $\le 0.5\text{ mm}$）検品合格
- [ ] `REQ-PRT-002`（[04](./04_experiment_and_print.md#req-prt-002)）: 一意手順書・検品寸法表（機首先端からの後方重心距離 $d_{\text{CG}} \ge 0$ 実測欄、FRD $x_{\text{CG}} = -d_{\text{CG}}$ 変換注記、左右開き角 $\delta_L, \delta_R$ 実測欄、各寸法の許容範囲を含む）同梱と、手順書だけを使った製作確認（ブラウザ 3D ビューアは `could` のため任意）
- [ ] `REQ-ENV-001`（[05](./05_runtime_and_compute.md#req-env-001)）: Python 3.12＋C++20/CUDA 単一ソース・Eigen 直接依存禁止・CUDA 12.4 以上 13.0 未満（12.x 系）・`tf32_enabled: false`・FMA 縮約禁止・ビルド定義必須フラグ検査＆丸め差回帰テスト（同一環境は `REQ-RES-005` (a)、クロスプラットフォームは `rtol`/`atol`）合格
- [ ] `REQ-ENV-002`（[05](./05_runtime_and_compute.md#req-env-002)）: 単一ソース物理評価バックエンド・CPU 専用重複物理実装 0 件監査合格
- [ ] `REQ-RES-001`（[05](./05_runtime_and_compute.md#req-res-001)）: 汎用ロール（`interactive` / `dedicated`）・上限値の根拠の記録・本探索に使う OS での 2 時間以上の負荷試験・`boot_default_profile` 再起動復帰テスト合格
- [ ] `REQ-RES-002`（[05](./05_runtime_and_compute.md#req-res-002)）: 絶対安全床 4 項目（GPU 85°C/75°C・OOM 床と不足時のワーカー半減・SSD 停止床・固定チャンク境界［目安 `<= 60 秒`］での簡易バッテリーポーリングによる AC 抜去停止）模擬テスト合格
- [ ] `REQ-RES-003`（[05](./05_runtime_and_compute.md#req-res-003)）: 1 台完結・単一ライター・チェックポイント 3 点一致検証＆`provisional` クラウド投入拒否・手元の 3 上限の未設定時の起動拒否と到達時の停止テスト合格、本探索の所要時間の見積もり（30 日以内、または延長の決定）の記録、設定（`config_hash`）が違う再開の拒否
- [ ] `REQ-RES-005`（[05](./05_runtime_and_compute.md#req-res-005)）: 基準軌道誤差（同一ビルド bit-exact/`<= 4 ULP`・FP32/FP64）・シード空間分離・`cvar_10` 許容差・paired/unpaired TOST 検証合格
- [ ] `REQ-RES-006`（[05](./05_runtime_and_compute.md#req-res-006)）: RTO 計測合格（クラッシュと OS の再起動からの再開 $\le 5\text{ 分}$・コピー開始からの別端末軽量コピー再開 $\le 30\text{ 分}$）
- [ ] `REQ-DAT-001`（[06](./06_data_operations_security.md#req-dat-001)）: 可搬データルート・4 領域隔離・`..`/UNC/ADS 拒否＆リンク・ジャンクション・許可ルート外への脱出の拒否・二層マニフェスト・相対パス 120 UTF-16 コード単位以内・別 OS 再開合格
- [ ] `REQ-DAT-003`（[06](./06_data_operations_security.md#req-dat-003)）: ID 台帳の一意性と参照の整合性・設計と評価の記録の必須項目の欠落 0 件・4 階層小文字固定 ASCII ID 正規表現（全体一致）・無効書式/大小文字混在/末尾改行拒否・衝突 0 件・探索候補から `design_id` への対応テスト合格
- [ ] `REQ-DAT-004`（[06](./06_data_operations_security.md#req-dat-004)）: 永久追記専用（`holdout_final` 含む）保護テスト、写し 2 つの照合が済んだ動画だけを消せることのテスト、旧版データの読込テスト合格
- [ ] `REQ-DAT-005`（[06](./06_data_operations_security.md#req-dat-005)）: PC の外の別々の媒体 2 つへの写し・保管先と置き場所の区分・失敗したときの扱い・RPO 3 階層・iPad 退避（2〜4 TB 級外部 SSD × 2 目安）・週次ハッシュ照合・月次復元テスト記録確認
- [ ] `REQ-OPS-001`（[06](./06_data_operations_security.md#req-ops-001)）: ユーザー操作 15 種 CLI 結合テスト・ドライラン非汚染・終了コード 3 区分テスト合格
- [ ] `REQ-OPS-002`（[06](./06_data_operations_security.md#req-ops-002)）: 同時実行制御（リンク・ルート脱出の拒否含む）・危険操作 5 種ガード＆人間専用操作の `agent:*` とオーナー以外の人の実行拒否・自己申告だけの拒否・探索の状態の移り方・監査ログ 6 項目（`actor` 識別含む）出力・秘密マスクテスト・AI エージェントに渡す記録と、読めない置き場所の検査合格
- [ ] `REQ-OPS-003`（[06](./06_data_operations_security.md#req-ops-003)）: 異常 3 レーン・暫定 `L/D > 18`（$Re, AR$ 連動）ハード自動棄却・1 本の軌道の異常でも候補ごと棄却・要確認の 3 条件（`max(robust_upper, 1.25×実機最高値)` を含む）・審査待ちと棄却の候補を使わないこと・`MAD == 0` フォールバック・同一 `crn_epoch_id` 直近 200 評価の定数出力退化（`degenerate_constant_output`：異設計入力前提の全監視成分 AND `ptp` 判定）自動停止・ローカル停止＆クラウド異常親凍結→TTL 超過 `destroy` 合格
- [ ] `REQ-OPS-004`（[06](./06_data_operations_security.md#req-ops-004)）: RPO 3 階層復旧（書込途中の異常終了を含む）・エラー種別分離（未充填 `len(err_window) < 20` 抑止）・簡易全滅ガード（初期 1,000 評価か 10 分の早い方・定常連続 100 棄却停止）・再開時リセット＆復元時保持テスト合格
- [ ] `REQ-SEC-001`（[06](./06_data_operations_security.md#req-sec-001)）: ISO8601 UTC・論理クロック順序保証（再起動・端末をまたぐ場合を含む）・クラウド暗号化通信・クラウドへ送るファイルの許可リスト・資格情報分離と失効の確認合格
- [ ] `REQ-OPS-006`（[06](./06_data_operations_security.md#req-ops-006)）: `README.md` / `CONTRIBUTING.md`（`#premise`・LF 統一維持） / `.gitignore` / テンプレート / `.agents/projects.md` 整合監査合格
- [ ] `REQ-OPS-007`（[06](./06_data_operations_security.md#req-ops-007)）: Phase 0 `tools/` 横断検証（決定論的記述規約・許可リスト型テスト配置・Tier 別累積 `collect-only`＆承認付き退役契約含む）・`handoff_*.md`＋登録済み `CAL-*` TBD 許可・3 点ロック＆`RS-1`/`CI-1`/`RS-2`・1 アカウント運用防壁（PAT 権限剥奪＋評価系/ロックパス変更時 `tools/pr_ops.py` 自動マージ拒否＋人間手動マージ）・LF 統一・AI サーキットブレーカー・CI グリーン確認
- [ ] `REQ-OPS-008`（[06](./06_data_operations_security.md#req-ops-008)）: Phase 0 最小 AI バイパス防壁（Stage 1 必須：`RS-1`/`RS-2`・PAT `workflows:write = None`・評価系パス変更時 `tools/pr_ops.py` 自動マージ拒否＋人間手動レビュー/マージ・基本 CI・`holdout_final` 物理分離・`git worktree` 分離・本流着手前マージ禁止ゲート）稼働合格（完全封じ込め拡張は Stage 2 送り）
- [ ] `CAL-001`（[CAL](./calibration_parameters.md#cal-001)）: 境界 3-a 実測による入力摂動・5 点初速グリッド・$\sigma_{t,\text{floor}}$ 確定（$k_{\text{fit}} \le 2$・6-fold LOAO 含む）および `cal_set_hash` 凍結完了
- [ ] `CAL-002`（[CAL](./calibration_parameters.md#cal-002)）: 境界 3-a 実測および基準ランによるスカイキング（Sky King）比の相対改善率目標＋最小絶対秒ガード（`REQ-SCP-002` SESOI 整合）の確定記録完了
- [ ] `CAL-003`（[CAL](./calibration_parameters.md#cal-003)）: 境界 3-a / 3-c 実測 $\text{SE}_{\text{real}}$（正式再オープン $N_{\text{specimen}} \ge 5$ 必須、$N = 2\text{–}4$ `exploratory_insufficient_n` 隔離）および RQMC $R \ge 8$ の $\text{SE}_{\text{sim}}$ 自動算出・生ログ紐づけ完了

## Conditional Must / Should（条件発火または任意拡張ゲート；単独 `could` 要件は 0 件）

- [ ] `REQ-RES-004`（`conditional_must` / [05](./05_runtime_and_compute.md#req-res-004)）: 境界 3-b 任意クラウドバースト時に Unlock 4/4（最短 TTL 自動 `destroy` 実動作スモークテスト含む）・一次防波堤（プリペイド/ハード上限/デッドマン TTL）＋二次安全弁（ソフトドレイン／ハード即時 `destroy`）・巻き戻り防止・統一停止式（`!isfinite` 即時停止含む）検証合格（単機で完走した場合はスキップを記録；手元の 3 上限は `REQ-RES-003` (5) で確かめる）
- [ ] `REQ-PHY-003`（`should` / [03](./03_physics_and_gates.md#req-phy-003)）: シナリオ入力・Stage 2 拡張メタデータ枠・互換シナリオ読込テスト合格（見送れるのは (2)〜(4) だけで、理由を記録する）
- [ ] `REQ-DAT-002`（`should` / [06](./06_data_operations_security.md#req-dat-002)）: オフラインカタログの ID 一致・複合フィルタ照会テスト合格（見送る場合は理由を記録）
- [ ] `REQ-OPS-005`（`should`［クラウドバースト時は `conditional_must`］ / [06](./06_data_operations_security.md#req-ops-005)）: 外部 Webhook 通知・非ブロッキング・429 バックオフ・秘密分離・日次サマリ・通知先を読めない環境での警告のテスト合格（見送る場合は理由を記録）
