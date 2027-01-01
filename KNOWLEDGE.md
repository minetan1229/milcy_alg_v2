# KNOWLEDGE.md

一度犯したミスや環境固有の罠を記録する非規範の再発防止メモ。仕様や検証基準の正本は `docs/要件定義/` および契約ファイルに置く。

Public リポジトリ衛生: 秘密情報（PAT・Webhook URL・資格情報）やローカル絶対パスを記載しない。

## 記録フォーマット

- `K-001 | YYYY-MM-DD | tag1,tag2 | 事象 | 原因 | 再発防止策`
- 旧 4 列形式（`YYYY-MM-DD | 事象 | 原因 | 再発防止策`）も `tools/knowledge.py` で後方互換読み取り可能。

## 使い方（tools/knowledge.py）

```bash
python3 tools/knowledge.py add --tags tools,git \
  --incident "事象" --cause "原因" --prevention "再発防止策"
python3 tools/knowledge.py load --tag tools --limit 10
python3 tools/knowledge.py validate
```

## 記録一覧
