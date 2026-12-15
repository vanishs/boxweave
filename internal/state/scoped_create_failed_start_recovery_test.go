package state

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"strings"
	"testing"

	"github.com/vanishs/boxweave/internal/peerscope"
)

// Synthetic Root/native proofs only. All ownership, audit, rollback,
// admission and retirement transitions here run against real SQLite.
func TestScopedCreateFailedStartRecoveryLifecycle(t *testing.T) {
	ctx := context.Background()
	s, orig, in, pin := p1CreateFixture(t, true)
	if e := s.Unknown(ctx, orig.ID, "VERIFYING", "VERIFY_CREATE_START_TERMINAL_FAILURE"); e != nil {
		t.Fatal(e)
	}
	req, target := a4Request(t, s, orig.ID)
	tx, e := s.db.BeginTx(ctx, nil)
	if e != nil {
		t.Fatal(e)
	}
	original, e := readScopedCreateOriginalTxPhase(ctx, tx, orig.ID, in.Project, in.Bridge, "UNKNOWN")
	tx.Rollback()
	if e != nil {
		t.Fatal(e)
	}
	final := pin
	final.ACL, e = peerscope.ACLName(in.Project, in.Bridge, p1UUID)
	if e != nil {
		t.Fatal(e)
	}
	p := p1CompletedProof(t, target, "CREATE", final, ScopedLifecycleOriginalSHA256(original))
	p.Reason, p.ScopedLifecycle.StartFailed = ScopedCreateStartFailedReason, true
	for _, change := range []func(*RecoveryProof){
		func(x *RecoveryProof) { x.ScopedLifecycle.StartFailed = false },
		func(x *RecoveryProof) { x.Reason = "SCOPED_LIFECYCLE_COMPLETED_NO_REPLAY" },
		func(x *RecoveryProof) { x.ScopedLifecycle.Record.Start = false },
		func(x *RecoveryProof) { x.ScopedLifecycle.Record.Status = "ACL_VERIFIED" },
		func(x *RecoveryProof) { x.ScopedLifecycle.Record.Project = "user-1002" },
		func(x *RecoveryProof) { x.ScopedLifecycle.Record.UUID = "foreign" },
		func(x *RecoveryProof) { x.ScopedLifecycle.OriginalSHA256 = strings.Repeat("e", 64) },
		func(x *RecoveryProof) { x.CreateBinding.IPv4 = "10.243.18.12" },
	} {
		bad := p
		change(&bad)
		if _, e := s.CommitScopedRecovery(ctx, req, target, bad); e == nil {
			t.Fatal("inconsistent failed-start proof accepted")
		}
		p1AssertOriginal(t, s, orig.ID, "UNKNOWN", target.NativeID)
	}
	if e = s.CheckScopedLifecycleRecovery(ctx, target, p); e != nil {
		t.Fatal(e)
	}
	if _, e = s.CommitAutomaticRecovery(ctx, target, p); e == nil {
		t.Fatal("automatic failed-start ownership accepted")
	}
	// Fail the linked recovery audit after the original ownership writes.
	if _, e = s.db.Exec("CREATE TRIGGER fail_start_recover_abort BEFORE INSERT ON recovery_audit WHEN NEW.decision='RECOVERY_SETTLED' BEGIN SELECT RAISE(ABORT,'test fault'); END"); e != nil {
		t.Fatal(e)
	}
	if _, e = s.CommitScopedRecovery(ctx, req, target, p); e == nil {
		t.Fatal("settlement did not roll back")
	}
	p1AssertOriginal(t, s, orig.ID, "UNKNOWN", target.NativeID)
	if _, e = s.OwnedBox(ctx, in.Project, p1UUID); !errors.Is(e, ErrNotFound) {
		t.Fatal("ownership survived rolled back recovery", e)
	}
	if _, e = s.db.Exec("DROP TRIGGER fail_start_recover_abort"); e != nil {
		t.Fatal(e)
	}
	rec, e := s.CommitScopedRecovery(ctx, req, target, p)
	if e != nil || rec.Disposition != "SETTLED" || rec.Reason != ScopedCreateStartFailedReason ||
		rec.Receipt.State != "SUCCEEDED" || rec.Receipt.BoxUUID != p1UUID || rec.Receipt.NativeOperationID != "" {
		t.Fatal(rec, e)
	}
	got, e := s.Get(ctx, orig.ID)
	if e != nil || got.State != "FAILED" || got.ErrorClass != ScopedCreateStartFailedClass ||
		got.BoxUUID != p1UUID || got.NativeOperationID != target.NativeID {
		t.Fatal("original was not retained as a failed Create", got, e)
	}
	incident, e := s.ReadUnknownIncident(ctx, in.Project, orig.ID)
	if e != nil || !ConfirmedScopedCreateStartFailure(incident) {
		t.Fatal("lost original incident", incident, e)
	}
	replay, e := s.ReplayRecovery(ctx, req)
	if e != nil || replay.Receipt.ID != rec.Receipt.ID || !replay.Receipt.Duplicate {
		t.Fatal("lost exact recovery replay", replay, e)
	}
	nav, e := s.ReadRecoveryNavigation(ctx, in.Project, orig.ID)
	if e != nil || nav.OriginalState != "FAILED" || nav.Disposition != "RECOVERY_SETTLED" {
		t.Fatal("incorrect failed-start navigation", nav, e)
	}
	checkLive := func(want bool) {
		t.Helper()
		ledger, e := s.ReadNativeNetworkLedger(ctx, in.Project)
		if e != nil || len(ledger.Boxes) != 1 || ledger.Boxes[0].OriginalState != "FAILED" ||
			ledger.Boxes[0].VerifiedCreateOwnership() != want || ledger.Boxes[0].FenceCount != 2 ||
			ledger.Unsettled != 0 {
			t.Fatal("incorrect recovered inventory", ledger, e)
		}
		pin, status, e := readLifecycleRecoveryPin(ctx, s.db, RecoveryTarget{Layer: in.Project, UUID: p1UUID, Incarnation: p1UUID, Resource: "box:" + in.Name})
		if e != nil || want && (pin != final || status != "PINNED") || !want && status != "CONFLICT" {
			t.Fatal("incorrect lifecycle pin", pin, status, e)
		}
	}
	checkLive(true)
	if _, e = s.db.Exec("UPDATE operation_events SET safe_detail='DAMAGED' WHERE operation_id=? AND safe_detail=?", rec.Receipt.ID, "SETTLED:"+ScopedCreateStartFailedReason); e != nil {
		t.Fatal(e)
	}
	checkLive(false)
	if _, e = s.db.Exec("UPDATE operation_events SET safe_detail=? WHERE operation_id=? AND safe_detail='DAMAGED'", "SETTLED:"+ScopedCreateStartFailedReason, rec.Receipt.ID); e != nil {
		t.Fatal(e)
	}
	checkLive(true)
	var marker string
	if e = s.db.QueryRow("SELECT safe_detail FROM operation_events WHERE operation_id=? AND safe_detail LIKE 'UNKNOWN_PROVENANCE_V1:%'", orig.ID).Scan(&marker); e != nil {
		t.Fatal(e)
	}
	if _, e = s.db.Exec("UPDATE operation_events SET safe_detail='UNKNOWN_PROVENANCE_V1:damaged' WHERE operation_id=? AND safe_detail=?", orig.ID, marker); e != nil {
		t.Fatal(e)
	}
	if _, e = s.ReadNativeNetworkLedger(ctx, in.Project); e == nil {
		t.Fatal("damaged UNKNOWN provenance accepted")
	}
	if _, e = s.db.Exec("UPDATE operation_events SET safe_detail=? WHERE operation_id=? AND safe_detail='UNKNOWN_PROVENANCE_V1:damaged'", marker, orig.ID); e != nil {
		t.Fatal(e)
	}
	checkLive(true)
	// Normal Delete can consume the verified, failed-start Create lineage.
	a := b5DeleteAdmission(t, s, p1UUID, in.Name)
	a.Layer = in.Project
	a.SafeIntent, _ = json.Marshal(struct {
		BoxID string `json:"box_id"`
	}{p1UUID})
	parent := a4AdmitMode(t, s, a, true)
	if e = s.Claim(ctx, parent.ID); e != nil {
		t.Fatal(e)
	}
	if e = s.AuthorizeCascadeFinal(ctx, parent.ID); e != nil {
		t.Fatal(e)
	}
	if e = s.NativeAck(ctx, parent.ID, "fixture-native-delete"); e != nil {
		t.Fatal(e)
	}
	if e = s.Unknown(ctx, parent.ID, "VERIFYING", "FINAL_COMMIT_LOST"); e != nil {
		t.Fatal(e)
	}
	dreq, dt := a4Request(t, s, parent.ID)
	tx, e = s.db.BeginTx(ctx, nil)
	if e != nil {
		t.Fatal(e)
	}
	dp, e := readScopedDeleteOriginalTxPhase(ctx, tx, parent.ID, in.Project, in.Bridge, "UNKNOWN")
	tx.Rollback()
	if e != nil || dp.CreateID != orig.ID {
		t.Fatal(dp, e)
	}
	a4SettleMode(t, s, dreq, dt, p1CompletedProof(t, dt, "DELETE", final, ScopedLifecycleOriginalSHA256(dp)), true)
	checkRetired := func() error {
		tx, e := s.db.BeginTx(ctx, &sql.TxOptions{ReadOnly: true})
		if e != nil {
			return e
		}
		defer tx.Rollback()
		ledger, e := readCompleteScopedNetworkAuditLedgerModeTx(ctx, tx, in.Project, in.Bridge, true)
		if e != nil {
			return e
		}
		if len(ledger.Boxes) != 0 || len(ledger.Retired) != 1 ||
			ledger.Retired[0].CreateID != orig.ID || ledger.Retired[0].DeleteID != parent.ID {
			t.Fatal(ledger)
		}
		return nil
	}
	if e = checkRetired(); e != nil {
		t.Fatal("failed-start retired lineage refused", e)
	}
	if _, e = s.db.Exec("DELETE FROM recovery_audit WHERE operation_id=? AND decision='RECOVERY_SETTLED'", orig.ID); e != nil {
		t.Fatal(e)
	}
	if e = checkRetired(); !errors.Is(e, ErrResourceLocked) {
		t.Fatal("retirement accepted missing failed-start recovery audit", e)
	}
}

