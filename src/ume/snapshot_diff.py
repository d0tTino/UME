"""Offline, deterministic reconciliation of UME graph snapshots."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Hashable, Mapping, TypeVar

K = TypeVar("K", bound=Hashable)
Edge = tuple[str, str, str]


class SnapshotError(ValueError):
    """A snapshot does not conform to the graph dump contract."""


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise SnapshotError("duplicate JSON object key")
        result[key] = value
    return result


def load_snapshot(path: Path) -> Any:
    """Reject ambiguous JSON before any comparison takes place."""
    with path.open(encoding="utf-8") as handle:
        return json.load(handle, object_pairs_hook=_unique_object)


def _index(snapshot: Any) -> tuple[dict[str, str], dict[Edge, str]]:
    if not isinstance(snapshot, dict) or set(snapshot) != {"nodes", "edges"}:
        raise SnapshotError("expected an object with nodes and edges")
    nodes, edges = snapshot["nodes"], snapshot["edges"]
    if not isinstance(nodes, dict) or not isinstance(edges, list):
        raise SnapshotError("nodes must be an object and edges must be an array")
    node_index: dict[str, str] = {}
    for key, attrs in nodes.items():
        if not isinstance(key, str) or not isinstance(attrs, dict):
            raise SnapshotError("invalid node identifier or attributes")
        node_index[key] = _canonical(attrs)
    edge_index: dict[Edge, str] = {}
    for row in edges:
        if not isinstance(row, (list, tuple)) or len(row) != 4:
            raise SnapshotError("edge must contain source, target, label, attributes")
        source, target, label, attrs = row
        if not all(isinstance(item, str) for item in (source, target, label)):
            raise SnapshotError("edge identifiers must be strings")
        if not isinstance(attrs, dict):
            raise SnapshotError("edge attributes must be an object")
        if source not in node_index or target not in node_index:
            raise SnapshotError("edge references a missing node")
        key = (source, target, label)
        if key in edge_index:
            raise SnapshotError("duplicate directed edge identity")
        edge_index[key] = _canonical(attrs)
    return node_index, edge_index


def _delta(before: Mapping[K, str], after: Mapping[K, str], details: bool) -> dict[str, Any]:
    added = after.keys() - before.keys()
    removed = before.keys() - after.keys()
    common = before.keys() & after.keys()
    changed = {key for key in common if before[key] != after[key]}
    report: dict[str, Any] = {
        "before": len(before),
        "after": len(after),
        "added": len(added),
        "removed": len(removed),
        "changed": len(changed),
        "unchanged": len(common) - len(changed),
    }
    if details:
        report["identifiers"] = {
            name: sorted(items, key=str)
            for name, items in (("added", added), ("removed", removed), ("changed", changed))
        }
    return report


def compare_snapshots(before: Any, after: Any, *, details: bool = False) -> dict[str, Any]:
    """Compare directed, labeled graph state without exposing attribute values."""
    old_nodes, old_edges = _index(before)
    new_nodes, new_edges = _index(after)
    nodes = _delta(old_nodes, new_nodes, details)
    edges = _delta(old_edges, new_edges, details)
    identical = not any(
        report[key] for report in (nodes, edges) for key in ("added", "removed", "changed")
    )
    return {"version": 1, "identical": identical, "nodes": nodes, "edges": edges}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--details", action="store_true", help="Include changed identifiers (may be sensitive)")
    parser.add_argument("--fail-on-change", action="store_true", help="Exit 1 when snapshots differ")
    args = parser.parse_args(argv)
    try:
        report = compare_snapshots(load_snapshot(args.before), load_snapshot(args.after), details=args.details)
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        # Avoid echoing filenames, identifiers or attribute data in error logs.
        print(f"snapshot comparison failed ({type(exc).__name__})", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2, sort_keys=True))
    return int(args.fail_on_change and not report["identical"])


if __name__ == "__main__":
    raise SystemExit(main())
