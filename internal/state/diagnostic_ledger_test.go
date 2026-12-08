package state

import (
	"context"
	"encoding/json"
	"fmt"
	"strings"
	"testing"
	"time"

	"github.com/vanishs/boxweave/internal/networklimits"
	"github.com/vanishs/boxweave/internal/peerscope"
)

func TestPR177D2ScopedRetiredAndLegacyRoutes(t *testing.T) {
	ctx := context.Background()
	s, b, _ := n3RetiredFixture(t)
	// This is a stationary synthetic fixture, not a live source capture.
	snap := DiagnosticSnapshot{store: s}
	l, e := snap.ReadLedger(ctx, b.Project, "SCOPED_V2", "incusbr-1001")
	if e != nil || l.LegacyRetirement != nil || l.PeerCapacity == nil || l.RetiredIdentities != 1 || !l.HoldsObserved || l.HeldIPv4 != 3 || l.HeldIPv6 != 3 || l.HeldMAC != 3 {
		t.Fatal(l, e)
	}
	if l.Network.OrphanBindings != 0 || l.Network.OrphanFences != 0 {
		t.Fatal(l.Network)
	}
	legacy, e := snap.ReadLedger(ctx, b.Project, "LEGACY", "incusbr-1001")
	if e != nil || legacy.LegacyRetirement != nil || legacy.PeerCapacity != nil {
		t.Fatal(legacy, e)
	}
	unknown, e := snap.ReadLedger(ctx, b.Project, "UNVERIFIED", "incusbr-1001")
	if e != nil || unknown.LegacyRetirement != nil || unknown.PeerCapacity != nil {
		t.Fatal(unknown, e)
	}
	t.Log("D2_RETIRED_MODE_ROUTING_PASS")
}
func TestPR177D2ScopedUnknownAndFailedRecoveryHistory(t *testing.T) {
	ctx := context.Background()
	s, _, id := pr178ScopedReadyToStage(t, true)
	if e := s.StageAndClaimScopedPeerOriginal(ctx, id); e != nil {
		t.Fatal(e)
	}
	if e := s.Unknown(ctx, id, "DISPATCHING", "SCOPED_PEER_V2_ROOT_OUTCOME_UNVERIFIED"); e != nil {
		t.Fatal(e)
	}
	target, e := s.ReadRecoveryTarget(ctx, "user-1001", id)
	if e != nil {
		t.Fatal(e)
	}
	_, tok, e := s.IssueToken(ctx, time.Hour)
	if e != nil {
		t.Fatal(e)
	}
	req := RecoveryRequest{Layer: target.Layer, ActorID: tok.ID, TokenID: tok.ID, OriginalID: id, Key: "d2-blocked-original-recovery"}
	blocked, e := s.CommitRecovery(ctx, req, target, RecoveryProof{Kind: RecoveryBlocked, Reason: "SCOPED_PEER_ROOT_PROOF_REQUIRED"})
	if e != nil {
		t.Fatal(e)
	}
	snap := DiagnosticSnapshot{store: s}
	l, e := snap.ReadLedger(ctx, target.Layer, "SCOPED_V2", purePeerBridge)
	if e != nil {
		t.Fatal(e)
	}
	if len(l.Active) != 1 || l.Active[0].ID != id || l.Active[0].RecoveryRoute != "MCP_RECOVERY_INSPECTION_REQUIRED" || l.Active[0].LiveClaims != 5 || l.Active[0].NativeReceipt || l.Active[0].Cause != "ROOT_OUTCOME_UNVERIFIED" {
		t.Fatal(l.Active)
	}
	if l.HistoricalRecoveryAttempts != 1 || len(l.HistorySample) != 1 || l.HistorySample[0].ID != blocked.Receipt.ID || l.HistorySample[0].RecoveryOriginalID != id {
		t.Fatal(l.HistorySample)
	}
	if l.Activity.NextCursor != "" || l.Activity.AttentionComplete {
		t.Fatal("local diagnostic forged MCP cursor")
	}
	other, e := snap.ReadLedger(ctx, "user-9999", "UNVERIFIED", "")
	if e != nil || other.ActiveCount != 0 || other.HistoricalFailures != 0 {
		t.Fatal(other, e)
	}
	foreign, e := snap.ReadLedger(ctx, "user-9999", "SCOPED_V2", "")
	if e != nil || foreign.ForeignRows == 0 || foreign.ActiveCount != 0 || len(foreign.Active) != 0 {
		t.Fatal(foreign, e)
	}
	t.Log("D2_UNKNOWN_RETAINED_BLOCKED_ATTEMPT_HISTORY_PASS")
}
func TestPR177D2CapacityAndRedactedOAuth(t *testing.T) {
	ctx := context.Background()
	s, _, id := pr178ScopedReadyToStage(t, true)
	pr178SeedPolicyHistory(t, s, id, networklimits.ScopedPeerHistoryLimit-2)
	p, e := s.ReadDiagnosticPeerCapacity(ctx, "user-1001")
	if e != nil || p.NewGrantHistoryAvailable || p.CompletedLedgerEvents != networklimits.ScopedPeerHistoryLimit-2 || p.DirectionLimit != 32 {
		t.Fatal(p, e)
	}
	if _, e = s.db.Exec("UPDATE oauth_config SET public_origin='https://private.example',password_hash='secret-password-hash' WHERE id=1"); e != nil {
		t.Fatal(e)
	}
	snap := DiagnosticSnapshot{store: s}
	l, e := snap.ReadLedger(ctx, "user-1001", "SCOPED_V2", purePeerBridge)
	if e != nil || !l.OAuth.Enabled {
		t.Fatal(l, e)
	}
	raw, e := json.Marshal(l)
	if e != nil || strings.Contains(string(raw), "private.example") || strings.Contains(string(raw), "secret-password-hash") || strings.Contains(string(raw), purePeerBridge) || strings.Contains(string(raw), "safe_intent") {
		t.Fatal("redaction failed", e)
	}
	t.Log("D2_CAPACITY_RESERVE_AND_OAUTH_REDACTION_PASS")
}

