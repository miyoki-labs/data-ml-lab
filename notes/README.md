# 学習ノート

学習のたびに「初めて知ったこと」と「つまずいたところ」をテーマ別に積む。Obsidian で `notes/` を開けば、そのまま読める。

## ファイル

- [linux.md](linux.md) — Linux（ファイル・権限・パイプ・プロセス・定期実行）
- [git.md](git.md) — Git・GitHub（コミット・ブランチ・リモート・PR）
- [docker.md](docker.md) — Docker（イメージ・コンテナ）
- [sql.md](sql.md) — SQL（SQL Server を Docker で立てる・MySQL との違い・WHERE／ORDER BY／GROUP BY）
- [aws.md](aws.md) — AWS（AWS Certified AI Practitioner：練習問題の結果・サービス名・機械学習の基礎・業務への使い道）
- [iot.md](iot.md) — IoT（SwitchBot ハブ2で温湿度を取って SQL Server に貯める：API の使い方・最初の課題。API で温湿度を1回取るところまで確認、SQL Server への保存はまだ）
- [system-reading.md](system-reading.md) — システムの読み方と AI の使い分け（9領域の地図・考え方10個・AWS の図の読み方・CI の観点・会話とモデルの分け方。「確かめていないこと」を分けて書く）
- [materials.md](materials.md) — 教材リスト（資格の勉強と作業を兼ねられるもの。この1つだけは「用語・つまずき・使い道」ではなく教材の一覧）

## 書き方

- 各ファイルは「**用語・コマンド**（一言の意味）」「**つまずいたところ**（最初の理解 → 正しい理解）」「**使い道**」の3つに分ける
- つまずいたところは、質問して直した理解をそのまま残す（同じところで二度つまずかないため）
- このリポジトリは公開なので、技術の話だけを書く

## Obsidian で開くとき

`notes/` フォルダを「保管庫（Vault）として開く」。Obsidian が作る `.obsidian/` は `.gitignore` で公開しない。
