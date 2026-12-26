"""Tests for capacity.py. Usage: uv run scripts/test_capacity.py"""

import unittest

import capacity


class RequestTest(unittest.TestCase):
    def test_one_pod_by_default(self):
        self.assertEqual(capacity.parse_agent("tarvik=32Mi,10m"),
                         ("tarvik", {"memory": 32 * 2**20, "cpu": 0.01, "pods": 1}))

    def test_pods_per_agent(self):
        self.assertEqual(capacity.parse_agent("tarvik=64Mi,20m,2")[1]["pods"], 2)


if __name__ == "__main__":
    unittest.main()
