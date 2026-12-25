# Unfiltered issues replay fixture

This fixture replays the earlier unfiltered issues source round. `opportunity.json` is a discover-complete example for the current runner, including the lead catalog, `defect_inspection`, `recent_source_files` and `compared_readers`. `workload_oracle.py` checks issues-page IDs, UNKNOWN visibility, pagination, isolation and order, then opens a query-only diagnostic snapshot of the same ledger. A passing run records `unfiltered_ok` and `query_only_ok`.

It does not check History sample membership or order, and it does not check issues network diagnosis. Keep it as a replay fixture. Do not treat it as a sufficient oracle for a later issues-path optimization that can change History rows or network diagnosis.

Source timings from this fixture are not installed acceptance.
