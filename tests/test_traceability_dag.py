"""Unit tests for Gate A traceability_dag.json Kahn cycle & sync checker."""

from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

import check_traceability_dag as checker  # noqa: E402


class TestTraceabilityDag(unittest.TestCase):
    def setUp(self) -> None:
        self.dag_path = REPO_ROOT / "traceability_dag.json"
        self.req_path = REPO_ROOT / "docs" / "要件定義" / "main.md"
        self.data = json.loads(self.dag_path.read_text(encoding="utf-8"))
        self.expected_nodes, md_errors = checker.parse_requirements_md(self.req_path)
        self.assertEqual(md_errors, [])

    def test_production_dag_passes_with_52_nodes_and_zero_cycles(self) -> None:
        res = checker.validate_dag_data(self.data, expected_nodes=self.expected_nodes)
        self.assertTrue(res.ok, msg="\n".join(res.errors))
        self.assertEqual(res.node_count, 52)
        req_count = sum(1 for n in self.data["nodes"] if n["node_kind"] == "REQ")
        cal_count = sum(1 for n in self.data["nodes"] if n["node_kind"] == "CAL")
        self.assertEqual(req_count, 49)
        self.assertEqual(cal_count, 3)

    def test_two_node_cycle_fails(self) -> None:
        mutated = copy.deepcopy(self.data)
        for node in mutated["nodes"]:
            if node["id"] == "REQ-DAT-004":
                node["depends_on"].append("REQ-OPS-002")
                break
        res = checker.validate_dag_data(mutated, expected_nodes=None)
        self.assertFalse(res.ok)
        self.assertTrue(any("Cycle detected" in e for e in res.errors))

    def test_three_node_cycle_fails(self) -> None:
        synthetic = {
            "schema_version": "1.0",
            "nodes": [
                {
                    "id": "REQ-AAA-001",
                    "node_kind": "REQ",
                    "req_type": "FR",
                    "priority": "Must",
                    "stage": "stage_1",
                    "depends_on": ["REQ-AAA-003"],
                },
                {
                    "id": "REQ-AAA-002",
                    "node_kind": "REQ",
                    "req_type": "FR",
                    "priority": "Must",
                    "stage": "stage_1",
                    "depends_on": ["REQ-AAA-001"],
                },
                {
                    "id": "REQ-AAA-003",
                    "node_kind": "REQ",
                    "req_type": "FR",
                    "priority": "Must",
                    "stage": "stage_1",
                    "depends_on": ["REQ-AAA-002"],
                },
            ],
        }
        res = checker.validate_dag_data(synthetic, expected_nodes=None)
        self.assertFalse(res.ok)
        self.assertTrue(any("Cycle detected" in e for e in res.errors))

    def test_self_loop_fails(self) -> None:
        mutated = copy.deepcopy(self.data)
        mutated["nodes"][0]["depends_on"].append(mutated["nodes"][0]["id"])
        res = checker.validate_dag_data(mutated, expected_nodes=None)
        self.assertFalse(res.ok)
        self.assertTrue(any("Self-loop" in e for e in res.errors))

    def test_unknown_dependency_fails(self) -> None:
        mutated = copy.deepcopy(self.data)
        mutated["nodes"][0]["depends_on"].append("REQ-ZZZ-999")
        res = checker.validate_dag_data(mutated, expected_nodes=None)
        self.assertFalse(res.ok)
        self.assertTrue(any("unknown node" in e for e in res.errors))

    def test_md_drift_fails(self) -> None:
        mutated = copy.deepcopy(self.data)
        for node in mutated["nodes"]:
            if node["id"] == "REQ-SCP-003":
                node["depends_on"].append("REQ-DOM-001")
                break
        res = checker.validate_dag_data(mutated, expected_nodes=self.expected_nodes)
        self.assertFalse(res.ok)
        self.assertTrue(any("Dependency drift" in e for e in res.errors))

    def test_duplicate_depends_on_and_node_id_fail(self) -> None:
        mutated = copy.deepcopy(self.data)
        mutated["nodes"][0]["depends_on"].append(mutated["nodes"][0]["depends_on"][0])
        res = checker.validate_dag_data(mutated, expected_nodes=None)
        self.assertFalse(res.ok)
        self.assertTrue(any("duplicate entries" in e for e in res.errors))

        mutated2 = copy.deepcopy(self.data)
        mutated2["nodes"].append(copy.deepcopy(mutated2["nodes"][0]))
        res2 = checker.validate_dag_data(mutated2, expected_nodes=None)
        self.assertFalse(res2.ok)
        self.assertTrue(any("Duplicate node id" in e for e in res2.errors))

    def test_cal_unknown_target_req_fails(self) -> None:
        mutated = copy.deepcopy(self.data)
        for node in mutated["nodes"]:
            if node["id"] == "CAL-001":
                node["target_reqs"].append("REQ-ZZZ-999")
                break
        res = checker.validate_dag_data(mutated, expected_nodes=None)
        self.assertFalse(res.ok)
        self.assertTrue(
            any("target_reqs references unknown REQ" in e for e in res.errors)
        )

    def test_malformed_md_dependency_token_fails_closed(self) -> None:
        md_text = self.req_path.read_text(encoding="utf-8")
        corrupted = md_text.replace(
            "| `REQ-DOM-002` | FR | Must | both | `REQ-DOM-001` |",
            "| `REQ-DOM-002` | FR | Must | both | `REQ-DOM-001`, REQ-BAD-99 |",
            1,
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_md = Path(tmpdir) / "要件定義.md"
            tmp_md.write_text(corrupted, encoding="utf-8")
            _, errors = checker.parse_requirements_md(tmp_md)
        self.assertTrue(any("malformed ID token" in e for e in errors))

    def test_empty_nodes_fails(self) -> None:
        res = checker.validate_dag_data({"schema_version": "1.0", "nodes": []})
        self.assertFalse(res.ok)


if __name__ == "__main__":
    unittest.main()
