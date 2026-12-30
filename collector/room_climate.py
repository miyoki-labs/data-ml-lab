"""SwitchBot ハブ2の温度と湿度を1回読んで、CSV に1行足す。

設計は docs/design/room_climate.md。
鍵・署名・ヘッダー・deviceId・応答本文は、どこにも出力しない（このリポジトリは公開）。
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import csv
import hashlib
import hmac
import http.client
import io
import json
import os
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path
from typing import Callable

BASE_URL = "https://api.switch-bot.com/v1.1"
KEY_FILE = Path.home() / ".secrets" / "switchbot.env"
KEY_NAMES = ("SWITCHBOT_TOKEN", "SWITCHBOT_SECRET")
OUT_DIR = Path.home() / "room-climate"
CSV_NAME = "room_climate.csv"
LOG_NAME = "room_climate.log"
HEADER = ["measured_at", "temperature", "humidity", "light_level"]
ATTEMPTS = 3
RETRY_WAIT_SECONDS = 20

HttpGet = Callable[[str, dict[str, str]], tuple[int, bytes]]
Sleep = Callable[[float], None]


class Stop(Exception):
    """失敗ログに書いてよい文言だけを持つ。"""


def now_text() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def read_keys(path: Path) -> tuple[str, str]:
    if not path.is_file():
        raise Stop(f"鍵のファイルがありません: {path.name}")
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        name, separator, value = line.partition("=")
        if separator and name.strip() in KEY_NAMES:
            values[name.strip()] = value.strip().strip("\"'")
    missing = [name for name in KEY_NAMES if not values.get(name)]
    if missing:
        raise Stop("鍵の行がないか空です: " + ", ".join(missing))
    return values[KEY_NAMES[0]], values[KEY_NAMES[1]]


def make_headers(token: str, secret: str) -> dict[str, str]:
    t = str(int(time.time() * 1000))
    nonce = str(uuid.uuid4())
    digest = hmac.new(secret.encode(), (token + t + nonce).encode(), hashlib.sha256).digest()
    return {"Authorization": token, "sign": base64.b64encode(digest).decode(), "t": t, "nonce": nonce}


def http_get(url: str, headers: dict[str, str]) -> tuple[int, bytes]:
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        with error:
            return error.code, b""


def get_body(path: str, keys: tuple[str, str], get: HttpGet, sleep: Sleep) -> dict:
    # スリープ復帰の直後は回線がまだ無いことがあるので、通信エラーだけは少し待って試し直す
    for attempt in range(1, ATTEMPTS + 1):
        try:
            status, raw = get(BASE_URL + path, make_headers(*keys))
            break
        except (OSError, http.client.HTTPException) as error:
            if attempt == ATTEMPTS:
                raise Stop(f"通信エラー ({type(error).__name__})") from None
            sleep(RETRY_WAIT_SECONDS)
    if status != 200:
        raise Stop(f"HTTP {status}")
    payload = json.loads(raw)
    if payload.get("statusCode") != 100:
        raise Stop("API が成功以外を返しました")  # 応答の中身はログに写さない
    return payload["body"]


def fetch_row(keys: tuple[str, str], get: HttpGet, sleep: Sleep) -> list:
    devices = get_body("/devices", keys, get, sleep).get("deviceList", [])
    hubs = [device for device in devices if device.get("deviceType") == "Hub 2"]
    if len(hubs) != 1:
        raise Stop(f"Hub 2 が {len(hubs)} 台です（1台を想定）")
    body = get_body(f"/devices/{hubs[0]['deviceId']}/status", keys, get, sleep)
    for name in ("temperature", "humidity"):
        if not isinstance(body.get(name), (int, float)):
            raise Stop(f"応答に {name} の数値がありません")
    light = body.get("lightLevel")
    return [now_text(), body["temperature"], body["humidity"], light if isinstance(light, int) else ""]


def append_row(out_dir: Path, row: list) -> None:
    path = out_dir / CSV_NAME
    # 途中で失敗しても半端な行が残らないように、別のファイルに全部書いてから差し替える
    temp = out_dir / (CSV_NAME + ".tmp")
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        old = path.read_bytes() if path.exists() else b""
        added = io.StringIO()
        writer = csv.writer(added)
        if not old:
            writer.writerow(HEADER)
        writer.writerow(row)
        temp.write_bytes(old + added.getvalue().encode("utf-8"))
        os.replace(temp, path)
    except OSError as error:  # Excel で開いたままだと差し替えられない
        with contextlib.suppress(OSError):
            temp.unlink(missing_ok=True)
        raise Stop(f"CSV に書けません ({type(error).__name__})") from None


def log_failure(out_dir: Path, text: str) -> None:
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        with (out_dir / LOG_NAME).open("a", encoding="utf-8") as file:
            file.write(f"{now_text()} {text}\n")
    except OSError:
        pass  # ログにも書けないときは、終了コードだけで知らせる


def main(
    argv: list[str] | None = None,
    *,
    get: HttpGet = http_get,
    sleep: Sleep = time.sleep,
    key_file: Path = KEY_FILE,
) -> int:
    parser = argparse.ArgumentParser(description="部屋の温湿度を CSV に1行足す")
    parser.add_argument("--out", type=Path, default=OUT_DIR, help="出力先のフォルダ")
    out_dir = parser.parse_args(argv).out
    try:
        append_row(out_dir, fetch_row(read_keys(key_file), get, sleep))
    except Stop as error:
        reason = str(error)
    except Exception as error:  # 例外の文言には鍵や URL が混ざりうるので型名だけ残す
        reason = f"想定外の失敗 ({type(error).__name__})"
    else:
        print("記録しました")  # pythonw では標準出力が無く、何も出ない
        return 0
    log_failure(out_dir, reason)
    print(f"停止: {reason}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
