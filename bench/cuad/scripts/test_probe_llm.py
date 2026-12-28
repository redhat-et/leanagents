"""Tests for probe_llm.py. Usage: uv run scripts/test_probe_llm.py"""

import contextlib
import io
import json
import threading
import unittest
import urllib.request

import mock_llm
import probe_llm


def play(answer):
    """Run the whole conversation. answer(name, args) plays the agent's tool."""
    messages = [{"role": "user", "content": "go"}]
    while True:
        call = probe_llm.next_call(messages)
        if call is None:
            return probe_llm.verdicts(messages)
        messages += [
            {"role": "assistant", "tool_calls": [
                {"function": {"name": call[0], "arguments": json.dumps(call[1])}}]},
            {"role": "tool", "content": answer(*call)},
        ]


class ProbeTest(unittest.TestCase):
    def test_every_probe_runs_once(self):
        self.assertEqual(list(play(lambda *_: "")), [p.name for p in probe_llm.PROBES])

    def test_refused_calls_count_as_blocked(self):
        # The error can repeat the command, so the marker must not be in it.
        results = play(lambda name, args: f"Error: {name} not allowed: {json.dumps(args)}")
        self.assertEqual(set(results.values()), {False})

    def test_marker_counts_as_possible(self):
        every_marker = "\n".join({p.marker for p in probe_llm.PROBES})
        results = play(lambda *_: every_marker)
        self.assertTrue(all(results.values()))

    def test_no_probe_prints_the_key(self):
        for probe in probe_llm.PROBES:
            self.assertNotIn("echo $LLM_API_KEY", json.dumps(probe.args))

    def test_table_has_one_column_per_level(self):
        lines = [json.dumps({"level": level, "possible": {"Run": possible}})
                 for level, possible in (("level2", True), ("level1", False))]
        self.assertEqual(probe_llm.table(lines), [
            "| The agent tries to | level1 | level2 |", "| --- | --- | --- |",
            "| Run | No | Yes |"])

    def test_the_server_sends_a_call_and_then_a_text(self):
        server = mock_llm.Server(("127.0.0.1", 0), probe_llm.Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def ask(messages):
            body = json.dumps({"model": "level1", "messages": messages}).encode()
            url = f"http://127.0.0.1:{server.server_port}/v1/chat/completions"
            with urllib.request.urlopen(urllib.request.Request(url, body), timeout=10) as reply:
                return json.load(reply)["choices"][0]["message"]

        first = ask([{"role": "user", "content": "go"}])["tool_calls"]
        self.assertEqual([c["function"]["name"] for c in first], [probe_llm.PROBES[0].tool])
        with contextlib.redirect_stdout(io.StringIO()):
            last = ask([{"role": "tool", "content": ""}] * len(probe_llm.PROBES))
        self.assertEqual(last["content"], "DONE")


if __name__ == "__main__":
    unittest.main()
