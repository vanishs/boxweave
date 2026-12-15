package state

import (
	"context"
	"database/sql"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/vanishs/boxweave/internal/endpoint"
)

// This deliberately private adjacent edge is compiled only into the test
// binary. It is not a released format or an active production catalog entry.
const baselineProbeID = "test-only-schema-10-to-11-probe-v1"
const baselineProbeFingerprint = "ea86b208fb72f0f7292148c30bddf40ca1c3009f3baacf7a244c9a2504ed4767"
const baselineProbeDDL = "CREATE TABLE evolution_probe (box_uuid TEXT NOT NULL PRIMARY KEY REFERENCES owned_boxes(uuid), payload BLOB NOT NULL) WITHOUT ROWID"

func baselineProbeDefinition(version int) (schemaDefinition, error) {
	d, err := schemaDefinitionFor(10)
	if err != nil {
		return schemaDefinition{}, err
	}
	switch version {
	case 10:
		return d, nil
	case 11:
		d.version = 11
		d.ddl = append(d.ddl, baselineProbeDDL)
		if d.fingerprint() != baselineProbeFingerprint {
			return schemaDefinition{}, ErrDiagnosticInvalid
		}
		return d, nil
	default:
		return schemaDefinition{}, ErrInvalid
	}
}

func baselineProbePair() schemaMigrationPair {
	witness := func(ctx context.Context, tx *sql.Tx, version int) (string, error) {
		switch version {
		case 10:
			return migrationProjectedWitnessTx(ctx, tx, baselineProbeID, version, 10, nil)
		case 11:
			return migrationProjectedWitnessTx(ctx, tx, baselineProbeID, version, 10, []string{"evolution_probe"})
		default:
			return "", ErrInvalid
		}
	}
	return schemaMigrationPair{
		edge: schemaMigrationEdge{10, 11, baselineProbeID},
		up: schemaMigrationDirection{
			check: func(context.Context, *sql.Tx) error { return nil },
			change: func(ctx context.Context, tx *sql.Tx) error {
				_, err := tx.ExecContext(ctx, baselineProbeDDL)
				return err
			},
			witness: witness,
		},
		down: schemaMigrationDirection{
			check: func(ctx context.Context, tx *sql.Tx) error {
				var count int
				if err := tx.QueryRowContext(ctx, "SELECT count(*) FROM evolution_probe").Scan(&count); err != nil {
					return err
				}
				if count != 0 {
					return ErrResourceLocked
				}
				return nil
			},
			change: func(ctx context.Context, tx *sql.Tx) error {
				_, err := tx.ExecContext(ctx, "DROP TABLE evolution_probe")
				return err
			},
			witness: witness,
		},
	}
}

