# このドキュメントは、このプロジェクトにおいての開発ルールです。

## 目次
- [前提](#premise)
- [コーディングルール](#coding_rules)

<h2 id="premise">前提</h2>

- 2W1H を徹底する
- エンベロープは使用しない
- ネスト構造を減らす
- プロパティの命名規則は `snake_case`
- 日付は `ISO8601 (UTC)` 形式を使用する

<h2 id="coding_rules">コーディングルール</h2>

- 静的解析およびフォーマットは `pyproject.toml`（Ruff）および `.github/workflows/ci.yml` に準拠する。
- 詳細なプロジェクト要件は [`要件定義.md`](./要件定義.md) を参照する。
