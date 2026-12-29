"""Tests for start_time.py: uv run scripts/test_start_time.py"""

import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import ClassVar

import start_time


class Agent(BaseHTTPRequestHandler):
    """Answers with the statuses in the list, and repeats the last one."""

    statuses: ClassVar[list[int]] = []

    def do_GET(self) -> None:
        self.send_response(self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0])
        self.end_headers()

    def log_message(self, *_) -> None:
        pass


class WaitUntilReady(unittest.TestCase):
    def setUp(self) -> None:
        self.server = HTTPServer(("127.0.0.1", 0), Agent)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.port = self.server.server_port

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def test_a_server_error_is_not_ready(self) -> None:
        Agent.statuses = [503, 503, 404]
        start_time.wait_until_ready("127.0.0.1", self.port, 5)
        self.assertEqual(Agent.statuses, [404])

    def test_gives_up_when_the_agent_never_gets_ready(self) -> None:
        Agent.statuses = [503]
        begin = time.monotonic()
        with self.assertRaises(TimeoutError):
            start_time.wait_until_ready("127.0.0.1", self.port, .3)
        self.assertLess(time.monotonic() - begin, 3)

    def test_gives_up_when_nothing_listens(self) -> None:
        with self.assertRaises(TimeoutError):
            start_time.wait_until_ready("127.0.0.1", 1, .3)


if __name__ == "__main__":
    unittest.main()
