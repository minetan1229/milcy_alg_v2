# ADR-20270101-03: 物理モデル境界・付加質量方式 (b) 固定・Stage 1 除外範囲

- `adr_id`: `20270101-03`
- `created_at`: `2027-01-01T09:30:00Z`
- `status`: `accepted`
- `binding_role`: `adr`
- `supersedes`: `none`
- `source_requirements`: `REQ-PHY-001, REQ-PHY-002, REQ-PHY-003, REQ-DOM-005, REQ-SCP-003, REQ-SCP-005`

## 1. 背景・課題（Why）

- 紙飛行機は低面密度のため空気の付加質量が無視できず、旧 v1 ではピッチングモーメント符号・モーメント腕・付加質量欠落が誤差の主因となった（[REQ-PHY-001](../要件定義/01_要件本体/03_物理モデルと検証ゲート.md#req-phy-001)）。
- 一方で、静的風洞データ $C_m(\alpha)$ と Kirchhoff 付加質量コリオリ／遠心項 $\mathbf{C}_a(\boldsymbol{\nu})\boldsymbol{\nu}$ をそのまま合算すると、トルク側の並進 Munk モーメントが二重計上される。また、Stage 1 の穏やか手投げ研究にフル 2-Way FSI や MCTS を早期投入すると実装複雑度と計算コストが破綻する。

## 2. 決定内容（What）

- **剛体 6DoF 姿勢表現と単一座標規約**: 姿勢は Hamilton 規約スカラー先行単位クォータニオン（変換方向 $\mathbf{R}_{\text{FRD}\to\text{NED}}(\mathbf{q})$、運動学・二重被覆・記号分離の正本は [glossary.md](../要件定義/02_管理台帳と辞書/用語と記号の辞書.md)）、慣性乗積は行列成分定義 $I_{xz} = -\int xz\,dm$（$\mathbf{I}_b$ の $(x,z),(z,x)$ 成分へ $+I_{xz}$ を格納、航空標準 $+\int xz\,dm$ との混用禁止）に固定する。機体 FRD・ワールド NED・`mivio` 2D 写像 `(x_img, +y_img) ↦ (X_N, -Z_D)` の単一規約を全モジュールで一致させる（[REQ-DOM-005](../要件定義/01_要件本体/02_紙飛行機ルールと評価指標.md#req-dom-005)）。
- **付加質量二重計上防止（方式 (b) 固定）**:
  - 無空力 Gate A では全 $\mathbf{C}_a(\boldsymbol{\nu})\boldsymbol{\nu}$ を有効とし、エネルギー保存および無重力時の並進・全角インパルス保存（$\mathbf{P}_{\text{NED}}, \mathbf{L}_{O,\text{NED}}$）を検証する。
  - 有空力時は CG 基準・機体固定の全対称付加質量（$\dot{\mathbf{M}}_a = \mathbf{0}$、連成ブロック $\mathbf{M}_{a,12} = \mathbf{M}_{a,21}^T$ 保持）のもと、静的風洞 $C_m(\alpha)$ に既包含の **トルク側の並進 Munk 項** $\mathbf{v}\times(\mathbf{M}_{a,11}\mathbf{v})$ のみを除外し、慣性項・並進コリオリ・$\boldsymbol{\omega}$ 連成コリオリ 3 項・回転ジャイロ項を維持する。
  - 方式 (b) で生じる非保存仕事率 $P_{\text{nc}}$ は、有空力 Gate B で数値エネルギー超過 $\Delta E_{\text{pos,num}}$ と無次元非保存仕事を分離して有界監視する（数式・許容閾値の正本は [REQ-PHY-001](../要件定義/01_要件本体/03_物理モデルと検証ゲート.md#req-phy-001) 参照）。
- **Stage 1 除外範囲と Stage 2 拡張枠の固定**:
  - **フル 2-Way FSI 除外**: Stage 1 は [REQ-PHY-002](../要件定義/01_要件本体/03_物理モデルと検証ゲート.md#req-phy-002) 所定の低 Re 薄板空力・スプリングバック・2 軸片持ち梁剛性（$I_{\text{eff}}$ 校正）・乾燥空気＋Sutherland 粘性に限定し、探索ループ内フル 2-Way FSI は Stage 2 を含め除外する（[REQ-SCP-003](../要件定義/01_要件本体/01_目的とロードマップ.md#req-scp-003)）。Stage 2 向け拡張はメタデータ枠のみ事前確保する（[REQ-PHY-003](../要件定義/01_要件本体/03_物理モデルと検証ゲート.md#req-phy-003)）。
  - **MCTS・軽量サロゲートの初期除外**: 初期探索は単一の進化的/QD 探索族に固定し、高度手法の検討解禁は境界 3-a MVP 通過かつ [REQ-SCP-005](../要件定義/01_要件本体/01_目的とロードマップ.md#req-scp-005) の停滞条件充足後のみとする。
- **不採用とした代替案**:
  - **方式 (a)（有空力時も全 $\mathbf{C}_a$ を合算）**: 静的風洞 $C_m(\alpha)$ と並進 Munk モーメントが二重計上され、縦静安定性が系統的に歪むため不採用。
  - **付加質量全除外（$\mathbf{M}_a = \mathbf{0}$）**: 紙飛行機の軽量・大面積特性による過渡応答と減衰を大きく見誤るため不採用。
  - **オイラー角姿勢表現・慣性テンソル違反のクランプ補正**: ジンバルロックおよび物理破綻ジオメトリの黙殺を招くため不採用（慣性テンソル正定値・三角不等式違反は無条件 Fail Fast）。

## 3. 影響範囲と検証基準（How Verify）

- **影響範囲**: `src/` の 6×6 ソルバ・空力/付加質量モデル、`tests/physics/`（Gate A / Gate A+ / Gate B）、不変仕様 `physics_invariants.json` および経験閾値 `gate_tuning_provisional.json`、[docs/基本設計/main.md](../基本設計/main.md)。
- **検証手段**: [REQ-PHY-001](../要件定義/01_要件本体/03_物理モデルと検証ゲート.md#req-phy-001) 所定の Gate A（FP64 保存則・$\Delta t_{\text{step}}/2$ 収束・慣性テンソル無条件 Fail Fast・符号整合）、Gate A+（解析解 4 点・単一要素感度符号・独立 Pure Python 2D 剛体 3DoF 検算）、および Gate B（FP32/FP64 パリティ・非保存仕事分離監視）の全自動テスト 100% 合格（モック禁止）で確認する。
- **再検討トリガー**: 境界 3-a の実測校正（`CAL-001`）後に $\mathbf{M}_{a,12}$ 簡略化アブレーションを行う場合、または Stage 2 移行時に新 ADR で更新する。
