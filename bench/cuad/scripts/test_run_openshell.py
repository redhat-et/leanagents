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


class TimeoutTest(unittest.TestCase):
    def test_timeout_stops_the_launcher(self):
        with tempfile.TemporaryDirectory() as tmp:
            kit, stub = Path(tmp, "kit"), Path(tmp, "bin")
            for name in ("scripts", "openshell"):
                shutil.copytree(KIT / name, kit / name)
            stub.mkdir()
            for name, text in (
                ("openshell", OPENSHELL),
                ("oc", "#!/bin/bash\n"),
                ("uv", "#!/bin/bash\n"),
            ):
                (stub / name).write_text(text)
                (stub / name).chmod(0o755)
            env = os.environ | {
                "PATH": f"{stub}:{os.environ['PATH']}",
                "STUB": str(stub),
                "MAX_SECONDS": "2",
                "IMAGE": "image",
                "LLM_BASE_URL": "http://model:8080/v1",
                "LLM_MODEL": "model",
                "LLM_API_KEY": "test",
            }
            started = time.monotonic()
            result = subprocess.run(
                ["/bin/bash", "scripts/run-openshell.sh", "tarvik", "12"],
                cwd=kit,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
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