func TestScopedCreateFailedStartRejectsOtherUnknown(t *testing.T) {
	ctx := context.Background()
	s, orig, in, pin := p1CreateFixture(t, true)
	if e := s.Unknown(ctx, orig.ID, "VERIFYING", "FINAL_COMMIT_LOST"); e != nil {
		t.Fatal(e)
	}
	req, target := a4Request(t, s, orig.ID)
	tx, e := s.db.BeginTx(ctx, nil)
	if e != nil {
		t.Fatal(e)
	}
	original, e := readScopedCreateOriginalTxPhase(ctx, tx, orig.ID, in.Project, in.Bridge, "UNKNOWN")
	tx.Rollback()
	if e != nil {
		t.Fatal(e)
	}
	pin.ACL, e = peerscope.ACLName(in.Project, in.Bridge, p1UUID)
	if e != nil {
		t.Fatal(e)
	}
	p := p1CompletedProof(t, target, "CREATE", pin, ScopedLifecycleOriginalSHA256(original))
	p.Reason, p.ScopedLifecycle.StartFailed = ScopedCreateStartFailedReason, true
	if _, e = s.CommitScopedRecovery(ctx, req, target, p); !errors.Is(e, ErrResourceLocked) {
		t.Fatal("generic UNKNOWN was reclassified as failed Start", e)
	}
	p1AssertOriginal(t, s, orig.ID, "UNKNOWN", target.NativeID)
}
