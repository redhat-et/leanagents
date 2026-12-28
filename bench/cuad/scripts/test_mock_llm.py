"""Tests for mock_llm.py. Usage: uv run scripts/test_mock_llm.py"""

import json
import re
import ssl
import subprocess
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

import mock_llm


def tool(name, *params):
    return {"type": "function", "function": {
        "name": name, "parameters": {"properties": {p: {"type": "string"} for p in params}}}}


TARVIK = [tool("exec", "command"), tool("read_file", "path"), tool("write_file", "path", "content")]
OPENCODE = [tool("bash", "command", "description"), tool("read", "filePath"),
            tool("write", "filePath", "content")]
PROMPT = {"role": "user", "content": "Read /w/contracts/09.txt and write /w/out/09.json"}


def play(tools, spike, result="the contract"):
    """Run the whole conversation and return the names of the called tools, and the calls."""
    messages, calls = [PROMPT], []
    for _ in range(10):
        text, call = mock_llm.decide({"messages": messages, "tools": tools}, spike)
        if text:
            return [name for name, _ in calls], calls
        calls.append(call)
        messages += [
            {"role": "assistant", "tool_calls": [
                {"function": {"name": call[0], "arguments": json.dumps(call[1])}}]},
            {"role": "tool", "content": result}]
    raise AssertionError("the conversation did not end")


class Https(unittest.TestCase):
    def test_it_answers_over_https(self):
        with tempfile.TemporaryDirectory() as tmp:
            cert, key = f"{tmp}/cert.pem", f"{tmp}/key.pem"
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                            "-subj", "/CN=mock", "-addext", "subjectAltName=IP:127.0.0.1",
                            "-keyout", key, "-out", cert], check=True, capture_output=True)
            server = mock_llm.Server(("127.0.0.1", 0), mock_llm.Handler)
            server.use_https(cert, key)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            with urllib.request.urlopen(f"https://127.0.0.1:{server.server_port}/v1/models", timeout=5,
                                        context=ssl.create_default_context(cafile=cert)) as answer:
                self.assertEqual(json.load(answer)["object"], "list")


class Spike(unittest.TestCase):
    def test_no_spike_by_default(self):
        messages = [PROMPT, {"role": "tool", "content": "the contract"}]
        _, call = mock_llm.decide({"messages": messages, "tools": TARVIK})
        self.assertEqual(call[0], "write_file")

    def test_spike_runs_once_between_reading_and_writing(self):
        self.assertEqual(play(TARVIK, True)[0], ["read_file", "exec", "write_file"])
        self.assertEqual(play(OPENCODE, True)[0], ["read", "bash", "write"])

    def test_both_agents_run_the_same_command(self):
        commands = {play(t, True)[1][1][1]["command"] for t in (TARVIK, OPENCODE)}
        self.assertEqual(commands, {mock_llm.SPIKE})

    def test_a_description_is_sent_only_if_the_tool_has_one(self):
        self.assertNotIn("description", play(TARVIK, True)[1][1][1])
        self.assertIn("description", play(OPENCODE, True)[1][1][1])

    def test_an_agent_without_a_shell_gets_no_spike(self):
        self.assertEqual(play(TARVIK[1:], True)[0], ["read_file", "write_file"])

    def test_the_openshell_policy_allows_the_spike(self):
        # Without this, the command fails, the agent continues, and no spike happens.
        policy = (Path(__file__).parent.parent / "openshell/policy.yaml").read_text()
        allowed = re.findall(r"/dev/\w+", policy)
        for device in re.findall(r"/dev/\w+", mock_llm.SPIKE):
            self.assertIn(device, allowed)


if __name__ == "__main__":
    unittest.main()
