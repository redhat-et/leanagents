"""Tests for run-density.sh and run-density-openshell.sh. Run: uv run scripts/test_run_density.py"""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent

# The list of containers. The agents have ended when it was read three times, and the
# first reading fails.
PODMAN = """#!/bin/bash
echo "$1" >>"$STUB/podman-calls"
case "$1 $2" in
"run -d")
  echo x >>"$STUB/started"
  echo "$*" >"$STUB/arguments"
  echo "$LLM_API_KEY" >"$STUB/key" ;;
"info --format") echo k8s-file ;;
"ps -aq") cat "$STUB/started" 2>/dev/null ;;
"ps -q")
  [[ -f $STUB/openshell-mode ]] && { cat "$STUB/started"; exit 0; }
  echo x >>"$STUB/readings"
  case $(($(wc -l <"$STUB/readings"))) in 1) exit 1 ;; 2) echo id ;; esac ;;
"logs "*) echo "logs after $(($(wc -l <"$STUB/readings"))) readings" >>"$STUB/collected" ;;
esac
exit 0
"""

# The same for sandboxes: a reading fails, then the sandbox works, then it has completed.
# After it is deleted, a reading fails, then it is still there, then it is gone.
OPENSHELL = """#!/bin/bash
case "$1 $2" in
"sandbox create") sleep "${CREATE_SECONDS:-0}"; echo id >>"$STUB/started" ;;
"sandbox delete") touch "$STUB/deleted"; : >"$STUB/readings" ;;
"sandbox list")
  [[ -f $STUB/started ]] || exit 0
  echo x >>"$STUB/readings"
  n=$(($(wc -l <"$STUB/readings")))
  ((n == 1)) && exit 1
  if [[ -f $STUB/deleted ]]; then
    if ((n == 2)); then echo "tarvik-0 x x Deleting"; else echo gone >"$STUB/gone"; fi
  elif ((n == 2)); then echo "tarvik-0 x x Ready"; else echo "tarvik-0 x x Completed"; fi ;;
esac
exit 0
"""

# macOS has no /proc/uptime.
CUT = """#!/bin/bash
[[ ${!#} == /proc/uptime ]] && exec date +%s
exec /usr/bin/cut "$@"
"""


def run(tmp: str, script: str, **extra: str) -> tuple[subprocess.CompletedProcess, Path]:
    """Run a script for one agent, with stand-ins for Podman and OpenShell."""
    kit, stub = Path(tmp, "kit"), Path(tmp, "bin")
    for name in ("scripts", "openshell", "agents", "contracts"):
        shutil.copytree(KIT / name, kit / name)
    shutil.copy(KIT / "prompt.md", kit)
    stub.mkdir()
    for name, text in (("podman", PODMAN), ("openshell", OPENSHELL), ("cut", CUT),
                       ("python3", "#!/bin/bash\n")):
        (stub / name).write_text(text)
        (stub / name).chmod(0o755)
    if "openshell" in script:
        (stub / "openshell-mode").touch()
    text = (kit / "scripts" / script).read_text()
    for seconds in ("30", "10", "5"):
        text = text.replace(f"sleep {seconds}\n", "sleep 0.1\n").replace(f"sleep {seconds};", "sleep 0.1;")
    (kit / "scripts" / script).write_text(text)
    env = os.environ | {"PATH": f"{stub}:{os.environ['PATH']}", "STUB": str(stub),
                        "LLM_BASE_URL": "http://model:8080/v1", "START_SECONDS": "1"} | extra
    result = subprocess.run(["/bin/bash", f"scripts/{script}", "tarvik", "1"], cwd=kit, env=env,
                            capture_output=True, text=True, check=False, timeout=60)
    return result, stub


class FailedListTest(unittest.TestCase):
    def test_podman(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, stub = run(tmp, "run-density.sh")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((stub / "collected").read_text(), "logs after 3 readings\n")

    def test_openshell(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, stub = run(tmp, "run-density-openshell.sh")
            self.assertEqual(result.returncode, 0, result.stderr)
            # One more reading for sandboxes.txt.
            self.assertEqual((stub / "collected").read_text(), "logs after 4 readings\n")
            self.assertTrue((stub / "gone").exists(), "the script ended before the sandbox was gone")


class ModelTest(unittest.TestCase):
    def test_the_default_is_the_mock_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, stub = run(tmp, "run-density.sh", LLM_API_KEY="secret", LLM_MODEL="big")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("-e LLM_MODEL=mock ", (stub / "arguments").read_text())
            self.assertEqual((stub / "key").read_text(), "mock\n")

    def test_a_real_model_gets_its_key_from_the_environment(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, stub = run(tmp, "run-density.sh", LLM_API_KEY="secret", MODEL="big")
            self.assertEqual(result.returncode, 0, result.stderr)
            arguments = (stub / "arguments").read_text()
            self.assertIn("-e LLM_MODEL=big ", arguments)
            self.assertIn("-e LLM_API_KEY ", arguments)
            self.assertNotIn("secret", arguments + result.stdout + result.stderr)
            self.assertEqual((stub / "key").read_text(), "secret\n")

    def test_the_agents_trust_the_certificate_of_the_mock_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, stub = run(tmp, "run-density.sh", CA_DIR="/ca")
            self.assertEqual(result.returncode, 0, result.stderr)
            arguments = (stub / "arguments").read_text()
            self.assertIn("-v /ca:/config/ca:ro,z -e SSL_CERT_FILE=/config/ca/bundle.pem ", arguments)

    def test_a_real_model_needs_a_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, stub = run(tmp, "run-density.sh", LLM_API_KEY="", MODEL="big")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("LLM_API_KEY", result.stderr)
            self.assertFalse((stub / "started").exists())


class LateStartTest(unittest.TestCase):
    def test_a_run_with_a_late_start_stops(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, stub = run(tmp, "run-density-openshell.sh", CREATE_SECONDS="3")
            self.assertEqual(result.returncode, 1)
            self.assertIn("in time", result.stderr)
            self.assertFalse((stub / "collected").exists())
            self.assertTrue((stub / "gone").exists(), "sandboxes remain")


if __name__ == "__main__":
    unittest.main()
