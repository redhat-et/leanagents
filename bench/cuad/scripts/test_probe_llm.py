"""Tests for probe_llm.py. Usage: uv run scripts/test_probe_llm.py"""

import json
import unittest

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


if __name__ == "__main__":
    unittest.main()
