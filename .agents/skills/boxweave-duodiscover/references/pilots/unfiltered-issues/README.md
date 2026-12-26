# Unfiltered issues replay fixture

This fixture replays the earlier unfiltered issues source round. `opportunity.json` is a discover-complete example for the current runner, including the lead catalog, `defect_inspection`, `recent_source_files` and `compared_readers`. `workload_oracle.py` checks issues-page IDs, UNKNOWN visibility, pagination, isolation and order, checks that the History sample still contains the FAILED row, inserts a PINNED `network_bindings` row with no matching OWNED box, asserts `NETWORK_ORPHAN_BINDING`, then opens a query-only diagnostic snapshot of the same ledger. A passing run records `unfiltered_ok`, `query_only_ok`, `history_ok` and `network_ok`.

The History check proves the FAILED sample row is still present. The network check inserts that orphan binding and requires the issues diagnosis. Keep it as a replay fixture. Source timings from this fixture are not installed acceptance.
