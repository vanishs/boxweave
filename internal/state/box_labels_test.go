package state

import (
	"context"
	"database/sql"
	"errors"
	"fmt"
	"reflect"
	"strings"
	"testing"
	"time"
)

// Fresh ordinary Schema 9 includes the exact label DDL.
func labelStoreFixture(t *testing.T) *Store {
	t.Helper()
	return newStore(t)
}

func labelFixtureBox(t *testing.T, s *Store, project string, n int) OwnedBox {
	t.Helper()
	id := fmt.Sprintf("10000000-0000-4000-8000-%012d", n)
	box := OwnedBox{UUID: id, Project: project, Name: fmt.Sprintf("label-box-%d", n), Incarnation: id, State: "OWNED"}
	if err := s.RegisterOwnedBox(context.Background(), box.UUID, box.Project, box.Name, box.Incarnation); err != nil {
		t.Fatal(err)
	}
	return box
}

func labelTx(t *testing.T, s *Store, f func(*sql.Tx) error) error {
	t.Helper()
	tx, err := s.db.Begin()
	if err != nil {
		t.Fatal(err)
	}
	defer tx.Rollback()
	if err := f(tx); err != nil {
		return err
	}
	return tx.Commit()
}

func TestBoxLabelsCanonicalSet(t *testing.T) {
	first := BoxLabel{"topic", "network"}
	second := BoxLabel{"topic", "gpu"}
	in := []BoxLabel{first, second}
	got, err := CanonicalBoxLabels(in)
	if err != nil || !reflect.DeepEqual(got, []BoxLabel{second, first}) || in[0] != first {
		t.Fatal(got, err, in)
	}
	for _, invalid := range [][]BoxLabel{
		{first, first}, {{"", "x"}}, {{"k", ""}}, {{"k", "a\x00b"}},
		{{"a\nb", "x"}}, {{"k", "\xff"}}, {{strings.Repeat("界", 22), "x"}},
		{{"k", strings.Repeat("界", 86)}}, make([]BoxLabel, MaxBoxLabels+1),
	} {
		if _, err := CanonicalBoxLabels(invalid); !errors.Is(err, ErrInvalid) {
			t.Fatal("invalid accepted", invalid, err)
		}
	}
	if labels, err := CanonicalBoxLabels(nil); err != nil || labels != nil {
		t.Fatal(labels, err)
	}
	if _, err := CanonicalBoxLabelPatch(BoxLabelPatch{Add: []BoxLabel{first}, Remove: []BoxLabel{first}}); !errors.Is(err, ErrInvalid) {
		t.Fatal(err)
	}
	if _, err := CanonicalBoxLabelPatch(BoxLabelPatch{}); !errors.Is(err, ErrInvalid) {
		t.Fatal(err)
	}
}

