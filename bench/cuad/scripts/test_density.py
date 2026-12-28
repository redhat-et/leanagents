"""Tests for density.py. Usage: uv run scripts/test_density.py"""

import json
import tempfile
import unittest
from pathlib import Path

import density

TOTAL = 1000


def pod(start, seconds, count=4, done=True):
    tasks = [{"id": f"{i:02}", "start": start + i * seconds, "end": start + (i + 1) * seconds,
              "cpu_usec": 1e6, "code": 0, "retries": 0} for i in range(count)]
    return {"tasks": tasks, "samples": [], "files": {}, "done": done, "info": {}}


def host(time, available=500, cpu=50.0):
    return {"time": time, "available_mib": available, "total_mib": TOTAL, "cpu_percent": cpu}


BASE = {f"{i:02}": 10.0 for i in range(4)}


class WindowTest(unittest.TestCase):
    def test_only_while_all_agents_work(self):
        self.assertEqual(density.window([pod(0, 10), pod(15, 10)]), (15, 40))

    def test_no_common_time(self):
        self.assertIsNone(density.window([pod(0, 10), pod(100, 10)]))
        self.assertIsNone(density.window([pod(0, 10), pod(0, 10, count=0)]))


class SlowdownTest(unittest.TestCase):
    def test_same_contract_alone_and_inside_the_window(self):
        base = BASE | {"01": 20.0}
        # Contract 00 of the first agent began before the window.
        self.assertEqual(density.slowdowns([pod(0, 10), pod(5, 10)], base, (5, 40)),
                         [0.5, 1.0, 1.0, 1.0, 0.5, 1.0])

    def test_a_task_that_the_baseline_does_not_have_is_named(self):
        with self.assertRaisesRegex(SystemExit, "02, 03"):
            density.slowdowns([pod(0, 10)], {"00": 10.0, "01": 10.0}, (0, 40))


class ExpectedTest(unittest.TestCase):
    """With spikes, a run is compared with the same mix of contracts on an empty server."""

    def expected(self, share):
        return density.expected({"00": 20.0, "01": 20.0}, {"00": 26.0, "01": 28.0}, share)

    def test_no_spikes(self):
        self.assertEqual(self.expected(0), (1.0, 1.0))

    def test_one_in_eight_changes_only_the_95th_percentile(self):
        # 87.5% have no spike, and 6.25% take 1.3 times as long. That is less than 95%.
        self.assertEqual(self.expected(0.125), (1.0, 1.4))

    def test_fewer_than_one_in_twenty(self):
        self.assertEqual(self.expected(0.02), (1.0, 1.0))


class VerdictTest(unittest.TestCase):
    def check(self, pods, samples, invalid=0):
        return density.evaluate(pods, BASE, samples, invalid)

    def test_pass(self):
        result, failures = self.check([pod(0, 10), pod(1, 10)], [host(t) for t in range(41)])
        self.assertEqual(failures, [])
        self.assertEqual(result["agents"], 2)
        self.assertEqual(result["cpu_percent"], 50)

    def test_slow_contracts(self):
        _, failures = self.check([pod(0, 13), pod(1, 13)], [host(5)])
        self.assertEqual(len(failures), 2)

    def test_slowdown_is_relative_to_the_expected_mix(self):
        result, failures = density.evaluate([pod(0, 13), pod(1, 13)], BASE, [host(5)], 0, (1.3, 1.3))
        self.assertEqual(failures, [])
        self.assertAlmostEqual(result["slowdown_median"], 1.0)

    def test_memory_reserve_only_counts_inside_the_window(self):
        pods = [pod(0, 10), pod(1, 10)]
        self.assertEqual(self.check(pods, [host(0, 50), host(5)])[1], [])
        self.assertEqual(len(self.check(pods, [host(5, 99)])[1]), 1)
        self.assertEqual(self.check(pods, [host(5, 100)])[1], [])

    def test_killed_agent_and_invalid_answer(self):
        self.assertEqual(len(self.check([pod(0, 10), pod(1, 10, done=False)], [host(5)])[1]), 1)
        self.assertEqual(len(self.check([pod(0, 10)], [host(5)], invalid=1)[1]), 1)

    def test_agents_that_never_worked_together_do_not_count(self):
        result, failures = self.check([pod(0, 10), pod(100, 10)], [host(5)])
        self.assertEqual(len(failures), 1)
        self.assertNotIn("slowdown_median", result)

    def test_no_host_samples_is_a_failure(self):
        self.assertEqual(len(self.check([pod(0, 10)], [])[1]), 1)


class OfficeTest(unittest.TestCase):
    """Office tasks leave no answer file, so the exit code of the agent counts."""

    def test_a_failed_and_a_missing_task_are_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            (run / "run.json").write_text(json.dumps({"agents": 1, "contracts": 3, "work": "office"}))
            (run / "0.log").write_text("@task,a,0,5,1000,0,0\n@task,b,5,9,1000,1,0\n@done,2\n")
            self.assertEqual(density.read_run(run)[1], 2)


if __name__ == "__main__":
    unittest.main()
