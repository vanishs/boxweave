# Schema evolution examples (development only)

The supported product schema is 8. No demonstration migration is registered
in an ordinary binary or installer. The examples are not release artifacts.

- `internal/state/migration_v8_v9_test.go` contains the paired Up/Down
  definition and reusable additive-edge helper; `schema_v9_test.go` preserves
  the exact historical 8/9 declarations and fingerprint.
- `migration_v9_v10_test.go` adds the synthetic 9/10 edge;
  `schema_migration_pair_test.go` verifies
  multi-edge atomicity, nonempty-table refusal, witness mismatch and round trips.
- The `*.go.demo` files here preserve the installed-writer/read-only and
  independently pinned published-binary fixtures. They compile only in the
  temporary demo tree, not in an ordinary Go package.

Run the regular SQLite source tests with:

```sh
go test ./internal/state -run 'TestSchemaMigration|TestBoxLabelSchemaMigration' -count=1
python3 scripts/test_schema_evolution_demo.py
```

To rehearse the compiled demo on a Linux amd64 development machine with the
pinned Go toolchain and CGO, use a clean exact checkout and a fresh private
output directory outside it. Build the normal candidate with the existing
CI build helper (or the same flags for a source-only build), then run
`python3 scripts/schema_evolution_demo.py "$HEAD" "$DEMO_DIR" "$NORMAL_BINARY"`.
The demo builder archives the exact commit, promotes only the two example Go
files into a temporary source copy, selects their compiled schema and lineage,
and regenerates a private wrapper. Anchor drift fails closed. The original
checkout is not modified. Its ordinary v8 candidate must refuse the demo's
fresh v9 ledger without writing it. An optional
`BOXWEAVE_TEST_PUBLISHED_BINARIES` directory supplies the independently pinned
1.0.0 and 1.3.2 release binaries for additional existing-file tests; the Go
fixture verifies their SHA256 and build identities and never fetches them.

The separate `demo-v9` job of [installed schema evolution CI](../../.github/workflows/v1-schema-evolution-installed.yml)
builds the private candidates (RC.91/RC.92), installs actual released 1.3.2
on a new guarded hosted VM, verifies the exact route, cuts the real coordinator
at its durable MIGRATING phase and resumes the same original. It then checks
authenticated MCP continuity, guest contents, replay, native PID, ledger inode
and SQLite version, followed by a demo v9-to-v9 upgrade. Other lanes use the
unmodified ordinary v8 candidate. No demo binaries or wrapper are published.

## Adding a future real pair

Freeze exact source/target DDL, index and fingerprints; add a named adjacent
pair with separate checks, transforms and typed preservation witnesses; test
both directions with representative nonempty rows, storage classes, sequence
state and any nonrepresentable data. Register only a reviewed production edge
when a release actually changes schema. Verify route endpoints and full-route
transaction rollback, then rework the isolated installed fixture to exercise
the exact candidate and Resume. Never add a generic runtime SQL entry point.
A private reverse existing-file test is not support for installed-product
downgrade; native/files/older binaries and their authority require a separate
coordinator design.