func TestBoxLabelsExactOwnerAndAtomicPatch(t *testing.T) {
	ctx := context.Background()
	s := labelStoreFixture(t)
	box := labelFixtureBox(t, s, "user-1001", 1)
	other := labelFixtureBox(t, s, "user-1002", 2)
	gpu := BoxLabel{"topic", "gpu"}
	network := BoxLabel{"topic", "network"}
	if err := labelTx(t, s, func(tx *sql.Tx) error {
		return insertInitialBoxLabelsTx(ctx, tx, box.UUID, []BoxLabel{network, gpu})
	}); err != nil {
		t.Fatal(err)
	}
	if err := labelTx(t, s, func(tx *sql.Tx) error {
		return applyBoxLabelPatchTx(ctx, tx, other, BoxLabelPatch{Add: []BoxLabel{gpu}})
	}); err != nil {
		t.Fatal(err)
	}
	check := func(want []BoxLabel) {
		t.Helper()
		got, err := readBoxLabels(ctx, s.db, box.Project, box.UUID, box.Incarnation)
		if err != nil || !reflect.DeepEqual(got, want) {
			t.Fatal(got, want, err)
		}
	}
	check([]BoxLabel{gpu, network})
	corrupt := box
	corrupt.Project = other.Project
	if err := labelTx(t, s, func(tx *sql.Tx) error {
		return applyBoxLabelPatchTx(ctx, tx, corrupt, BoxLabelPatch{Remove: []BoxLabel{gpu}})
	}); !errors.Is(err, ErrNotFound) {
		t.Fatal(err)
	}
	corrupt = box
	corrupt.Incarnation = other.Incarnation
	if _, err := readBoxLabels(ctx, s.db, corrupt.Project, corrupt.UUID, corrupt.Incarnation); !errors.Is(err, ErrNotFound) {
		t.Fatal(err)
	}
	upper := BoxLabel{"topic", "GPU"}
	if err := labelTx(t, s, func(tx *sql.Tx) error {
		return applyBoxLabelPatchTx(ctx, tx, box, BoxLabelPatch{Add: []BoxLabel{upper, network}, Remove: []BoxLabel{gpu, {"topic", "absent"}}})
	}); err != nil {
		t.Fatal(err)
	}
	check([]BoxLabel{upper, network})
	// Neither a capacity rejection nor a later failed statement can commit
	// half a patch.
	var extra []BoxLabel
	for i := 0; i < MaxBoxLabels; i++ {
		extra = append(extra, BoxLabel{"extra", fmt.Sprint(i)})
	}
	if err := labelTx(t, s, func(tx *sql.Tx) error {
		return applyBoxLabelPatchTx(ctx, tx, box, BoxLabelPatch{Add: extra, Remove: []BoxLabel{network}})
	}); !errors.Is(err, ErrInvalid) {
		t.Fatal(err)
	}
	check([]BoxLabel{upper, network})
	if err := labelTx(t, s, func(tx *sql.Tx) error {
		if err := applyBoxLabelPatchTx(ctx, tx, box, BoxLabelPatch{Remove: []BoxLabel{upper}}); err != nil {
			return err
		}
		return errors.New("synthetic later receipt failure")
	}); err == nil {
		t.Fatal("unexpected commit")
	}
	check([]BoxLabel{upper, network})
	if err := labelTx(t, s, func(tx *sql.Tx) error {
		if err := deleteBoxLabelsTx(ctx, tx, box); err != nil {
			return err
		}
		_, err := tx.Exec("UPDATE owned_boxes SET state='DELETED' WHERE uuid=?", box.UUID)
		return err
	}); err != nil {
		t.Fatal(err)
	}
	if _, err := readBoxLabels(ctx, s.db, box.Project, box.UUID, box.Incarnation); !errors.Is(err, ErrNotFound) {
		t.Fatal(err)
	}
	var count int
	if err := s.db.QueryRow("SELECT count(*) FROM box_labels WHERE box_uuid=?", box.UUID).Scan(&count); err != nil || count != 0 {
		t.Fatal(count, err)
	}
	if got, err := readBoxLabels(ctx, s.db, other.Project, other.UUID, other.Incarnation); err != nil || !reflect.DeepEqual(got, []BoxLabel{gpu}) {
		t.Fatal(got, err)
	}
}

