# Contributing to milcy_alg_v2

## 前提（プロジェクト共通ルール）

- 2w1h を徹底する
- エンベロープは使用しない
- ネスト構造を減らす
- プロパティの命名規則は `snake_case`
- 日付は ISO8601（UTC / `Z` 終端）形式を使用する
- 関数名はひと目でわかるようにし、関数名以外のことはさせないように

## 基本ルール

- Python 3.12（ローカル互換 3.11+）、コードスタイルは `ruff`（`line-length = 88`, `E, F, I, B, UP, SIM`）。
- 改行コードは **LF 固定**（`.gitattributes` 管理。ただし `AGENTS.md` は編集禁止）。
- 境界シリアライズは JSON / Parquet / `.npz(allow_pickle=False)` のみ許可します。`pickle` / `_pickle` / `dill` / `marshal` / `shelve` の使用は Gate A で禁止されています。
- 4 層単方向依存（`L1 <- L2 <- L3`, `L4 -> L1..L3` 読取のみ）を厳守してください。

## PR 前の必須チェック（Gate A）

```bash
python3 scripts/check_traceability_dag.py
python3 scripts/check_gate_a.py
ruff check src tests scripts
pytest -v
```

`native/` を変更する PR および M2/M3/M4 マイルストーン完了ゲートでは、Compute PC の pinned OCI 上で Gate B（`scripts/run_gate_b_oci.sh`）を通過させてください。

## ブランチ・コミット規約

- 既定ブランチは `master` です。作業ブランチは `feat/<topic>`・`fix/<topic>`・`docs/<topic>` を推奨します。
- コミット接頭辞例: `add:`, `fix:`, `update:`, `change:`, `clean:`, `docs:`, `test:`。