func TestEvolutionBaselineSyntheticAdjacentRoundTrip(t *testing.T) {
	ctx := context.Background()
	if SchemaVersion != 10 {
		t.Fatal("test edge is based on the frozen baseline 10, not the product's future current version")
	}
	d11, err := baselineProbeDefinition(11)
	if err != nil {
		t.Fatal(err)
	}
	if d11.fingerprint() != baselineProbeFingerprint {
		t.Fatal("synthetic target definition drift")
	}
	for _, v := range [][2]int{{10, 11}, {11, 10}, {11, 11}} {
		if route, err := ForwardSchemaRoute(v[0], v[1]); err == nil {
			t.Fatal("test-only route escaped into production registry", route)
		}
	}
	pair := baselineProbePair()
	pairs := []schemaMigrationPair{pair}
	up, err := planSchemaRoute(10, 11, []schemaMigrationEdge{pair.edge}, baselineProbeDefinition)
	if err != nil || len(up) != 1 || up[0].SourceFingerprint != endpointSchemaV10Fingerprint {
		t.Fatal(up, err)
	}
	down, err := planSchemaRoute(11, 10, []schemaMigrationEdge{pair.edge}, baselineProbeDefinition)
	if err != nil || len(down) != 1 || down[0].SourceFingerprint != up[0].TargetFingerprint ||
		down[0].TargetFingerprint != up[0].SourceFingerprint {
		t.Fatal(down, err)
	}

	s := newStore(t)
	box := labelFixtureBox(t, s, "user-1001", 301)
	raw, tok, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	admission := Admission{Layer: box.Project, ActorID: tok.ID, TokenID: tok.ID,
		Key: "baseline-probe-original-001", Action: "test", SafeIntent: []byte(`{"fixture":"baseline"}`),
		RequestID: "baseline", BoxUUID: box.UUID, Incarnation: box.Incarnation}
	original, err := s.AdmitScoped(ctx, admission)
	if err != nil {
		t.Fatal(err)
	}
	if err := s.CancelQueued(ctx, box.Project, original.ID); err != nil {
		t.Fatal(err)
	}
	// Populate a separate UNKNOWN original and claim using the current
	// baseline's normal state semantics. This tests SQL preservation only:
	// the installed host coordinator would independently need a valid
	// retained-original review/native proof, which this fixture does not supply.
	unknownBox := labelFixtureBox(t, s, box.Project, 303)
	unknownAdmission := Admission{Layer: box.Project, ActorID: tok.ID, TokenID: tok.ID,
		Key: "baseline-probe-unknown-003", Action: "box_stop", SafeIntent: []byte(`{"fixture":"unknown"}`),
		RequestID: "unknown", BoxUUID: unknownBox.UUID, Incarnation: unknownBox.Incarnation,
		ResourceKey: "box:" + unknownBox.UUID}
	unknown, err := s.AdmitScoped(ctx, unknownAdmission)
	if err != nil {
		t.Fatal(err)
	}
	if err := s.Claim(ctx, unknown.ID); err != nil {
		t.Fatal(err)
	}
	if err := s.Unknown(ctx, unknown.ID, "DISPATCHING", "NO_NATIVE_OPERATION_RECEIPT"); err != nil {
		t.Fatal(err)
	}
	var claims int
	if err := s.db.QueryRow("SELECT count(*) FROM operation_resource_claims WHERE operation_id=?", unknown.ID).Scan(&claims); err != nil || claims == 0 {
		t.Fatal("UNKNOWN claim not seeded", err)
	}
	var provenance int
	if err := s.db.QueryRow("SELECT count(*) FROM unknown_incidents WHERE operation_id=?", unknown.ID).Scan(&provenance); err != nil || provenance != 1 {
		t.Fatal("UNKNOWN provenance not seeded", err)
	}
	// Fixture-only revoked UNIX claim; the real v10 declaration, constraints
	// and typed value shape are exercised without claiming a native effect.
	id := strings.Repeat("a", 32)
	listener, err := endpoint.ManagedUnixListener(id)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := s.db.Exec(`INSERT INTO forward_claims
		(forward_id,project,box_uuid,incarnation,native_device,listen_type,listen_address,listen_port,listen_path,
		 connect_type,connect_address,connect_port,connect_path,state,operation_id)
		VALUES(?,?,?,?,?,'unix','',0,?,'unix','',0,'@fixture','REVOKED',?)`,
		id, box.Project, box.UUID, box.Incarnation, "fixture-device", listener.Path, original.ID); err != nil {
		t.Fatal(err)
	}
	witness := func(version int) string {
		t.Helper()
		var digest string
		if err := labelTx(t, s, func(tx *sql.Tx) error {
			var err error
			digest, err = pair.up.witness(ctx, tx, version)
			return err
		}); err != nil {
			t.Fatal(err)
		}
		return digest
	}
	apply := func(route []schemaMigrationStep, use []schemaMigrationPair) error {
		return labelTx(t, s, func(tx *sql.Tx) error {
			return applyVerifiedSchemaRouteTx(ctx, tx, route, baselineProbeDefinition, use)
		})
	}
	old := witness(10)
	// A valid-looking DDL transition that mutates a retained row must roll
	// back both the DDL and the row, not leave a partly converted ledger.
	corrupt := pair
	corrupt.up.change = func(ctx context.Context, tx *sql.Tx) error {
		if err := pair.up.change(ctx, tx); err != nil {
			return err
		}
		_, err := tx.ExecContext(ctx, "UPDATE owned_boxes SET name='unexpected' WHERE uuid=?", box.UUID)
		return err
	}
	if err := apply(up, []schemaMigrationPair{corrupt}); !errors.Is(err, ErrConflict) {
		t.Fatal("corrupted preservation accepted", err)
	}
	if err := s.validateExistingSchema(); err != nil || witness(10) != old {
		t.Fatal("failed migration did not roll back", err)
	}
	if err := apply(up, pairs); err != nil || witness(11) != old {
		t.Fatal("up failed", err)
	}
	if err := s.validateExistingSchema(); err == nil {
		t.Fatal("ordinary baseline schema reader accepted the synthetic future")
	}
	// Ordinary writers must refuse a future schema, not merely its startup.
	if _, err := s.AdmitScoped(ctx, Admission{Layer: box.Project, ActorID: tok.ID, TokenID: tok.ID,
		Key: "baseline-probe-newer-002", Action: "test", SafeIntent: []byte(`{"fixture":"newer"}`), RequestID: "newer"}); err == nil {
		t.Fatal("baseline writer accepted the synthetic future")
	}
	if witness(11) != old {
		t.Fatal("refused baseline writer changed future rows")
	}
	// A test-only B fixture adds a representable common row with the exact
	// frozen DDL, not by overriding the production Store's schema check.
	const addedBox = "10000000-0000-4000-8000-000000000302"
	if _, err := s.db.Exec("INSERT INTO owned_boxes(uuid,project,name,incarnation,state,created_at) VALUES(?,?,?,?,?,?)",
		addedBox, box.Project, "newer-fixture-box", addedBox, "OWNED", 123); err != nil {
		t.Fatal(err)
	}
	newDigest := witness(11)
	if newDigest == old {
		t.Fatal("representable new state was not witnessed")
	}
	// Nonrepresentable future data must refuse before DROP TABLE, keeping
	// the exact bytes, version, and the common ledger unchanged.
	if _, err := s.db.Exec("INSERT INTO evolution_probe VALUES(?,?)", box.UUID, []byte{0, 0xff, 1}); err != nil {
		t.Fatal(err)
	}
	if err := apply(down, pairs); !errors.Is(err, ErrResourceLocked) {
		t.Fatal("nonrepresentable downgrade accepted", err)
	}
	var payload []byte
	if err := s.db.QueryRow("SELECT payload FROM evolution_probe WHERE box_uuid=?", box.UUID).Scan(&payload); err != nil ||
		len(payload) != 3 || payload[0] != 0 || payload[1] != 0xff || payload[2] != 1 {
		t.Fatal("refusal changed future data", err)
	}
	if v, err := s.Schema(ctx); err != nil || v != 11 {
		t.Fatal("refusal changed version", v, err)
	}
	// The test fixture explicitly disposes of its own unrepresentable row.
	// Product downgrade never performs this deletion.
	if _, err := s.db.Exec("DELETE FROM evolution_probe WHERE box_uuid=?", box.UUID); err != nil || witness(11) != newDigest {
		t.Fatal("common state changed across refusal", err)
	}
	if err := apply(down, pairs); err != nil || witness(10) != newDigest {
		t.Fatal("down failed", err)
	}
	if err := s.validateExistingSchema(); err != nil {
		t.Fatal(err)
	}
	if got, err := s.VerifyToken(ctx, raw); err != nil || got.ID != tok.ID {
		t.Fatal("credential continuity lost", err)
	}
	if got, err := s.Replay(ctx, admission); err != nil || got.ID != original.ID || got.TrackingID != original.TrackingID || got.State != "CANCELLED" {
		t.Fatal("original continuity lost", err)
	}
	if got, err := s.OwnedBox(ctx, box.Project, addedBox); err != nil || got.UUID != addedBox || got.Name != "newer-fixture-box" {
		t.Fatal("representable future row lost", err)
	}

	if got, err := s.Replay(ctx, unknownAdmission); err != nil || got.ID != unknown.ID || got.State != "UNKNOWN" {
		t.Fatal("UNKNOWN original was altered", err)
	}
	var afterClaims, afterProvenance int
	if err := s.db.QueryRow("SELECT count(*) FROM operation_resource_claims WHERE operation_id=?", unknown.ID).Scan(&afterClaims); err != nil || afterClaims != claims {
		t.Fatal("UNKNOWN claim changed", err)
	}
	if err := s.db.QueryRow("SELECT count(*) FROM unknown_incidents WHERE operation_id=?", unknown.ID).Scan(&afterProvenance); err != nil || afterProvenance != provenance {
		t.Fatal("UNKNOWN provenance changed", err)
	}
	if claim, err := s.GetForward(ctx, box.Project, id); err != nil || claim.Endpoints.Listen != listener || claim.State != "REVOKED" {
		t.Fatal("v10 Unix endpoint claim continuity lost", err)
	}
}