func TestBoxLabelsFilterPredicatesBeforePagination(t *testing.T) {
	ctx := context.Background()
	s := labelStoreFixture(t)
	// Box 1 sorts first but is not a match; 2 and 3 match both; 4 foreign.
	a := labelFixtureBox(t, s, "user-1001", 1)
	b := labelFixtureBox(t, s, "user-1001", 2)
	c := labelFixtureBox(t, s, "user-1001", 3)
	d := labelFixtureBox(t, s, "user-1002", 4)
	for _, box := range []OwnedBox{a, b, c, d} {
		labels := []BoxLabel{{"topic", "gpu"}}
		if box != a {
			labels = append(labels, BoxLabel{"topic", "network"})
		}
		if err := labelTx(t, s, func(tx *sql.Tx) error { return insertInitialBoxLabelsTx(ctx, tx, box.UUID, labels) }); err != nil {
			t.Fatal(err)
		}
	}
	gpu, network := "gpu", "network"
	filters := []BoxLabelFilter{{Key: "topic", Value: &gpu}, {Key: "topic", Value: &network}}
	first, next, err := s.listOwnedBoxesLabelPage(ctx, a.Project, "", 1, "", filters)
	if err != nil || len(first) != 1 || first[0] != b || next != b.UUID {
		t.Fatal(first, next, err)
	}
	last, next, err := s.listOwnedBoxesLabelPage(ctx, a.Project, next, 1, "", filters)
	if err != nil || len(last) != 1 || last[0] != c || next != "" {
		t.Fatal(last, next, err)
	}
	only, _, err := s.listOwnedBoxesLabelPage(ctx, a.Project, "", 10, a.Name, []BoxLabelFilter{{Key: "topic"}})
	if err != nil || len(only) != 1 || only[0] != a {
		t.Fatal(only, err)
	}
	injection := "gpu' OR 1=1 --"
	none, _, err := s.listOwnedBoxesLabelPage(ctx, a.Project, "", 10, "", []BoxLabelFilter{{Key: "topic", Value: &injection}})
	if err != nil || len(none) != 0 {
		t.Fatal(none, err)
	}
	if _, _, err := s.listOwnedBoxesLabelPage(ctx, a.Project, "", 10, "", []BoxLabelFilter{{Key: "topic"}, {Key: "topic"}}); !errors.Is(err, ErrInvalid) {
		t.Fatal(err)
	}
}

func TestBoxLabelsExactDDLConstraints(t *testing.T) {
	s := labelStoreFixture(t)
	b := labelFixtureBox(t, s, "user-1001", 1)
	for _, q := range [][]any{{"missing", "topic", "gpu"}, {b.UUID, "", "gpu"}, {b.UUID, []byte("topic"), "gpu"}, {b.UUID, "topic", []byte("gpu")}, {b.UUID, "topic", strings.Repeat("x", 257)}} {
		if _, err := s.db.Exec("INSERT INTO box_labels VALUES(?,?,?)", q...); err == nil {
			t.Fatal("invalid SQL row accepted")
		}
	}
	if _, err := s.db.Exec("INSERT INTO box_labels VALUES(?,?,?)", b.UUID, "topic", "gpu"); err != nil {
		t.Fatal(err)
	}
	if _, err := s.db.Exec("INSERT INTO box_labels VALUES(?,?,?)", b.UUID, "topic", "gpu"); err == nil {
		t.Fatal("duplicate accepted")
	}
	if _, err := s.db.Exec("INSERT INTO box_labels VALUES(?,?,?)", b.UUID, "topic", "GPU"); err != nil {
		t.Fatal(err)
	}
	if err := s.validateExistingSchema(); err != nil {
		t.Fatal("current validator refused exact Schema 9", err)
	}
}

func TestBoxLabelsVerifiedTombstoneAtomic(t *testing.T) {
	ctx := context.Background()
	st := labelStoreFixture(t)
	box := labelFixtureBox(t, st, "user-1001", 1)
	other := labelFixtureBox(t, st, "user-1001", 2)
	seedLifecycleLabel(t, st, box)
	seedLifecycleLabel(t, st, other)
	wrong := box
	wrong.Name = other.Name
	if err := st.TombstoneOwnedBox(ctx, wrong); !errors.Is(err, ErrState) {
		t.Fatalf("wrong name accepted: %v", err)
	}
	requireLifecycleLabelCount(t, st, box, 1)
	if _, err := st.db.ExecContext(ctx, `CREATE TRIGGER label_tombstone_abort
		BEFORE UPDATE ON owned_boxes WHEN NEW.state='DELETED'
		BEGIN SELECT RAISE(ABORT, 'LABEL_TOMBSTONE_FAULT'); END`); err != nil {
		t.Fatal(err)
	}
	if err := st.TombstoneOwnedBox(ctx, box); err == nil {
		t.Fatal("faulted tombstone committed")
	}
	requireLifecycleLabelCount(t, st, box, 1)
	if _, err := st.db.ExecContext(ctx, "DROP TRIGGER label_tombstone_abort"); err != nil {
		t.Fatal(err)
	}
	if err := st.TombstoneOwnedBox(ctx, box); err != nil {
		t.Fatal(err)
	}
	requireLifecycleLabelCount(t, st, box, 0)
	requireLifecycleLabelCount(t, st, other, 1)
	if _, err := st.OwnedBox(ctx, box.Project, box.UUID); !errors.Is(err, ErrNotFound) {
		t.Fatal(err)
	}
}

