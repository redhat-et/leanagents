"""Tests for host_usage.py. Usage: uv run scripts/test_host_usage.py"""

import unittest

import host_usage


class ParseTest(unittest.TestCase):
    def test_memory(self):
        text = "MemTotal:  2048 kB\nMemFree: 10 kB\nMemAvailable:  1024 kB\n"
        self.assertEqual(host_usage.memory(text), (2.0, 1.0))

    def test_cpu_counts_iowait_as_idle_and_steal_as_busy(self):
        # user nice system idle iowait irq softirq steal guest guest_nice
        before = host_usage.cpu_times("cpu  0 0 0 0 0 0 0 0 0 0\ncpu0 1 1\n")
        after = host_usage.cpu_times("cpu  10 0 10 60 10 0 0 10 5 0\n")
        self.assertEqual(host_usage.busy_percent(before, after), 30.0)


if __name__ == "__main__":
    unittest.main()
