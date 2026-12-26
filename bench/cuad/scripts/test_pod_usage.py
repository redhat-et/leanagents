"""Tests for pod_usage.py. Usage: uv run scripts/test_pod_usage.py"""

import unittest

import pod_usage


def row(time, pod, memory, cpu, namespace="openshell"):
    return {"time": time, "namespace": namespace, "pod": pod, "containers_mib": memory,
            "pod_mib": memory + 1, "cpu_seconds": cpu}


class GroupTest(unittest.TestCase):
    def test_parts(self):
        for namespace, pod, part in (
                ("openshell", "default--t1200-3", "agent"),
                ("lean-bench", "tarvik-10-1226-1200-3-abcde", "agent"),
                ("openshell", "os-supervisor-7eef0fe7", "supervisor"),
                ("openshell", "openshell-supervisor-cnh9g", "supervisor"),
                ("openshell", "openshell-0", "gateway"),
                ("agent-sandbox-system", "agent-sandbox-controller-84f", "controller"),
                ("openshell", "mock-llm-7b55", None)):
            self.assertEqual(pod_usage.part_of(namespace, pod), part)


class SummaryTest(unittest.TestCase):
    def test_memory_and_cpu_per_pod(self):
        rows = [row(0, "os-supervisor-a", 10, 1.0), row(10, "os-supervisor-a", 30, 2.0),
                row(0, "os-supervisor-b", 20, 5.0), row(10, "os-supervisor-b", 20, 5.0)]
        summary = pod_usage.summarize(rows)["supervisor"]
        self.assertEqual(summary["pods"], 2)
        self.assertEqual(summary["mean_mib"], 20)
        self.assertEqual(summary["peak_mib"], 30)
        # One core second in ten seconds for one Pod, nothing for the other.
        self.assertAlmostEqual(summary["cpu_m"], 50)


if __name__ == "__main__":
    unittest.main()
