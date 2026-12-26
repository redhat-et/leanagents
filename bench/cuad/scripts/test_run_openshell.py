"""Tests for run-openshell.sh. Run: uv run scripts/test_run_openshell.py"""

import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent

# Creating a sandbox takes long here, and the sandbox is listed at once.
OPENSHELL = """#!/bin/bash
case "$1 $2" in
"sandbox create")
  echo "$4 x x Provisioning" >>"$STUB/list"
  sleep 20
  echo "$4" >>"$STUB/created" ;;
"sandbox list") cat "$STUB/list" 2>/dev/null ;;
esac
exit 0
"""

# The connection to the gateway is lost during the first creation, after sandbox 0
# exists but before sandbox 1 does. Listing fails once too. Sandboxes end at once.
OUTAGE = """#!/bin/bash
case "$1 $2" in
"sandbox create")
  if [[ ! -f $STUB/tried-$4 ]]; then
    touch "$STUB/tried-$4"
    [[ $4 == *-0 ]] && echo "$4 x x Error" >>"$STUB/list"
    exit 1
  fi
  echo "$4 x x Error" >>"$STUB/list" ;;
"sandbox get") grep -q "^$3 " "$STUB/list" && echo "  Phase: Ready" ;;
"sandbox list")
  if [[ ! -f $STUB/listed ]]; then touch "$STUB/listed"; exit 1; fi
  cat "$STUB/list" 2>/dev/null ;;
esac
"""

# The Pod of sandbox 0 fails during its first start. OpenShell still shows the sandbox as
# Provisioning, and the creation waits until somebody deletes it. Deleting takes a moment.
STUCK = """#!/bin/bash
case "$1 $2" in
"sandbox create")
  if [[ $4 == *-0 && ! -f $STUB/tried ]]; then
    touch "$STUB/tried"
    echo "$4 x x Provisioning" >"$STUB/list"
    echo "default--$4 Failed <none>" >"$STUB/pods"
    while [[ ! -f $STUB/deleted ]]; do sleep 0.2; done
    exit 1
  fi
  echo "$4 x x Error" >>"$STUB/list"
  echo "$4" >>"$STUB/created" ;;
"sandbox get")
  [[ -f $STUB/list ]] && grep -q "^$3 " "$STUB/list" || exit 1
  if [[ -f $STUB/deleted && ! -f $STUB/gone ]]; then
    echo "  Phase: Deleting"
    touch "$STUB/gone"
    : >"$STUB/list"
  else
    echo "  Phase: Provisioning"
  fi ;;
"sandbox delete")
  [[ -f $STUB/deleted ]] || rm "$STUB/pods"
  touch "$STUB/deleted" ;;
"sandbox list") cat "$STUB/list" 2>/dev/null ;;
esac
exit 0
"""
STUCK_OC = """#!/bin/bash
case "$1 $2" in
"get pods") cat "$STUB/pods" 2>/dev/null ;;
"logs -n") echo "Seccomp filter synchronization failed" ;;
esac
exit 0
"""


def run(tmp: str, openshell: str, agents: int, seconds: int, oc: str = "#!/bin/bash\n") -> tuple[subprocess.CompletedProcess, Path, Path]:
    """Run the script with stand-ins for the programs that need a cluster."""
    kit, stub = Path(tmp, "kit"), Path(tmp, "bin")
    for name in ("scripts", "openshell"):
        shutil.copytree(KIT / name, kit / name)
    stub.mkdir()
    for name, text in (("openshell", openshell), ("oc", oc), ("uv", "#!/bin/bash\n")):
        (stub / name).write_text(text)
        (stub / name).chmod(0o755)
    env = os.environ | {
        "PATH": f"{stub}:{os.environ['PATH']}",
        "STUB": str(stub),
        "MAX_SECONDS": str(seconds),
        "RETRY_SECONDS": "1",
        "IMAGE": "image",
        "LLM_BASE_URL": "http://model:8080/v1",
        "LLM_MODEL": "model",
        "LLM_API_KEY": "test",
    }
    result = subprocess.run(["/bin/bash", "scripts/run-openshell.sh", "tarvik", str(agents)],
                            cwd=kit, env=env, capture_output=True, text=True, check=False)
    return result, kit, stub


class OutageTest(unittest.TestCase):
    def test_lost_connection_to_the_gateway(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, kit, stub = run(tmp, OUTAGE, 3, 30)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(list(kit.glob("results/*/create-failed.txt")), [])
            self.assertEqual(list(kit.glob("results/*/remaining.txt")), [])
            names = [line.split()[0][-1] for line in (stub / "list").read_text().splitlines()]
            self.assertEqual(sorted(names), ["0", "1", "2"], "each sandbox is created once")


class StuckTest(unittest.TestCase):
    def test_a_sandbox_with_a_failed_pod_is_created_again(self):
        with tempfile.TemporaryDirectory() as tmp:
            result, kit, stub = run(tmp, STUCK, 1, 40, STUCK_OC)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(list(kit.glob("results/*/remaining.txt")), [], "the run got stuck")
            self.assertEqual(len((stub / "created").read_text().split()), 1)
            self.assertIn("-0", next(kit.glob("results/*/stuck.txt")).read_text())
            log = next(kit.glob("results/*/state/stuck-0.txt")).read_text()
            self.assertIn("Seccomp", log)


class TimeoutTest(unittest.TestCase):
    def test_timeout_stops_the_launcher(self):
        with tempfile.TemporaryDirectory() as tmp:
            started = time.monotonic()
            result, kit, stub = run(tmp, OPENSHELL, 12, 2)
            took = time.monotonic() - started
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertLess(took, 15, "the script waited for the launcher")
            # Wait until a surviving creation would have ended.
            time.sleep(max(0, 22 - took))
            self.assertFalse((stub / "created").exists(), "a creation continued")
            # Ten were in progress, and all are reported.
            remaining = next(kit.glob("results/*/remaining.txt")).read_text()
            self.assertEqual(len(remaining.split()), 10)


if __name__ == "__main__":
    unittest.main()