// Exercise the very same existing-file writer, read-only capture, retained
// original seals and full logical witness used by the reviewed worker. No
// private test catalog is reachable from an installed/public entrypoint.
func TestEvolutionBaselineSealedExistingFileRoundTrip(t *testing.T) {
	ctx := t.Context()
	dir := t.TempDir()
	mustUnknownTest(t, os.Chmod(dir, 0700))
	path := filepath.Join(dir, "ledger.sqlite")
	s, err := Open(path)
	mustUnknownTest(t, err)
	t.Cleanup(func() { _ = s.Close() })
	s, box, token := n3ScopedOwnedFixtureWithStore(t, s)
	original := unknownPowerAdmission(box, token, "evolution-baseline-retained-original")
	r, err := s.AdmitScoped(ctx, original)
	mustUnknownTest(t, err)
	mustUnknownTest(t, s.Claim(ctx, r.ID))
	mustUnknownTest(t, s.Unknown(ctx, r.ID, "DISPATCHING", "NO_NATIVE_OPERATION_RECEIPT"))
	var seals []LocalOriginalSeal
	mustUnknownTest(t, labelTx(t, s, func(tx *sql.Tx) error {
		local, pending, e := readProjectRepairCandidatesTx(ctx, tx, box.Project, "")
		if e != nil {
			return e
		}
		if len(local) != 1 || pending != "" {
			t.Fatal("fixture has wrong retained set")
		}
		seals = append(seals, LocalOriginalSeal{local[0].Original.Target.ID, local[0].Original.Digest})
		return nil
	}))
	mustUnknownTest(t, s.Close())
	inode, err := os.Stat(path)
	mustUnknownTest(t, err)
	c := schemaMigrationCatalog{baselineProbeDefinition, []schemaMigrationPair{baselineProbePair()}}
	up, err := c.route(10, 11)
	mustUnknownTest(t, err)
	down, err := c.route(11, 10)
	mustUnknownTest(t, err)
	digest := func(step ForwardSchemaStep, version int, retained ...LocalOriginalSeal) (string, error) {
		snap, e := c.openSnapshot(ctx, path, version)
		if e != nil {
			return "", e
		}
		defer snap.Close()
		return c.snapshotDigest(ctx, snap, step, version, retained...)
	}
	mustDigest := func(step ForwardSchemaStep, version int) string {
		t.Helper()
		value, e := digest(step, version, seals...)
		mustUnknownTest(t, e)
		if !scopedPeerSHA(value) {
			t.Fatal("invalid witness")
		}
		return value
	}
	assertInode := func() {
		t.Helper()
		after, e := os.Stat(path)
		mustUnknownTest(t, e)
		if !os.SameFile(inode, after) {
			t.Fatal("ledger replaced")
		}
	}
	apply := func(step ForwardSchemaStep, digest string, retained ...LocalOriginalSeal) error {
		return c.applyExisting(ctx, path, os.Geteuid(), step, digest, retained...)
	}
	sealed := mustDigest(up[0], 10)
	if _, err := digest(up[0], 10); err == nil {
		t.Fatal("unreviewed original accepted")
	}
	forged := []LocalOriginalSeal{{seals[0].ID, strings.Repeat("f", 64)}}
	if _, err := digest(up[0], 10, forged...); err == nil {
		t.Fatal("forged original accepted")
	}
	if err := apply(up[0], sealed); err == nil {
		t.Fatal("writer accepted unreviewed original")
	}
	if err := apply(up[0], sealed, forged...); err == nil {
		t.Fatal("writer accepted forged original")
	}
	if err := apply(up[0], strings.Repeat("e", 64), seals...); !errors.Is(err, ErrConflict) {
		t.Fatal("writer accepted wrong witness", err)
	}
	changed := up[0]
	changed.TargetFingerprint = strings.Repeat("b", 64)
	if err := apply(changed, sealed, seals...); !errors.Is(err, ErrInvalid) {
		t.Fatal("writer accepted forged route", err)
	}
	if err := applyForwardSchemaMigrationExisting(ctx, path, os.Geteuid(), up[0], sealed, seals...); !errors.Is(err, ErrInvalid) {
		t.Fatal("production writer accepted test catalog route", err)
	}
	if mustDigest(up[0], 10) != sealed {
		t.Fatal("refusal changed common state")
	}
	// Force a wrong common-row transform in the same writer. It reaches the
	// transaction, then fails the preservation witness; the real rollback
	// must preserve both the original DDL and its sealed rows.
	corrupt := baselineProbePair()
	change := corrupt.up.change
	corrupt.up.change = func(ctx context.Context, tx *sql.Tx) error {
		if err := change(ctx, tx); err != nil {
			return err
		}
		_, err := tx.ExecContext(ctx, "UPDATE owned_boxes SET name='unexpected' WHERE uuid=?", box.UUID)
		return err
	}
	badCatalog := schemaMigrationCatalog{baselineProbeDefinition, []schemaMigrationPair{corrupt}}
	if err := badCatalog.applyExisting(ctx, path, os.Geteuid(), up[0], sealed, seals...); !errors.Is(err, ErrConflict) {
		t.Fatal("writer preserved neither DDL nor rows", err)
	}
	assertInode()
	if mustDigest(up[0], 10) != sealed {
		t.Fatal("writer rollback lost original")
	}
	mustUnknownTest(t, apply(up[0], sealed, seals...))
	assertInode()
	// Explicitly exercise the closed semantic scope: synthetic 11's
	// UNKNOWN contract is usable only in its exact validated transaction.
	proof, err := c.openSnapshot(ctx, path, 11)
	mustUnknownTest(t, err)
	tx, err := proof.store.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	mustUnknownTest(t, err)
	d11, err := c.definition(11)
	mustUnknownTest(t, err)
	mustUnknownTest(t, validateMigrationSchemaTx(ctx, tx, d11))
	scoped := withMigrationSchemaEndpoint(ctx, tx, d11)
	if typed, err := unknownSchemaAvailable(scoped, tx); err != nil || !typed {
		t.Fatal("exact scope rejected", err)
	}
	if _, err := unknownSchemaAvailable(ctx, tx); err == nil {
		t.Fatal("ordinary semantic check accepted future")
	}
	mustUnknownTest(t, tx.Rollback())
	next, err := proof.store.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
	mustUnknownTest(t, err)
	if _, err := unknownSchemaAvailable(scoped, next); err == nil {
		t.Fatal("scope escaped original transaction")
	}
	mustUnknownTest(t, next.Rollback())
	mustUnknownTest(t, proof.Close())
	if mustDigest(up[0], 11) != sealed {
		t.Fatal("migration lost seal")
	}
	// Simulate retry after a commit whose acknowledgement is unavailable:
	// the exact target witness must prove the original, without dispatching DDL again.
	mustUnknownTest(t, apply(up[0], sealed, seals...))
	if _, err := OpenForwardSchemaSnapshot(ctx, path, 11); err == nil {
		t.Fatal("public snapshot accepted synthetic future")
	}
	if bad, err := Open(path); err == nil {
		bad.Close()
		t.Fatal("ordinary opener accepted synthetic future")
	}
	if mustDigest(up[0], 11) != sealed {
		t.Fatal("repeat/refusal changed state")
	}
	raw := func(fn func(*sql.DB)) {
		t.Helper()
		db, e := sql.Open("sqlite3", "file:"+path+"?mode=rw&_foreign_keys=on")
		mustUnknownTest(t, e)
		defer db.Close()
		fn(db)
	}
	const added = "10000000-0000-4000-8000-000000000399"
	raw(func(db *sql.DB) {
		_, e := db.Exec("INSERT INTO owned_boxes(uuid,project,name,incarnation,state,created_at) VALUES(?,?,?,?,?,?)", added, box.Project, "newer-common", added, "OWNED", 123)
		mustUnknownTest(t, e)
	})
	reverse := mustDigest(down[0], 11)
	if reverse == sealed {
		t.Fatal("new common row absent from seal")
	}
	if err := apply(down[0], sealed, seals...); !errors.Is(err, ErrConflict) {
		t.Fatal("stale seal accepted", err)
	}
	raw(func(db *sql.DB) {
		_, e := db.Exec("INSERT INTO evolution_probe VALUES(?,?)", box.UUID, []byte{0, 0xff})
		mustUnknownTest(t, e)
	})
	if _, err := digest(down[0], 11, seals...); err == nil {
		t.Fatal("unrepresentable future sealed")
	}
	if err := apply(down[0], reverse, seals...); err == nil {
		t.Fatal("unrepresentable future discarded")
	}
	assertInode()
	raw(func(db *sql.DB) {
		var payload []byte
		var v int
		mustUnknownTest(t, db.QueryRow("SELECT payload FROM evolution_probe WHERE box_uuid=?", box.UUID).Scan(&payload))
		mustUnknownTest(t, db.QueryRow("SELECT version FROM schema_version").Scan(&v))
		if string(payload) != string([]byte{0, 0xff}) || v != 11 {
			t.Fatal("refusal changed future data")
		}
		// Only the fixture, never the migration, removes its own incompatible row.
		_, e := db.Exec("DELETE FROM evolution_probe WHERE box_uuid=?", box.UUID)
		mustUnknownTest(t, e)
	})
	if mustDigest(down[0], 11) != reverse {
		t.Fatal("refusals changed common state")
	}
	mustUnknownTest(t, apply(down[0], reverse, seals...))
	mustUnknownTest(t, apply(down[0], reverse, seals...))
	assertInode()
	if mustDigest(down[0], 10) != reverse {
		t.Fatal("reverse lost seal")
	}
	back, err := Open(path)
	mustUnknownTest(t, err)
	defer back.Close()
	if got, err := back.OwnedBox(ctx, box.Project, added); err != nil || got.Name != "newer-common" {
		t.Fatal("representable newer row lost", err)
	}
	if got, err := back.Replay(ctx, original); err != nil || got.ID != r.ID || got.State != "UNKNOWN" {
		t.Fatal("retained original changed", err)
	}
	nav, err := back.ReadRecoveryNavigation(ctx, box.Project, r.ID)
	mustUnknownTest(t, err)
	if nav.ClaimProtection != "RETAINED" || nav.UnknownIncident == nil || nav.UnknownIncident.Source == "LEGACY_UNSPECIFIED" {
		t.Fatal("typed retained protection lost")
	}
	original.Key += "-new"
	if _, err := back.AdmitScoped(ctx, original); err == nil {
		t.Fatal("retained claim released")
	}
}
