"""Tests for service_load.py. Usage: python3 scripts/test_service_load.py"""

import json
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import service_load


def row(task: str, seconds: float, ok: int = 1, phase: str = "work") -> dict:
    return {"task": task, "seconds": str(seconds), "ok": str(ok), "phase": phase}


def host(available: float, at: float = 5) -> dict:
    return {"time": str(at), "available_mib": str(available), "total_mib": "1000",
            "cpu_percent": "50"}


class Times(unittest.TestCase):
    def test_the_times_depend_only_on_the_agent(self):
        self.assertEqual(service_load.pauses(3, 120, 1200), service_load.pauses(3, 120, 1200))
        self.assertNotEqual(service_load.pauses(3, 120, 1200), service_load.pauses(4, 120, 1200))
        many = [p for n in range(500) for p in service_load.pauses(n, 120, 12000)]
        self.assertAlmostEqual(sum(many) / len(many), 120, delta=5)

    def test_each_agent_starts_with_another_task(self):
        self.assertEqual(service_load.order(4, ["a", "b", "c"]), ["b", "c", "a"])


class Period(unittest.TestCase):
    def folder(self, **plan) -> Path:
        run = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (run / "run.json").write_text(json.dumps({"agents": 1, "office": "x:1", **plan}))
        return run

    def test_an_agent_does_not_wait_longer_than_the_test(self):
        load = service_load.Load(self.folder(pause=600, duration=0.2, warm_up=0))
        begin = time.monotonic()
        load.work(0, begin)
        self.assertAlmostEqual(time.monotonic() - begin, 0.2, delta=0.1)

    def test_the_period_uses_the_clock_of_host_usage(self):
        run = self.folder(pause=0, duration=9, warm_up=0, warm_up_parallel=1,
                          containers=[])
        before = time.monotonic()
        with mock.patch.object(service_load.Load, "one"):
            service_load.drive(run)
        begin, end = service_load.period(run)
        self.assertTrue(before <= begin <= end <= time.monotonic())

    def test_work_after_the_planned_time_does_not_count(self):
        run = self.folder(pause=120, duration=1200)
        (run / "begin").write_text("100")
        (run / "end").write_text("2145")
        self.assertEqual(service_load.period(run), (100, 1300))
        # One agent alone has no pauses and works until all tasks are done.
        (run / "run.json").write_text('{"pause": 0, "duration": 1200}')
        self.assertEqual(service_load.period(run), (100, 2145))


class Evaluation(unittest.TestCase):
    def result(self, rows, hosts=None, exits=("a,running,false",)):
        alone = [row("a", 2), row("b", 10)]
        return service_load.evaluate(alone, rows, hosts or [host(500)], list(exits), (0, 10))

    def test_each_task_is_compared_with_itself(self):
        result = self.result([row("a", 2.1), row("b", 10.5)])
        self.assertAlmostEqual(result["median"], 1.05)
        self.assertTrue(result["passes"])

    def test_every_limit_can_fail_a_run(self):
        good = [row("a", 2)] * 20
        self.assertTrue(self.result(good)["passes"])
        for bad in ({"rows": [row("a", 2.3)] * 20},
                    {"rows": good + [row("a", 3)] * 2},
                    {"rows": good + [row("a", 2, ok=0)]},
                    {"rows": good + [row("a", 2, ok=0, phase="warm-up")]},
                    {"rows": good, "hosts": [host(500), host(99, 20)]},
                    {"rows": good, "exits": ["a,exited,false"]},
                    {"rows": good, "exits": ["a,running,true"]}):
            with self.subTest(bad):
                self.assertFalse(self.result(**bad)["passes"])


class Services(unittest.TestCase):
    """The APIs of both agents, with a stand-in for the agent."""

    def serve(self, answers: dict) -> list:
        seen = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                seen.append((self.path, json.loads(body or b"{}")))
                status, data = answers.get((self.command, self.path), (404, {}))
                raw = json.dumps(data).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
            do_GET = do_POST

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        connect = service_load.http.client.HTTPConnection
        patch = mock.patch.object(
            service_load.http.client, "HTTPConnection",
            lambda name, port, timeout: connect(name, server.server_port, timeout=timeout))
        patch.start()
        self.addCleanup(patch.stop)
        return seen

    def opencode(self, outcome: str) -> list:
        return self.serve({
            ("POST", "/api/session"): (200, {"data": {"id": "s1"}}),
            ("POST", "/api/session/s1/prompt"): (200, {}),
            ("POST", "/api/experimental/session/s1/wait"): (200, {}),
            ("GET", "/api/session/s1"): (200, {"data": {"outcome": outcome}})})

    def test_opencode(self):
        seen = self.opencode("succeeded")
        service_load.ask("opencode", "127.0.0.1", "do it", 5)
        self.assertEqual([path.split("/")[-1] for path, _ in seen],
                         ["session", "prompt", "wait", "s1"])
        self.assertEqual(seen[1][1]["text"], "do it")

    def test_a_failed_session_of_opencode_is_an_error(self):
        self.opencode("failed")
        with self.assertRaises(RuntimeError):
            service_load.ask("opencode", "127.0.0.1", "do it", 5)

    def test_tarvik(self):
        answer = {"choices": [{"message": {"content": "DONE"}}]}
        self.serve({("POST", "/v1/chat/completions"): (200, answer)})
        service_load.ask("tarvik", "127.0.0.1", "do it", 5)

    def test_an_error_of_tarvik_is_an_error(self):
        self.serve({("POST", "/v1/chat/completions"): (500, {})})
        with self.assertRaises(RuntimeError):
            service_load.ask("tarvik", "127.0.0.1", "do it", 5)


if __name__ == "__main__":
    unittest.main()
