# <文書タイトル>

- `document_version`: `0.1.0`
- `created_at`: `<YYYY-MM-DDTHH:MM:SSZ>`
- `updated_at`: `<YYYY-MM-DDTHH:MM:SSZ>`
- `status`: `draft`
- `binding_role`: `design_or_plan`
- `source_requirements`: `<関連する REQ-* / CAL-* ID を列挙。該当なしは none>`

<!--
配置先: 現行設計は docs/基本設計/<snake_case>.md、実装・作業計画は docs/plans/<snake_case>.md。
複製時に本コメントブロックと未記入の <...> プレースホルダはすべて実内容へ置換・削除すること。
-->

## 1. 目的・前提・スコープ（Why / What / How Verify）

- **why**: `<解決したい課題・背景を 1〜2 行で記述>`
- **what**: `<対象範囲（In Scope）と対象外（Out of Scope）を箇条書きで明記>`
- **how_verify**: `<検証コマンド・テスト基準・定量的合格条件を実装前に固定>`

## 2. 設計・方針

- `[設計]` `<主要コンポーネント・インターフェース・データ契約をフラットに記述（最大 2 階層）>`
- `[Plan]` `<作業ステップ・コミット分割・ロールバック条件を記述（設計文書のみなら削除可）>`
- `<正本（docs/要件定義/ 等）への相対リンクで重複定義を回避>`

## 3. 物理・数値・実験境界（非物理文書は章ごと削除可）

- `data_zone`: `<provisional / calibrated（設計・探索での holdout_final 利用禁止。混在時は最弱ゾーン継承。最終合否参照時のみ最小サマリ限定で明記）>`
- `stage_scope`: `<Stage 1 / Stage 2 の対象範囲と除外現象（例: フル 2-Way FSI 除外）を明記>`
- `reproducibility`: `<cal_set_hash / git_sha / rng_seed / 数値解法条件（積分器・dt・精度）の記録先>`
- `ssot_and_tbd`: `<glossary.md / 02_aircraft_domain.md 整合確認、CAL-* は ID 参照のみ（該当なしは none）>`
- `uncertainty_and_gate`: `<標本数 n / 不確かさ指標 / Gate A/A+/B の実測・閾値・誤差定義・合否（該当なしは none）>`
- `mivio_check`: `<生座標 / PTS / CFR 検査ステータスと除外基準（実機動画利用時のみ、該当なしは none）>`

## 4. 検証チェックリスト

- [ ] 文字コード UTF-8（BOM なし）・改行 LF・NFC 正規化・箇条書き最大 2 階層
- [ ] 相対リンク切れ 0 件・禁止プレースホルダ/秘密情報/ローカル絶対パス 0 件
- [ ] 検証手順通過（詳細は [docs/documentation_guide.md](../documentation_guide.md) 参照）
