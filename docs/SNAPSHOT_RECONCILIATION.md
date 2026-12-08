# Offline graph reconciliation

UME can reconstruct graph snapshots using its ledger replay command. The new
offline comparator checks whether two such reconstructions actually agree,
including attribute changes that node and edge counts alone cannot detect.

## Policy drift workflow

Use a fixed ledger and the same inclusive end offset for both exports. Run
these commands from a configured development checkout. Substitute your actual
ledger offset for 100.

```sh
python ume_cli.py ledger-replay --end-offset 100 --replay-mode strict_historical > historical.json
python ume_cli.py ledger-replay --end-offset 100 --replay-mode current_policy > current.json
python -m ume.snapshot_diff historical.json current.json --fail-on-change
```

The comparator itself uses only the Python standard library. It never connects
to a broker, opens a graph database, or changes either input file. It compares
the existing graph dump format: a mapping of node IDs to attributes and an
array of directed edge tuples (source, target, label, attributes). JSON object
key order and edge array order are irrelevant; nested array order, JSON types,
edge direction, labels and attribute values are significant.

The versioned JSON report gives before/after counts and added, removed,
changed and unchanged counts for nodes and edges. Changes to attributes are
reported without exposing attribute values. Pass `--details` only when
authorized to see changed identifiers; IDs and edge labels may themselves
contain sensitive information. Protect the original exports as sensitive data.

Exit codes:
- 0: comparison completed (or equivalent when using --fail-on-change)
- 1: differences detected with --fail-on-change
- 2: invalid or unreadable input

Invalid topology, duplicate JSON keys, duplicate directed edge identities,
and non-finite numeric values are rejected, rather than silently normalized.

## Limits

This compares final graph state, not ledger identity, replay completeness,
historical policy correctness, or the causes of drift. Equal results do not
establish that every original event was processed. Use the same fixed ledger,
cutoff, schema bundle and controlled policy configuration for repeatable audits.
The comparison keeps both snapshots in memory and is intended for local
diagnostics and regression gates, not unbounded graph exports.

Regression tests: `pytest tests/test_snapshot_diff.py`.
