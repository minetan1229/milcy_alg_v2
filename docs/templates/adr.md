# ADR-<YYYYMMDD-NN>: <決定タイトル>

- `adr_id`: `<YYYYMMDD-NN>`
- `created_at`: `<YYYY-MM-DDTHH:MM:SSZ>`
- `status`: `<accepted | rejected（master マージ前に確定し、proposed のままマージ禁止）>`
- `binding_role`: `adr`
- `supersedes`: `<置換対象の旧 ADR ID をカンマ区切りで記載。新規は none>`
- `source_requirements`: `<関連する REQ-* / CAL-* ID を列挙。該当なしは none>`

<!--
配置先: docs/adr/YYYYMMDD-NN-<kebab-case>.md（初回作成時に docs/adr/README.md も併設）。
運用: master マージ後は append-only（ステータス欄を含め変更禁止）。置換時は新 ADR の supersedes へ旧 ADR ID を記載し、有効一覧は docs/adr/README.md のみ更新する。
複製時に本コメントブロックと未記入の <...> プレースホルダはすべて実内容へ置換・削除すること。
-->

## 1. 背景・課題（Why）

- `<判断が必要になった背景・制約・トレードオフを記述>`

## 2. 決定内容（What）

- `<採用した設計判断と、比較した代替案の採用・不採用理由を簡潔に記述>`

## 3. 影響範囲と検証基準（How Verify）

- `<影響を受けるコード・docs/要件定義/・docs/基本設計/・CI ゲートを列挙>`
- `<この決定が妥当であることを確認する検証手段・再検討トリガーを記述>`
