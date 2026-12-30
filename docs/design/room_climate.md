# 設計：部屋の温湿度を1時間おきに記録する（`collector/room_climate.py`）

SwitchBot ハブ2 の温度・湿度を、この PC（Windows 11）が1時間おきに取って CSV にためる。ハブ2 は API v1.1 で読めることを確かめてある（`notes/iot.md`・2026-12-28）。アプリに書き出しが見つからなかったので、自分で取り始めた分から手元に残す。

SQL Server への取り込みは、この設計の範囲外（後で手で行う）。毎時の処理は Docker と SQL Server の起動に頼らない。

## 1. 画面一覧

画面は作らない（裏で動くスクリプト1本）。人が見るのは次の3つだけ。

| 画面名 | いつ開くか | 中身 |
|---|---|---|
| 記録CSV | 記録を見たいとき・翌日に行数を数えるとき | `~/room-climate/room_climate.csv` |
| 失敗ログ | 行が抜けているとき・失敗の通知が出たとき | `~/room-climate/room_climate.log` |
| タスク設定 | 止めたいとき・動いているか確かめたいとき | Windows タスクスケジューラの `MiyokiRoomClimate` |

## 2. 処理の流れ（遷移）

```
タスクが起動（1時間おき）
 → ① 鍵を読む ………………………… 失敗 → 失敗ログに1行・exit 1
 → ② GET /v1.1/devices …………… 通信エラー → 20秒待って再試行（合計3回）→ それでも失敗 → 失敗ログ・exit 1
                                       HTTP エラー・API の statusCode 異常 → 再試行せず失敗ログ・exit 1
 → ③ Hub 2 がちょうど1台か ……… 違う → 失敗ログ・exit 1
 → ④ GET /v1.1/devices/{id}/status  失敗の扱いは ② と同じ
 → ⑤ temperature と humidity があるか … 無い → 失敗ログ・exit 1
 → ⑥ 記録CSV に1行足す ………… 書けない（開いたまま等）→ 失敗ログ・exit 1
 → exit 0
```

失敗したときは、記録CSV に何も足さない。

## 3. 機能設計

| 機能 | 中身 | 失敗したとき |
|---|---|---|
| 共通：失敗の記録 | 失敗ログに「時刻 区分」を1行足す。鍵・署名・ヘッダー・deviceId・応答本文は書かない。想定外の例外は型名だけ | ログにも書けないときは exit 1 だけ返す |
| 共通：出力 | `pythonw.exe` で動かすので、標準出力が無くても落ちない | 表示はしない（記録は失敗ログに残る） |
| 鍵を読む | `~/.secrets/switchbot.env` の `SWITCHBOT_TOKEN=` と `SWITCHBOT_SECRET=` の行。読むだけ | 失敗ログ・exit 1（足りない行の名前だけ書く） |
| API を呼ぶ | 署名は Base64(HMAC-SHA256(secret, token + t + nonce))。ヘッダーは `Authorization`・`sign`・`t`・`nonce`。読み取りの2本だけ | 通信エラーだけ再試行。他は失敗ログ・exit 1 |
| 記録する | 既定の出力先は `~/room-climate/`（リポジトリの外）。`--out <フォルダ>` で変える。ファイルが無いか空なら見出しを書く。`lightLevel` が無いときは空欄 | 失敗ログ・exit 1 |
| タスク登録（実機の設定） | 名前 `MiyokiRoomClimate`・1時間おき（期限なし）・ログオン中のユーザー（Interactive / Limited）・`pythonw.exe "<リポ>\collector\room_climate.py"`・StartWhenAvailable・多重起動は無視・実行時間の上限5分・スリープは解除しない・バッテリーでも動かす | 失敗した回は `task-health.ps1` が `Miyoki*` の前回失敗として拾う。止めるときは `Disable-ScheduledTask -TaskName MiyokiRoomClimate` |

## 4. ER 図（データの形）

```mermaid
erDiagram
    room_climate_csv {
        DATETIMEOFFSET measured_at "時差つき ISO 8601（秒まで）"
        DECIMAL temperature "摂氏"
        DECIMAL humidity "パーセント"
        INT light_level "無いときは空欄"
    }
```

- `room_climate_csv` を使う画面：記録CSV
- 1行＝1回の取得。見出しは `measured_at,temperature,humidity,light_level`

## 5. 受け入れ条件（数えられる形）

テストは `tests/test_room_climate.py`（本物の API を呼ばない・標準ライブラリだけ）。

- AC1 成功：1回で見出し＋1行・2回で見出し＋2行（見出しは1回だけ）・終了コード 0
- AC2 次のどれでも、CSV の行が増えず、失敗ログに1行、終了コード 1：鍵のファイルや行が無い／HTTP エラー／API の statusCode 異常／Hub 2 が0台か2台以上／`temperature` か `humidity` が無い／CSV に書けない。HTTP エラーと statusCode 異常は再試行しない（API を呼ぶのは1回）
- AC3 通信エラーは合計3回まで試す。2回目で成功すれば1行増える。3回とも失敗すれば終了コード 1
- AC4 鍵の値が CSV・失敗ログ・標準出力のどれにも出ない
- AC5 CI の `python -m unittest discover -s tests -t .`（Python 3.13）と `ruff check .`（0.8.6）が通る
- AC6 実機：手で1回実行すると CSV の行が1行だけ増え、終了コード 0
- AC7 実機：登録後にタスクを手で1回起動すると、LastTaskResult が 0 で、行がさらに1行増える
- AC8 実機：鍵の値が CSV・失敗ログ・リポジトリのファイルに0件（値は表示せず件数だけ数える。検査が働くことはダミーの対照で確かめる）
- AC10 実機：登録した設定を読み返して、§3「タスク登録」のとおりであること＝繰り返しが1時間で期限なし・実行するファイルと引数・Interactive / Limited・StartWhenAvailable が有効・多重起動は無視・実行時間の上限5分・スリープ解除は無効・バッテリーでも開始して止めない
- AC9 実機（登録の翌日）：自動実行だけで数える。起点は AC7 を確かめた直後の行数と時刻で、それより後の24時間は手で実行しない。起点より後・24時間後までに増えた行を `measured_at` の「年月日と時」でまとめ、異なる時間帯が20以上あること（起点までの行と、AC6・AC7 の手動の行は数えない）。手で実行してしまった場合は、その行を除いて数える。20に満たなければ、抜けた時刻と理由を書く

## 6. 範囲外

SQL Server への取り込み、グラフ、通知、リモコン操作、他の機器、Mac、クラウド。
