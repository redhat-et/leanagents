"""Tests for replay.py and mock_office.py. Usage: uv run scripts/test_replay.py"""

import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

import mock_office
import replay

TARVIK_LOG = """🔵 [TARVIK] LLM response received provider=openai iteration=1 stop_reason=tool_use
→ office_email_search_emails {"query":"a → b {x}"}
🔵 [TARVIK] executing tool tool=x→ office_calendar_search_events {"query":" "}
← office_email_search_emails ok: [{"a": 1}]
🔵 [TARVIK] LLM response received provider=openai iteration=2 stop_reason=end_turn
"""
OPENCODE_LOG = """\x1b[0m
> build · some/model
\x1b[0m⚙ \x1b[0mexecute {"code":"return await search({});"} \x1b[90m\x1b[0m
> build · some/model
"""
SEARCH = ["office_email_search_emails", {"query": "a → b {x}"}]
EVENTS = ["office_calendar_search_events", {"query": " "}]
RECORDING = {
    "tasks": {"email-000": "Delete the last email", "email-010": "Delete the last email from Bo"},
    "steps": {"tarvik": {"email-000": [[SEARCH, EVENTS], [SEARCH]], "email-010": [[EVENTS]]},
              "opencode": {"email-000": [[["execute", {"code": "return 1"}]]], "email-010": []}},
    "calls": {"tarvik": {"email-000": replay.digest(["a", "b"])}},
}


def request(task, done=0, tool="office_email_search_emails"):
    messages = [{"role": "system", "content": "You work in an office."},
                {"role": "user", "content": f"Today is Thursday.\n\n{replay.MARKER}\n\n{task}\n\nNo."}]
    for _ in range(done):
        messages += [{"role": "assistant", "tool_calls": [{}, {}]},
                     {"role": "tool", "content": "x"}, {"role": "tool", "content": "x"}]
    return {"messages": messages, "tools": [{"function": {"name": tool}}]}


class ReadTest(unittest.TestCase):
    def test_tarvik_log_with_two_calls_on_one_line(self):
        self.assertEqual(replay.read_steps("tarvik", TARVIK_LOG), [[SEARCH, EVENTS]])

    def test_opencode_log(self):
        self.assertEqual(replay.read_steps("opencode", OPENCODE_LOG),
                         [[["execute", {"code": "return await search({});"}]]])

    def test_a_request_without_a_call_in_the_middle_is_an_error(self):
        with self.assertRaises(ValueError):
            replay.read_steps("opencode", "> build · m\n" + OPENCODE_LOG)


class DecideTest(unittest.TestCase):
    def test_steps_in_order(self):
        office = mock_office.Replay(RECORDING)
        self.assertEqual(office.decide(request("Delete the last email")), [SEARCH, EVENTS])
        self.assertEqual(office.decide(request("Delete the last email", 1)), [SEARCH])
        self.assertEqual(office.decide(request("Delete the last email", 2)), [])

    def test_the_whole_task_must_match(self):
        office = mock_office.Replay(RECORDING)
        self.assertEqual(office.decide(request("Delete the last email from Bo")), [EVENTS])

    def test_each_agent_gets_its_own_steps(self):
        office = mock_office.Replay(RECORDING)
        self.assertEqual(office.decide(request("Delete the last email", tool="execute")),
                         [["execute", {"code": "return 1"}]])

    def test_a_request_without_a_task_gets_a_text(self):
        # For example, the probe of host_usage.py.
        probe = {"messages": [{"role": "user", "content": "hi"}]}
        self.assertEqual(mock_office.Replay(RECORDING).decide(probe), [])

    def test_an_unknown_task_is_an_error(self):
        with self.assertRaises(KeyError):
            mock_office.Replay(RECORDING).decide(request("Something else"))


class ServerTest(unittest.TestCase):
    def test_all_calls_of_a_step_are_sent_with_their_own_id(self):
        server = mock_office.make_server(0, RECORDING, delay=0, rate=0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        for stream in (False, True):
            body = request("Delete the last email") | {"stream": stream}
            url = f"http://127.0.0.1:{server.server_port}/v1/chat/completions"
            with urllib.request.urlopen(urllib.request.Request(url, json.dumps(body).encode()),
                                        timeout=5) as answer:
                raw = answer.read().decode()
            first = json.loads(raw.split("\n")[0].removeprefix("data: "))["choices"][0]
            calls = (first["delta"] if stream else first["message"])["tool_calls"]
            self.assertEqual([c["function"]["name"] for c in calls], [SEARCH[0], EVENTS[0]])
            self.assertEqual([c["index"] for c in calls], [0, 1])
            self.assertEqual(len({c["id"] for c in calls}), 2)


class CheckTest(unittest.TestCase):
    def check(self, calls):
        with tempfile.TemporaryDirectory() as tmp:
            for number, made in enumerate(calls):
                folder = Path(tmp, f"tarvik-{number}")
                folder.mkdir()
                (folder / "email-000.jsonl").write_text(
                    "".join(json.dumps({"call": c, "ok": True}) + "\n" for c in made))
            return replay.check(Path(tmp), RECORDING)

    def test_parallel_calls_may_arrive_in_any_order(self):
        self.assertEqual(self.check([["a", "b"], ["b", "a"]]), (2, []))

    def test_missing_and_repeated_calls_are_found(self):
        self.assertEqual(len(self.check([["a"], ["a", "b", "b"]])[1]), 2)


if __name__ == "__main__":
    unittest.main()