func TestBoxLabelsMetadataAdmissionReplayAndRollback(t *testing.T) {
	ctx := context.Background()
	st := labelStoreFixture(t)
	box := labelFixtureBox(t, st, "user-1001", 1)
	other := labelFixtureBox(t, st, "user-1002", 2)
	_, token, err := st.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	a := Admission{Layer: box.Project, ActorID: token.ID, TokenID: token.ID,
		Key: "label-update-original-key-001", Action: "box_update", RequestID: "first",
		ResourceKey: "box:" + box.Name, BoxUUID: box.UUID, Incarnation: box.Incarnation}
	gpu, network := BoxLabel{"topic", "gpu"}, BoxLabel{"topic", "network"}
	patch := BoxLabelPatch{Add: []BoxLabel{network, gpu}}
	bad := a
	bad.Layer = other.Project
	if _, err := st.AdmitBoxLabelUpdate(ctx, bad, patch); !errors.Is(err, ErrNotFound) {
		t.Fatalf("foreign UUID accepted: %v", err)
	}
	bad = a
	bad.ResourceKey = "box:wrong-name"
	if _, err := st.AdmitBoxLabelUpdate(ctx, bad, patch); !errors.Is(err, ErrInvalid) {
		t.Fatalf("wrong name accepted: %v", err)
	}
	if _, err := st.db.ExecContext(ctx, `CREATE TRIGGER label_receipt_abort
		BEFORE INSERT ON operation_events WHEN NEW.safe_detail='BOX_LABEL_METADATA_COMMITTED'
		BEGIN SELECT RAISE(ABORT,'LABEL_RECEIPT_FAULT'); END`); err != nil {
		t.Fatal(err)
	}
	if _, err := st.AdmitBoxLabelUpdate(ctx, a, patch); err == nil {
		t.Fatal("receipt fault unexpectedly committed")
	}
	requireLifecycleLabelCount(t, st, box, 0)
	var count int
	if err := st.db.QueryRow("SELECT count(*) FROM operations WHERE action='box_update'").Scan(&count); err != nil || count != 0 {
		t.Fatal(count, err)
	}
	if _, err := st.db.ExecContext(ctx, "DROP TRIGGER label_receipt_abort"); err != nil {
		t.Fatal(err)
	}
	first, err := st.AdmitBoxLabelUpdate(ctx, a, patch)
	if err != nil || first.State != "SUCCEEDED" || first.NativeOperationID != "" || first.BoxUUID != box.UUID || first.Duplicate {
		t.Fatal(first, err)
	}
	if err := st.Claim(ctx, first.ID); !errors.Is(err, ErrState) {
		t.Fatalf("local metadata became dispatchable: %v", err)
	}
	requireLifecycleLabelCount(t, st, box, 2)
	intent, err := BoxLabelUpdateIntent(box.UUID, BoxLabelPatch{Add: []BoxLabel{gpu, network}})
	if err != nil {
		t.Fatal(err)
	}
	generic := a
	generic.Key, generic.SafeIntent = "label-native-misroute-key-001", intent
	if _, err := st.Admit(ctx, generic); !errors.Is(err, ErrInvalid) {
		t.Fatalf("generic admission made metadata dispatchable: %v", err)
	}
	replay := a
	replay.SafeIntent, replay.ResourceKey = intent, ""
	got, err := st.Replay(ctx, replay)
	if err != nil || !got.Duplicate || got.ID != first.ID || got.State != "SUCCEEDED" {
		t.Fatal(got, err)
	}
	second := a
	second.Key = "label-update-second-key-002"
	if _, err := st.AdmitBoxLabelUpdate(ctx, second, BoxLabelPatch{Remove: []BoxLabel{gpu}}); err != nil {
		t.Fatal(err)
	}
	got, err = st.AdmitBoxLabelUpdate(ctx, a, BoxLabelPatch{Add: []BoxLabel{gpu, network}})
	if err != nil || !got.Duplicate || got.ID != first.ID {
		t.Fatal(got, err)
	}
	requireLifecycleLabelCount(t, st, box, 1)
	if _, err := st.AdmitBoxLabelUpdate(ctx, a, BoxLabelPatch{Remove: []BoxLabel{network}}); !errors.Is(err, ErrConflict) {
		t.Fatalf("contradictory replay: %v", err)
	}
	if err := st.TombstoneOwnedBox(ctx, box); err != nil {
		t.Fatal(err)
	}
	got, err = st.AdmitBoxLabelUpdate(ctx, a, patch)
	if err != nil || !got.Duplicate || got.ID != first.ID {
		t.Fatalf("replay after deletion: %+v %v", got, err)
	}
	requireLifecycleLabelCount(t, st, box, 0)
	if err := st.RevokeToken(ctx, token.ID); err != nil {
		t.Fatal(err)
	}
	if _, err := st.AdmitBoxLabelUpdate(ctx, a, patch); !errors.Is(err, ErrRevoked) {
		t.Fatalf("revoked actor replay: %v", err)
	}
}