func TestPR177D2ReleasedHistoryAndGuestExitSeparate(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	tok := activityTestToken(t, s)
	released := activityAdmit(t, s, tok, "user-1001", "d2-released-fixture-0001", "box_exec", strings.Repeat("a", 32), "box:old")
	if e := s.Claim(ctx, released.ID); e != nil {
		t.Fatal(e)
	}
	if e := s.Unknown(ctx, released.ID, "DISPATCHING", "UNCERTAIN_NATIVE"); e != nil {
		t.Fatal(e)
	}
	if _, e := s.db.Exec("INSERT INTO recovery_audit(operation_id,at,reviewer,decision,evidence_digest) VALUES(?,1,'test','RELEASED','test')", released.ID); e != nil {
		t.Fatal(e)
	}
	completed := activityAdmit(t, s, tok, "user-1001", "d2-completed-fixture-0002", "box_exec", strings.Repeat("b", 32), "box:done")
	// Synthetic durable receipt only, no guest effect or output availability claim.
	if _, e := s.db.Exec("UPDATE operations SET state='SUCCEEDED',native_operation_id='fixture' WHERE id=?", completed.ID); e != nil {
		t.Fatal(e)
	}
	if _, e := s.db.Exec("INSERT INTO exec_outputs(operation_id,stdout_path,exit_code,observed_at) VALUES(?,'private-output-path',7,1)", completed.ID); e != nil {
		t.Fatal(e)
	}
	snap := DiagnosticSnapshot{store: s}
	l, e := snap.ReadLedger(ctx, "user-1001", "UNVERIFIED", "")
	if e != nil || l.ActiveCount != 0 || l.ReleasedUnknown != 1 || len(l.Active) != 0 || l.GuestExecNonzeroCount != 1 || len(l.GuestExecNonzeroSample) != 1 {
		t.Fatal(l, e)
	}
	d := l.GuestExecNonzeroSample[0]
	if d.State != "SUCCEEDED" || d.GuestOutcome != "EXIT_NONZERO" || d.GuestExitCode == nil || *d.GuestExitCode != 7 {
		t.Fatal(d)
	}
	b, e := json.Marshal(l)
	if e != nil || strings.Contains(string(b), "private-output-path") {
		t.Fatal("output path leaked", e)
	}
}

func TestP3R2DiagnosticDigestBindsCapacityAndScope(t *testing.T) {
	d := DiagnosticLedger{PeerCapacity: &DiagnosticPeerCapacity{}, ScopedIdentityCapacity: &ScopedIdentityCapacity{}}
	before := d.ObservationDigest()
	d.PeerCapacity.CompletedLedgerEvents++
	if d.ObservationDigest() == before {
		t.Fatal("peer epoch not bound")
	}
	before = d.ObservationDigest()
	d.ForeignRows++
	if d.ObservationDigest() == before {
		t.Fatal("foreign scope not bound")
	}
	before = d.ObservationDigest()
	d.ScopedIdentityCapacity = nil
	if d.ObservationDigest() == before {
		t.Fatal("identity coverage not bound")
	}
}

