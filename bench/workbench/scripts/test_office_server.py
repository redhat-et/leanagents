# /// script
# requires-python = ">=3.12"
# dependencies = ["pandas==2.3.3", "numpy<2"]
# ///
"""Tests for office_server.py. Usage: uv run scripts/test_office_server.py"""

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

import office_server

DELETE = {"name": "email_delete_email", "arguments": {"email_id": "00000479"}}
LOOK = {"name": "email_get_email_information_by_id",
        "arguments": {"email_id": "00000479", "field": "subject"}}


class Office(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.logs = Path(folder.name)
        self.server = office_server.make_server(0, self.logs, "127.0.0.1")
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def post(self, path, body):
        url = f"http://127.0.0.1:{self.server.server_port}{path}"
        request = urllib.request.Request(url, json.dumps(body).encode(),
                                         {"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=10) as answer:
            raw = answer.read()
            return answer.status, json.loads(raw) if raw else None

    def rpc(self, method, params=None, path="/mcp/run1/task1"):
        body = {"jsonrpc": "2.0", "id": 7, "method": method, "params": params or {}}
        return self.post(path, body)[1]

    def call(self, params, path="/mcp/run1/task1"):
        result = self.rpc("tools/call", params, path)["result"]
        return result["content"][0]["text"], result["isError"]

    def logged(self, name="run1/task1"):
        return [json.loads(x) for x in (self.logs / f"{name}.jsonl").read_text().splitlines()]

    def test_a_service_keeps_its_address_and_gets_the_task_that_is_open(self):
        path = "/mcp/run1/current"
        self.assertIn("tools", self.rpc("initialize", path=path)["result"]["capabilities"])
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.call(LOOK, path)
        error.exception.close()
        self.assertEqual(error.exception.code, 409)
        for name in ("task1", "task2"):
            self.assertEqual(self.post(f"/open/run1/{name}", {})[0], 202)
            self.assertFalse(self.call(LOOK, path)[1])  # task2 has fresh data
            self.assertFalse(self.call(DELETE, path)[1])
            self.assertEqual(len(self.logged(f"run1/{name}")), 2)
        self.assertFalse((self.logs / "run1/current.jsonl").exists())

    def test_the_handshake_keeps_the_version_of_the_client(self):
        answer = self.rpc("initialize", {"protocolVersion": "2025-06-18"})
        self.assertEqual(answer["id"], 7)
        self.assertEqual(answer["result"]["protocolVersion"], "2025-06-18")
        self.assertIn("tools", answer["result"]["capabilities"])

    def test_an_unknown_version_gets_a_version_that_we_support(self):
        answer = self.rpc("initialize", {"protocolVersion": "1999-01-01"})
        self.assertIn(answer["result"]["protocolVersion"], office_server.VERSIONS)

    def test_a_notification_gets_no_answer(self):
        body = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        self.assertEqual(self.post("/mcp/run1/task1", body), (202, None))

    def test_all_tools_have_names_that_a_model_api_accepts(self):
        tools = self.rpc("tools/list")["result"]["tools"]
        self.assertEqual(len(tools), 27)
        for tool in tools:
            self.assertRegex(tool["name"], r"^[a-z_]{1,50}$")
            self.assertEqual(tool["inputSchema"]["type"], "object")
            self.assertNotIn("{{", tool["description"])

    def test_a_task_sees_its_own_changes_and_no_other_task_does(self):
        self.assertIn("subject", self.call(LOOK)[0])
        self.call(DELETE)
        self.assertEqual(self.call(LOOK)[0], "Email not found.")
        self.assertIn("subject", self.call(LOOK, "/mcp/run1/task2")[0])
        self.assertIn("subject", self.call(LOOK, "/mcp/run2/task1")[0])

    def test_a_second_connection_does_not_reset_the_task(self):
        self.call(DELETE)
        self.rpc("initialize", {"protocolVersion": "2025-06-18"})
        self.assertEqual(self.call(LOOK)[0], "Email not found.")

    def test_calls_are_logged_with_the_names_of_workbench(self):
        self.call(DELETE)
        self.assertEqual(self.logged()[0]["call"],
                         'email.delete_email.func(email_id="00000479")')
        self.assertTrue(self.logged()[0]["ok"])

    def test_a_task_without_calls_still_has_a_log(self):
        self.rpc("initialize", {"protocolVersion": "2025-06-18"})
        self.assertEqual(self.logged(), [])

    def test_a_rejected_call_is_an_error_for_the_agent_and_not_ok_in_the_log(self):
        text, is_error = self.call({"name": "email_delete_email", "arguments": {"id": "1"}})
        self.assertTrue(is_error)
        self.assertIn("id", text)
        self.assertFalse(self.logged()[0]["ok"])
        self.assertTrue(self.call({"name": "email_format_disk", "arguments": {}})[1])

    def test_an_optional_argument_can_be_null(self):
        text, is_error = self.call({"name": "email_search_emails",
                                    "arguments": {"query": "gala", "date_min": None}})
        self.assertFalse(is_error, text)

    def test_other_paths_are_refused(self):
        for path in ("/", "/mcp/run1", "/mcp/../x", "/mcp/run1/..", "/mcp/a/b/c"):
            with self.assertRaises(urllib.error.HTTPError) as caught:
                self.post(path, {"jsonrpc": "2.0", "id": 1, "method": "ping"})
            self.assertEqual(caught.exception.code, 404, path)

    def test_a_request_that_is_not_json_is_refused(self):
        url = f"http://127.0.0.1:{self.server.server_port}/mcp/run1/task1"
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(urllib.request.Request(url, b"hello"), timeout=10)
        self.assertEqual(caught.exception.code, 400)


class CacheTest(unittest.TestCase):
    """With the cache, many agents get the same answers as without it."""

    CREATE = ("email_send_email", {"recipient": "a@atlas.com", "subject": "x", "body": "y"})
    CALLS = (("email_search_emails", {"query": "x"}), (LOOK["name"], LOOK["arguments"]),
             (DELETE["name"], DELETE["arguments"]), (LOOK["name"], LOOK["arguments"]), CREATE,
             ("email_search_emails", {"query": "x"}), ("no_such_tool", {}),
             ("email_search_emails", {"wrong": "argument"}))

    def play(self, cache, name, calls=CALLS):
        with tempfile.TemporaryDirectory() as tmp:
            task = office_server.Task(Path(tmp, f"{name}.jsonl"), cache)
            answers = [task.call(*c) for c in calls]
            return answers, task.log.read_text()

    def test_same_answers_and_logs(self):
        cache = {}
        plain = self.play(None, "one")
        self.assertEqual(self.play(cache, "one"), plain)
        self.assertEqual(self.play(cache, "two"), plain)

    def test_a_new_call_after_answers_from_the_cache_sees_the_changes(self):
        cache = {}
        self.play(cache, "one", self.CALLS[:3])
        calls = [*self.CALLS[:3], ("email_search_emails", {"query": "budget"}), self.CALLS[3]]
        self.assertEqual(self.play(cache, "two", calls), self.play(None, "two", calls))

    def test_repeated_calls_do_not_run_again(self):
        cache = {}
        with mock.patch.object(office_server.Task, "execute",
                               side_effect=office_server.Task.execute) as execute:
            self.play(cache, "one")
            first = execute.call_count
            self.play(cache, "two")
        self.assertGreater(first, 0)
        self.assertEqual(execute.call_count, first)


if __name__ == "__main__":
    unittest.main()