func TestBoxLabelsMetadataAdmissionRespectsUnknownClaim(t *testing.T) {
	ctx := context.Background()
	st := labelStoreFixture(t)
	box := labelFixtureBox(t, st, "user-1001", 1)
	_, token, err := st.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	a := Admission{Layer: box.Project, ActorID: token.ID, TokenID: token.ID,
		Key: "label-unknown-original-key-001", Action: "box_exec", RequestID: "first",
		ResourceKey: "box:" + box.Name, BoxUUID: box.UUID, Incarnation: box.Incarnation,
		SafeIntent: []byte("{}")}
	r, err := st.Admit(ctx, a)
	if err != nil {
		t.Fatal(err)
	}
	if err := st.Claim(ctx, r.ID); err != nil {
		t.Fatal(err)
	}
	if _, err := st.Recover(ctx); err != nil {
		t.Fatal(err)
	}
	a.Action, a.Key, a.SafeIntent = "box_update", "label-new-blocked-by-unknown-01", nil
	if _, err := st.AdmitBoxLabelUpdate(ctx, a, BoxLabelPatch{Add: []BoxLabel{{"topic", "gpu"}}}); !errors.Is(err, ErrResourceLocked) {
		t.Fatalf("metadata bypassed UNKNOWN original: %v", err)
	}
	requireLifecycleLabelCount(t, st, box, 0)
}

