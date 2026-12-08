"""Regression coverage for offline graph reconciliation."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from ume.snapshot_diff import SnapshotError, compare_snapshots, main


class SnapshotDiffTests(unittest.TestCase):
    def test_reordering_is_not_drift(self):
        before = {"nodes": {"a": {"x": 1, "y": 2}, "b": {}},
                  "edges": [["a", "b", "r", {}], ["b", "a", "r", {}]]}
        after = {"edges": list(reversed(before["edges"])),
                 "nodes": {"b": {}, "a": {"y": 2, "x": 1}}}
        self.assertTrue(compare_snapshots(before, after)["identical"])

    def test_changes_and_privacy(self):
        before = {"nodes": {"a": {"secret": "old"}, "b": {}, "c": {}},
                  "edges": [["a", "b", "r", {}], ["b", "c", "r", {}]]}
        after = {"nodes": {"a": {"secret": "new"}, "b": {}, "d": {}},
                 "edges": [["a", "b", "r", {"weight": 2}], ["d", "b", "r", {}]]}
        report = compare_snapshots(before, after)
        for kind in ("nodes", "edges"):
            for key in ("added", "removed", "changed"):
                self.assertEqual(report[kind][key], 1)
            self.assertNotIn("identifiers", report[kind])
        self.assertNotIn("secret", json.dumps(report))
        detailed = compare_snapshots(before, after, details=True)
        self.assertEqual(detailed["nodes"]["identifiers"]["removed"], ["c"])
        self.assertEqual(detailed["edges"]["identifiers"]["changed"], [("a", "b", "r")])
        self.assertNotIn("secret", json.dumps(detailed))

    def test_direction_and_json_types_matter(self):
        before = {"nodes": {"a": {"x": True}, "b": {}}, "edges": [["a", "b", "r", {}]]}
        after = {"nodes": {"a": {"x": 1}, "b": {}}, "edges": [["b", "a", "r", {}]]}
        report = compare_snapshots(before, after)
        self.assertEqual(report["nodes"]["changed"], 1)
        self.assertEqual(report["edges"]["added"], 1)
        self.assertEqual(report["edges"]["removed"], 1)

    def test_rejects_invalid_topology_and_duplicate_edges(self):
        empty = {"nodes": {}, "edges": []}
        with self.assertRaises(SnapshotError):
            compare_snapshots(empty, {"nodes": {}, "edges": [["a", "b", "r", {}]]})
        edge = ["a", "a", "r", {}]
        with self.assertRaises(SnapshotError):
            compare_snapshots(empty, {"nodes": {"a": {}}, "edges": [edge, edge]})
        with self.assertRaises(ValueError):
            compare_snapshots(empty, {"nodes": {"a": {"x": float("nan")}}, "edges": []})

    def test_cli_exit_codes_and_duplicate_keys(self):
        with tempfile.TemporaryDirectory() as temp:
            before, after = Path(temp) / "before.json", Path(temp) / "after.json"
            before.write_text('{"nodes": {}, "edges": []}', encoding="utf-8")
            after.write_text('{"nodes": {"a": {}}, "edges": []}', encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main([str(before), str(before), "--fail-on-change"]), 0)
                self.assertEqual(main([str(before), str(after)]), 0)
                self.assertEqual(main([str(before), str(after), "--fail-on-change"]), 1)
                after.write_text('{"nodes": {}, "nodes": {}, "edges": []}', encoding="utf-8")
                self.assertEqual(main([str(before), str(after)]), 2)
                self.assertEqual(main([str(before), str(after) + ".missing"]), 2)
