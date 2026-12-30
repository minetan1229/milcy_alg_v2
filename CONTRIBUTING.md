# 開発ルール

## 目次

- [前提](#premise)
- [コーディングルール](#coding_rules)

<h2 id="premise">前提</h2>

- 2W1H を明確にして設計・報告する
- 不要なエンベロープは使用しない
- ネスト構造を減らし、単一責任を守る
- プロパティおよびデータキーの命名規則は `snake_case` とする
- 日時は ISO8601（UTC）形式を使用する
- 関数名はひと目で役割がわかるようにし、責務外の副作用を持たせない

<h2 id="coding_rules">コーディングルール</h2>

- 改行コードは LF（ただし `.gitattributes` 定義の `*.bat`・`*.cmd` は CRLF 例外）・文字コードは UTF-8（BOM なし）で統一する
- Python 3.12 のフォーマット・lint は `pyproject.toml`（`ruff`）に従う
- 公開 API や物理定数・単位（SI）・座標系（FRD/NED）は明示的な型・契約で表現する