func TestDoctorPrioritizesUnknownOverHealthyAddressFences(t *testing.T) {
	ctx := context.Background()
	s, box, token := n3ScopedOwnedFixture(t)
	// More than a page of healthy dual-stack dependencies, older than
	// the UNKNOWN. Use normal scoped Create transactions.
	for i := 0; i < 25; i++ {
		name := fmt.Sprintf("doctor-page-%02d", i)
		uuid := fmt.Sprintf("22222222-2222-4222-8222-%012d", i+1)
		intent := ScopedCreateIntent{Schema: 2, Project: box.Project, Bridge: "incusbr-1001", Name: name, CPU: 1, MemoryMiB: 256, DiskGiB: 2, Options: json.RawMessage("{}")}
		raw, _ := json.Marshal(intent)
		o, err := s.AdmitScoped(ctx, Admission{Layer: box.Project, ActorID: token, TokenID: token, Key: "doctor-coverage-create-" + name, RequestID: name, Action: "box_create", ResourceKey: "box:" + name, SafeIntent: raw})
		if err != nil {
			t.Fatal(err)
		}
		if err = s.Claim(ctx, o.ID); err != nil {
			t.Fatal(err)
		}
		pin := VerifiedCreateBinding{"incusbr-1001", peerscope.QuarantineACL, fmt.Sprintf("02:16:3e:aa:bb:%02x", i+1), fmt.Sprintf("10.43.18.%d", i+50), fmt.Sprintf("fd43:18::%x", i+50)}
		ok, err := s.StageCreateBinding(ctx, o.ID, box.Project, name, pin)
		if err != nil || !ok {
			t.Fatal(ok, err)
		}
		if err = s.NativeAck(ctx, o.ID, "native-"+name); err != nil {
			t.Fatal(err)
		}
		pin.ACL, err = peerscope.ACLName(box.Project, "incusbr-1001", uuid)
		if err != nil {
			t.Fatal(err)
		}
		if err = s.FinalizeVerifiedScopedCreate(ctx, o.ID, box.Project, name, uuid, pin); err != nil {
			t.Fatal(err)
		}
	}
	raw, err := json.Marshal(map[string]any{"box_id": box.UUID, "changes": map[string]any{"Description": "fixture"}})
	if err != nil {
		t.Fatal(err)
	}
	o, err := s.AdmitScoped(ctx, Admission{Layer: box.Project, ActorID: token, TokenID: token, Key: "doctor-coverage-update-unknown", RequestID: "update", Action: "box_update", ResourceKey: "box:" + box.Name, BoxUUID: box.UUID, Incarnation: box.Incarnation, SafeIntent: raw})
	if err != nil {
		t.Fatal(err)
	}
	if err = s.Claim(ctx, o.ID); err != nil {
		t.Fatal(err)
	}
	if err = s.NativeAck(ctx, o.ID, rNative); err != nil {
		t.Fatal(err)
	}
	if err = s.Unknown(ctx, o.ID, "VERIFYING", "POSTCONDITION_UNVERIFIED"); err != nil {
		t.Fatal(err)
	}
	l, err := (&DiagnosticSnapshot{store: s}).ReadLedger(ctx, box.Project, "SCOPED_V2", "incusbr-1001")
	if err != nil {
		t.Fatal(err)
	}
	if l.ActiveCount != 1 || len(l.Activity.Issues) != 1 || l.Activity.Issues[0].OperationID != o.ID || l.Activity.Issues[0].Disposition != "HOST_REVIEW_REQUIRED" {
		t.Fatal("current UNKNOWN hidden by healthy dependencies", l.Active, l.Activity.Issues)
	}
}

func TestDoctorVerificationObservationMatchesDurableMCPRead(t *testing.T) {
	ctx := context.Background()
	for _, tc := range []struct {
		name, reason, want string
	}{
		{"typed", "VERIFY_CREATE_ROOT_CALL_UNVERIFIED", "ROOT_OUTCOME_UNVERIFIED"},
		{"legacy", "", "POSTCONDITION"},
		{"unrecognized", "private-test-canary", "POSTCONDITION"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			s, original, in, _ := p1CreateFixture(t, true)
			if err := s.unknownWithVerification(ctx, original.ID, "VERIFYING", "POSTCONDITION_UNVERIFIED", VerificationObservation{Reason: tc.reason}); err != nil {
				t.Fatal(err)
			}
			r, err := s.Get(ctx, original.ID)
			if err != nil || r.ErrorClass != "POSTCONDITION_UNVERIFIED" {
				t.Fatal(r, err)
			}
			mcpCause := s.ReadVerificationCause(ctx, in.Project, r)
			if mcpCause == "" {
				mcpCause = OperationCause(r)
			}
			report, err := (&DiagnosticSnapshot{store: s}).ReadLedger(ctx, in.Project, "UNVERIFIED", "")
			if err != nil || len(report.Active) != 1 || report.Active[0].ID != original.ID ||
				report.Active[0].Cause != tc.want || report.Active[0].Cause != mcpCause {
				t.Fatal("Doctor and original MCP cause differ", report.Active, mcpCause, err)
			}
			raw, err := json.Marshal(report)
			if err != nil || strings.Contains(string(raw), "private-test-canary") {
				t.Fatal("private detail leaked", err)
			}
		})
	}
}
