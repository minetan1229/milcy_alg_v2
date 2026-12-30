# milcy algolithm version 2

## 目次

comming soon

### コーディングルール

[コーディングルールはこちら](https://github.com/minetan1229/milcy_alg_v2/blob/master/CONTRIBUTING.md)

### 開発構成の概要

comming soon

### 仕様技術

comming soon

### 環境構築の手順

comming soon

### ディレクトリー構造

comming soon

### コンポーネントの責務早見表

comming soon

### gitとgithubの運用方法

### ブランチについて

devlopブランチが開発環境でmasterが本番環境です。

| ブランチ名 | 役割                               | 派生元  | マージ先        |
| ---------- | ---------------------------------- | ------- | --------------- |
| master     | 公開するものを置くブランチ         |         |                 |
| develop    | 開発中のものを置くブランチ         | master  | master          |
| release    | 次にリリースするものを置くブランチ | develop | develop, master |
| feature-\* | 新機能開発中に使うブランチ         | develop | develop         |
| hotfix-\*  | 公開中のもののバグ修正用ブランチ   | master  | develop, master |

### コミットメッセージの記法

fix：バグ修正
hotfix：クリティカルなバグ修正
add：新規（ファイル）機能追加
update：機能修正（バグではない）
change：仕様変更
clean：整理（リファクタリング等）
disable：無効化（コメントアウト等）
remove：削除（ファイル）
upgrade：バージョンアップ
revert：変更取り消し

issueを上げる際はテンプレートを利用してください。

### プロジェクトを進めるうえでの参考記事

https://github.com/minetan1229/mivio
etc.

