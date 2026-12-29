"""room_climate を、本物の API を呼ばずに固定の応答で確かめる。値はすべて合成。"""

import contextlib
import io
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from collector import room_climate

DUMMY_TOKEN = "DUMMY-TOKEN-0001"
DUMMY_SECRET = "DUMMY-SECRET-0001"
HUB = {"deviceType": "Hub 2", "deviceId": "DUMMY-DEVICE"}
STATUS = {"temperature": 18.3, "humidity": 55, "lightLevel": 3}


def ok(body: dict, status_code: int = 100) -> tuple[int, bytes]:
    return 200, json.dumps({"statusCode": status_code, "body": body}).encode()


class FakeApi:
    """呼ばれた順に応答を返す。例外を渡すと、その呼び出しで投げる。"""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = 0

    def __call__(self, url: str, headers: dict[str, str]) -> tuple[int, bytes]:
        response = self.responses[self.calls]
        self.calls += 1
        if isinstance(response, Exception):
            raise response
        return response


def success() -> tuple:
    return ok({"deviceList": [HUB]}), ok(STATUS)


class RoomClimateTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.out = root / "out"
        self.key_file = root / "switchbot.env"
        self.key_file.write_text(
            f"SWITCHBOT_TOKEN={DUMMY_TOKEN}\nSWITCHBOT_SECRET={DUMMY_SECRET}\n", encoding="utf-8"
        )
        self.waits: list[float] = []
        self.stdout = io.StringIO()

    def run_once(self, api: FakeApi) -> int:
        with contextlib.redirect_stdout(self.stdout):
            return room_climate.main(
                ["--out", str(self.out)], get=api, sleep=self.waits.append, key_file=self.key_file
            )

    def rows(self) -> list[str]:
        path = self.out / room_climate.CSV_NAME
        return path.read_text(encoding="utf-8").splitlines() if path.is_file() else []

    def log_lines(self) -> list[str]:
        path = self.out / room_climate.LOG_NAME
        return path.read_text(encoding="utf-8").splitlines() if path.is_file() else []

    def assert_failed(self, api: FakeApi, reason: str) -> None:
        self.assertEqual(self.run_once(api), 1)
        self.assertEqual(self.rows(), [])
        self.assertEqual(len(self.log_lines()), 1)
        self.assertIn(reason, self.log_lines()[0])

    def test_success_appends_one_row_and_header_only_once(self):
        self.assertEqual(self.run_once(FakeApi(*success())), 0)
        self.assertEqual(len(self.rows()), 2)
        self.assertEqual(self.run_once(FakeApi(*success())), 0)
        self.assertEqual(len(self.rows()), 3)
        self.assertEqual(self.rows()[0], "measured_at,temperature,humidity,light_level")
        self.assertTrue(self.rows()[1].endswith(",18.3,55,3"))
        self.assertEqual(self.log_lines(), [])

    def test_missing_light_level_is_blank(self):
        api = FakeApi(ok({"deviceList": [HUB]}), ok({"temperature": 18.3, "humidity": 55}))
        self.assertEqual(self.run_once(api), 0)
        self.assertTrue(self.rows()[1].endswith(",18.3,55,"))

    def test_missing_key_file(self):
        self.key_file.unlink()
        self.assert_failed(FakeApi(), "鍵のファイル")

    def test_missing_key_line(self):
        self.key_file.write_text(f"SWITCHBOT_TOKEN={DUMMY_TOKEN}\n", encoding="utf-8")
        self.assert_failed(FakeApi(), "SWITCHBOT_SECRET")

    def test_http_error_is_not_retried(self):
        api = FakeApi((401, b""))
        self.assert_failed(api, "HTTP 401")
        self.assertEqual(api.calls, 1)

    def test_api_status_code_error_is_not_retried(self):
        api = FakeApi(ok({}, status_code=190))
        self.assert_failed(api, "API が成功以外")
        self.assertNotIn("190", self.log_lines()[0].split(" ", 1)[1])
        self.assertEqual(api.calls, 1)

    def test_no_hub(self):
        self.assert_failed(FakeApi(ok({"deviceList": []})), "0 台")

    def test_two_hubs(self):
        self.assert_failed(FakeApi(ok({"deviceList": [HUB, HUB]})), "2 台")

    def test_missing_humidity(self):
        api = FakeApi(ok({"deviceList": [HUB]}), ok({"temperature": 18.3}))
        self.assert_failed(api, "humidity")

    def test_csv_not_writable(self):
        (self.out / room_climate.CSV_NAME).mkdir(parents=True)
        self.assertEqual(self.run_once(FakeApi(*success())), 1)
        self.assertIn("CSV に書けません", self.log_lines()[0])

    def test_failure_while_writing_keeps_old_csv(self):
        self.assertEqual(self.run_once(FakeApi(*success())), 0)
        before = self.rows()
        write_bytes = Path.write_bytes

        def write_half_then_fail(path: Path, data: bytes) -> int:
            write_bytes(path, data[: len(data) // 2])
            raise OSError("disk full")

        for target, name, fake in (
            (Path, "write_bytes", write_half_then_fail),
            (room_climate.os, "replace", mock.Mock(side_effect=PermissionError())),
        ):
            with self.subTest(name), mock.patch.object(target, name, fake):
                self.assertEqual(self.run_once(FakeApi(*success())), 1)
                self.assertEqual(self.rows(), before)
                self.assertEqual(list(self.out.glob("*.tmp")), [])

    def test_network_error_is_retried(self):
        api = FakeApi(urllib.error.URLError("offline"), *success())
        self.assertEqual(self.run_once(api), 0)
        self.assertEqual(len(self.rows()), 2)
        self.assertEqual(self.waits, [room_climate.RETRY_WAIT_SECONDS])

    def test_network_error_gives_up_after_three_tries(self):
        api = FakeApi(*[TimeoutError()] * room_climate.ATTEMPTS)
        self.assert_failed(api, "TimeoutError")
        self.assertEqual(api.calls, 3)
        self.assertEqual(len(self.waits), 2)

    def test_key_values_never_reach_output(self):
        self.assertEqual(self.run_once(FakeApi(*success())), 0)
        self.assertEqual(self.run_once(FakeApi(RuntimeError(f"{DUMMY_TOKEN} {DUMMY_SECRET}"))), 1)
        everything = "\n".join(self.rows() + self.log_lines() + [self.stdout.getvalue()])
        self.assertNotIn(DUMMY_TOKEN, everything)
        self.assertNotIn(DUMMY_SECRET, everything)
        self.assertNotIn(HUB["deviceId"], everything)
        self.assertIn("RuntimeError", self.log_lines()[0])

    def test_runs_without_stdout(self):
        with contextlib.redirect_stdout(None):
            code = room_climate.main(
                ["--out", str(self.out)],
                get=FakeApi(*success()),
                sleep=self.waits.append,
                key_file=self.key_file,
            )
        self.assertEqual(code, 0)
        self.assertEqual(len(self.rows()), 2)


if __name__ == "__main__":
    unittest.main()