func TestBoxLabelsOriginalCreateIntentAndFailedResidue(t *testing.T) {
	ctx := context.Background()
	st := labelStoreFixture(t)
	_, token, err := st.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	a := Admission{Layer: "user-1001", ActorID: token.ID, TokenID: token.ID,
		Key: "label-create-original-key-001", Action: "box_create", RequestID: "create",
		ResourceKey: "box:alpha"}
	for _, invalid := range []string{
		`{"name":"alpha","labels":[]}`,
		`{"name":"alpha","labels":null}`,
		`{"name":"alpha","labels":[{"key":"topic","value":"gpu"},{"key":"topic","value":"gpu"}]}`,
		`{"name":"alpha","labels":[{"key":"topic","value":"network"},{"key":"topic","value":"gpu"}]}`,
		`{"name":"alpha","labels":[{"key":"","value":"gpu"}]}`,
	} {
		a.SafeIntent = []byte(invalid)
		if _, err := st.Admit(ctx, a); !errors.Is(err, ErrInvalid) {
			t.Fatalf("invalid labels admitted: %s: %v", invalid, err)
		}
	}
	a.SafeIntent = []byte(`{"name":"alpha","labels":[{"key":"topic","value":"gpu"}]}`)
	r, err := st.Admit(ctx, a)
	if err != nil {
		t.Fatal(err)
	}
	if err := st.Claim(ctx, r.ID); err != nil {
		t.Fatal(err)
	}
	if err := st.NativeAck(ctx, r.ID, "fixture-native-create"); err != nil {
		t.Fatal(err)
	}
	box := OwnedBox{UUID: "10000000-0000-4000-8000-000000000001", Project: a.Layer, Name: "alpha"}
	// Retained failed-start residue is not successful label publication.
	if err := st.RegisterCreatedBox(ctx, r.ID, box.Project, box.Name, box.UUID); err != nil {
		t.Fatal(err)
	}
	if err := st.VerifiedFailed(ctx, r.ID, "NATIVE_CREATE_START_FAILED"); err != nil {
		t.Fatal(err)
	}
	requireLifecycleLabelCount(t, st, box, 0)
	// A subsequent verified Create binds only its own admitted labels.
	a.Key, a.ResourceKey = "label-create-second-key-002", "box:beta"
	a.SafeIntent = []byte(`{"name":"beta","labels":[{"key":"topic","value":"network"}]}`)
	r, err = st.Admit(ctx, a)
	if err != nil {
		t.Fatal(err)
	}
	if err := st.Claim(ctx, r.ID); err != nil {
		t.Fatal(err)
	}
	if err := st.NativeAck(ctx, r.ID, "fixture-native-create-2"); err != nil {
		t.Fatal(err)
	}
	beta := OwnedBox{UUID: "10000000-0000-4000-8000-000000000002", Project: a.Layer, Name: "beta"}
	if err := st.FinalizeVerifiedCreate(ctx, r.ID, beta.Project, beta.Name, beta.UUID); err != nil {
		t.Fatal(err)
	}
	got, err := readBoxLabels(ctx, st.db, beta.Project, beta.UUID, beta.UUID)
	if err != nil || !reflect.DeepEqual(got, []BoxLabel{{"topic", "network"}}) {
		t.Fatal(got, err)
	}
	requireLifecycleLabelCount(t, st, box, 0)
	replay, err := st.Replay(ctx, a)
	if err != nil || !replay.Duplicate || replay.ID != r.ID {
		t.Fatal(replay, err)
	}
}

// Simulate an acknowledgement loss followed by controller restart. The
// caller gets the original receipt, never another application of its patch.
func TestBoxLabelsMetadataReceiptReopen(t *testing.T) {
	ctx := context.Background()
	st := labelStoreFixture(t)
	box := labelFixtureBox(t, st, "user-1001", 1)
	_, token, err := st.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	a := Admission{Layer: box.Project, ActorID: token.ID, TokenID: token.ID,
		Key: "label-reopen-original-key-001", Action: "box_update", RequestID: "first",
		ResourceKey: "box:" + box.Name, BoxUUID: box.UUID, Incarnation: box.Incarnation}
	pair := BoxLabel{"topic", "gpu"}
	patch := BoxLabelPatch{Add: []BoxLabel{pair}}
	original, err := st.AdmitBoxLabelUpdate(ctx, a, patch)
	if err != nil || original.State != "SUCCEEDED" {
		t.Fatal(original, err)
	}
	path := strings.TrimSuffix(st.ExecArchiveDir(), ".exec-archive")
	if err := st.Close(); err != nil {
		t.Fatal(err)
	}
	reopened, err := OpenExistingRecovery(path)
	if err != nil {
		t.Fatal(err)
	}
	defer reopened.Close()
	if n, err := reopened.Recover(ctx); err != nil || n != 0 {
		t.Fatal(n, err)
	}
	got, err := reopened.Get(ctx, original.ID)
	if err != nil || got.State != "SUCCEEDED" || got.NativeOperationID != "" {
		t.Fatal(got, err)
	}
	requireLifecycleLabelCount(t, reopened, box, 1)
	next := a
	next.Key = "label-reopen-remove-key-002"
	if _, err := reopened.AdmitBoxLabelUpdate(ctx, next, BoxLabelPatch{Remove: []BoxLabel{pair}}); err != nil {
		t.Fatal(err)
	}
	got, err = reopened.AdmitBoxLabelUpdate(ctx, a, patch)
	if err != nil || got.ID != original.ID || !got.Duplicate || got.State != "SUCCEEDED" {
		t.Fatal(got, err)
	}
	requireLifecycleLabelCount(t, reopened, box, 0)
}
