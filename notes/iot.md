# IoT（SwitchBot ハブ2で温湿度を取る）

休み日の趣味枠（2026-11-03 から）の最初の題材。ハブ2の温度・湿度を API で取り、SQL Server に貯める。株価の毎日の収集（`collect_daily.sh`）と同じ型で作れる。

ハブ2は購入済み（本人の申告・2026-11-09）。2026-12-28 に東京の家で設置し、SwitchBot アプリに温度と湿度が表示された（本人の確認）。同じ日に API で状態（Status）を1回呼び、応答に `temperature` と `humidity` が入っていた（確認に使ったスクリプトは一時的なもので、このリポジトリには入れていない）。熊本の家では使えない状態で、理由は未確認。**確認済み**と**未確認**は行ごとに分けて書く。

## 使うもの

| もの | 状況 |
|---|---|
| SwitchBot ハブ2 | 購入済み（申告）。温度・湿度・明るさのセンサー付き。アプリの初期設定は 2026-12-28 に済み（本人の確認）。**購入日・価格は未確認**。熊本で使えない理由も未確認 |
| SwitchBot アプリ（スマホ） | ハブ2の初期設定と、API の鍵の発行に使う。鍵の出し方（公式の README・2026-12-28 確認・アプリ 9.0 以上）＝Profile > Preferences > About で App Version を10回タップ > Developer Options > Get Token。⚠️ 日本語の画面の名前は未確認 |

## API の使い方

出典＝公式の OpenWonderLabs/SwitchBotAPI（GitHub：https://github.com/OpenWonderLabs/SwitchBotAPI・2026-11-03 確認）。

| 項目 | 内容 |
|---|---|
| ハブ2に使える操作 | 一覧の取得（List）・状態の取得（Status）・Webhook。**コマンド（操作の送信）は使えない**＝見るだけ（公式の README にある対応表で確認。⚠️ 仕様は更新されうる＝設置して使い始める前に同じ表をもう一度見る） |
| 使える回数 | 1日あたり 10,000 回まで（個人利用） |
| 認証 | Open Token ＋ secret の2つ。リクエストのヘッダーに `Authorization`（トークン）・`sign`・`t`・`nonce` を付ける |
| `sign` の作り方 | `token + t + nonce` を、secret を鍵にして HMAC-SHA256 で署名したもの。`t` は 13 桁のミリ秒の時刻、`nonce` は毎回変える文字列 |
| ハブ2の状態で返る項目 | `deviceId`・`deviceType`・`hubDeviceId`・`temperature`（温度）・`humidity`（湿度）・`lightLevel`（明るさ）・`version` |
| Webhook で届く項目 | `deviceType`・`deviceMac`・`temperature`・`humidity`・`lightLevel`・`scale`・`timeOfSample` |

- 💭 推測：この API は SwitchBot のクラウド経由なので、ハブ2がネットにつながっていれば、取る側は別の場所（熊本の家など）でもよいはず。**未確認**＝2026-12-28 に Status は1回取れたが、呼んだ PC の場所を記録していないので、別の場所から取れるかはまだ分からない
- 家電の操作（赤外線リモコン）は後回し（2026-11-09 決定）。最初は温度・湿度を見るだけ
- 呼び出す URL（公式の README・2026-12-28 確認）＝一覧 `GET https://api.switch-bot.com/v1.1/devices`、状態 `GET https://api.switch-bot.com/v1.1/devices/{deviceId}/status`
- ⚠️ `sign` を大文字にするかは、公式のサンプルコードの間で分かれている（2026-12-28 確認。Python・JavaScript の例は大文字にしない／PHP・Go の例は大文字にする）。2026-12-28 の実測では**大文字にしない形で通った**（大文字にした形は試していない）
- 🔴 **トークンと secret は、コードにもこのリポジトリにも書かない**。環境変数かコードの外のファイルに置く（このリポジトリは公開）

## 最初の小さな課題

「ハブ2の温度・湿度を **1日1回** 取って、SQL Server の表に1行足す」。

1. 状態の取得（Status）で、温度・湿度・明るさを JSON で受け取る。⚠️ Status の応答に時刻の項目があるかは未確認（`timeOfSample` は Webhook の項目）＝無ければ、取った時刻は自分のスクリプトで記録する
2. SQL Server に表（例：`room_climate`＝取った時刻・温度・湿度・明るさ）を作る
3. 取った値を `INSERT` する。株価の収集と同じく、同じ時刻を二重に入れない仕掛けを先に決める
4. 動いたら、`GROUP BY` で日ごとの平均を出してみる（SQL の練習にもなる）

- ⚠️ 手順2〜4は設計の案で、動かして確かめたものではない
- 1日1回で足りるかは、使ってみてから決める（回数の上限 10,000 回/日には、ほど遠い）

## つまずいたところ

（動かし始めたら足す）
