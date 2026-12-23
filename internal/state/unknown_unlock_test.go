package state

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"testing"
	"time"
)

func TestUnlockUnknownRetiresAnyProtection(t *testing.T) {
	ctx := context.Background()
	s, box, token := n3ScopedOwnedFixture(t)
	raw, _ := json.Marshal(map[string]string{"box_id": box.UUID})
	orig, err := s.AdmitScoped(ctx, Admission{Layer: box.Project, ActorID: token, TokenID: token, Key: "unlock-original-start-key", RequestID: "unlock-original", Action: "box_start", ResourceKey: "box:" + box.Name, BoxUUID: box.UUID, Incarnation: box.Incarnation, SafeIntent: raw})
	if err != nil {
		t.Fatal(err)
	}
	if err = s.Claim(ctx, orig.ID); err != nil {
		t.Fatal(err)
	}
	if err = s.Unknown(ctx, orig.ID, "DISPATCHING", "NEVER_SEEN_BEFORE_CLASS"); err != nil {
		t.Fatal(err)
	}
	before, err := s.Get(ctx, orig.ID)
	if err != nil || before.NextAction.Kind != "INSPECT_RECOVERY" || before.NextAction.Mode != "inspect" {
		t.Fatalf("unreleased UNKNOWN next action: %+v %v", before.NextAction, err)
	}
	next := Admission{Layer: box.Project, ActorID: token, TokenID: token, Key: "unlock-blocked-followup-key", RequestID: "unlock-blocked", Action: "box_stop", ResourceKey: "box:" + box.Name, BoxUUID: box.UUID, Incarnation: box.Incarnation, SafeIntent: raw}
	if _, err = s.AdmitScoped(ctx, next); !errors.Is(err, ErrResourceLocked) {
		t.Fatalf("expected blocker before unlock: %v", err)
	}
	rec, err := s.UnlockUnknown(ctx, RecoveryRequest{Layer: box.Project, ActorID: token, TokenID: token, OriginalID: orig.ID, Key: "unlock-protection-only-key"})
	if err != nil || rec.Disposition != "UNKNOWN_UNLOCKED" || rec.Receipt.State != "SUCCEEDED" {
		t.Fatalf("unlock: %+v %v", rec, err)
	}
	replay, err := s.UnlockUnknown(ctx, RecoveryRequest{Layer: box.Project, ActorID: token, TokenID: token, OriginalID: orig.ID, Key: "unlock-protection-only-key"})
	if err != nil || !replay.Receipt.Duplicate || replay.Receipt.ID != rec.Receipt.ID {
		t.Fatalf("replay: %+v %v", replay, err)
	}
	got, err := s.Get(ctx, orig.ID)
	if err != nil || got.State != "UNKNOWN" || got.ErrorClass != "NEVER_SEEN_BEFORE_CLASS" {
		t.Fatalf("original changed: %+v %v", got, err)
	}
	if got.NextAction.Kind == "HOST_LOCAL_REVIEW" {
		t.Fatalf("unlocked original still demanded host-local review: %+v", got.NextAction)
	}
	listed, err := s.ListOperations(ctx, OperationQuery{Layer: box.Project, Requester: token, State: "UNKNOWN", Limit: 20})
	if err != nil {
		t.Fatal(err)
	}
	foundListed := false
	for _, item := range listed.Operations {
		if item.ID != orig.ID {
			continue
		}
		foundListed = true
		if item.NextAction.Kind == "HOST_LOCAL_REVIEW" {
			t.Fatalf("unlocked original list still demanded host-local review: %+v", item.NextAction)
		}
	}
	if !foundListed {
		t.Fatal("unlocked original missing from UNKNOWN list")
	}
	if _, err = s.AdmitScoped(ctx, next); err != nil {
		t.Fatalf("follow-up still blocked: %v", err)
	}
	nav, err := s.ReadRecoveryNavigation(ctx, box.Project, orig.ID)
	if err != nil || nav.ClaimProtection != "REVIEWED_RELEASED" {
		t.Fatalf("navigation: %+v %v", nav, err)
	}
	foundUnlock := false
	for _, link := range nav.Recent {
		if link.OperationID == rec.Receipt.ID && link.Disposition == "UNKNOWN_UNLOCKED" && link.OriginalID == orig.ID {
			foundUnlock = true
		}
	}
	if !foundUnlock {
		t.Fatalf("original navigation missed unlock receipt: %+v", nav.Recent)
	}
	unlockNav, err := s.ReadRecoveryNavigation(ctx, box.Project, rec.Receipt.ID)
	if err != nil || unlockNav.Disposition != "UNKNOWN_UNLOCKED" || unlockNav.Original == nil || unlockNav.Original.OriginalID != orig.ID {
		t.Fatalf("unlock receipt navigation: %+v %v", unlockNav, err)
	}
	again, err := s.UnlockUnknown(ctx, RecoveryRequest{Layer: box.Project, ActorID: token, TokenID: token, OriginalID: orig.ID, Key: "unlock-already-released-key"})
	if err != nil || again.Disposition != "ORIGINAL_PROTECTION_ALREADY_RELEASED" || again.Receipt.ID == rec.Receipt.ID {
		t.Fatalf("already released unlock: %+v %v", again, err)
	}
	replayAgain, err := s.UnlockUnknown(ctx, RecoveryRequest{Layer: box.Project, ActorID: token, TokenID: token, OriginalID: orig.ID, Key: "unlock-already-released-key"})
	if err != nil || !replayAgain.Receipt.Duplicate || replayAgain.Receipt.ID != again.Receipt.ID || replayAgain.Disposition != "ORIGINAL_PROTECTION_ALREADY_RELEASED" {
		t.Fatalf("already released replay: %+v %v", replayAgain, err)
	}
	target, err := s.ReadRecoveryTarget(ctx, box.Project, orig.ID)
	if err != nil || !target.ProtectionReleased || target.Released || target.State != "UNKNOWN" {
		t.Fatalf("protection flag: %+v %v", target, err)
	}
	released, err := s.OriginalProtectionReleased(ctx, orig.ID)
	if err != nil || !released {
		t.Fatalf("original protection released: %v %v", released, err)
	}
}

func TestUnlockUnknownRejectsNonUnknownAndForeign(t *testing.T) {
	ctx := context.Background()
	s, box, token := n3ScopedOwnedFixture(t)
	raw, _ := json.Marshal(map[string]string{"box_id": box.UUID})
	orig, err := s.AdmitScoped(ctx, Admission{Layer: box.Project, ActorID: token, TokenID: token, Key: "unlock-success-original", RequestID: "unlock-success", Action: "box_start", ResourceKey: "box:" + box.Name, BoxUUID: box.UUID, Incarnation: box.Incarnation, SafeIntent: raw})
	if err != nil {
		t.Fatal(err)
	}
	if _, err = s.UnlockUnknown(ctx, RecoveryRequest{Layer: box.Project, ActorID: token, TokenID: token, OriginalID: orig.ID, Key: "unlock-not-unknown-key"}); !errors.Is(err, ErrState) {
		t.Fatalf("non-unknown: %v", err)
	}
	if _, err = s.UnlockUnknown(ctx, RecoveryRequest{Layer: "user-9", ActorID: token, TokenID: token, OriginalID: orig.ID, Key: "unlock-foreign-layer-key"}); !errors.Is(err, ErrNotFound) && !errors.Is(err, ErrRevoked) {
		t.Fatalf("foreign: %v", err)
	}
}

func TestUnlockUnknownCreateDoesNotKeepCapacity(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	_, tok, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	intent, _ := json.Marshal(ScopedCreateIntent{Schema: 2, Project: "user-1001", Bridge: "incusbr-1001", Name: "unlock-create", CPU: 1, MemoryMiB: 256, DiskGiB: 2, Options: json.RawMessage("{}")})
	orig, err := s.AdmitScoped(ctx, Admission{Layer: "user-1001", ActorID: tok.ID, TokenID: tok.ID, Key: "unlock-create-original-key", RequestID: "unlock-create", Action: "box_create", ResourceKey: "box:unlock-create", SafeIntent: intent})
	if err != nil {
		t.Fatal(err)
	}
	if err = s.Claim(ctx, orig.ID); err != nil {
		t.Fatal(err)
	}
	if err = s.Unknown(ctx, orig.ID, "DISPATCHING", "NO_NATIVE_OPERATION_RECEIPT"); err != nil {
		t.Fatal(err)
	}
	before, err := s.ReadProjectBoxCapacity(ctx, "user-1001")
	if err != nil || before.PendingCreates < 1 {
		t.Fatalf("pending before unlock: %+v %v", before, err)
	}
	if _, err = s.UnlockUnknown(ctx, RecoveryRequest{Layer: "user-1001", ActorID: tok.ID, TokenID: tok.ID, OriginalID: orig.ID, Key: "unlock-create-release-key"}); err != nil {
		t.Fatal(err)
	}
	after, err := s.ReadProjectBoxCapacity(ctx, "user-1001")
	if err != nil || after.PendingCreates != 0 {
		t.Fatalf("pending after unlock: %+v %v", after, err)
	}
}

func TestUnlockUnknownPeerGrantDoesNotKeepFence(t *testing.T) {
	ctx := context.Background()
	s, box, token := n3ScopedOwnedFixture(t)
	peer, err := s.OwnedBox(ctx, box.Project, "11111111-1111-4111-8111-000000000002")
	if err != nil {
		t.Fatal(err)
	}
	raw, _ := json.Marshal(map[string]any{"source_box_id": box.UUID, "target_box_id": peer.UUID, "allow": true})
	orig, err := s.AdmitScoped(ctx, Admission{Layer: box.Project, ActorID: token, TokenID: token, Key: "unlock-peer-original-key", RequestID: "unlock-peer", Action: "box_peer_set", ResourceKey: "box:" + box.Name, BoxUUID: box.UUID, Incarnation: box.Incarnation, SafeIntent: raw, ResourceKeys: []string{"box:" + box.Name, "box:" + peer.Name}})
	if err != nil {
		t.Fatal(err)
	}
	if err = s.Claim(ctx, orig.ID); err != nil {
		t.Fatal(err)
	}
	if err = s.Unknown(ctx, orig.ID, "DISPATCHING", "NEVER_SEEN_PEER_CLASS"); err != nil {
		t.Fatal(err)
	}
	if _, err = s.db.ExecContext(ctx, `INSERT INTO peer_grants(project,source_uuid,source_incarnation,target_uuid,target_incarnation,source_ipv4,target_ipv4,source_ipv6,target_ipv6,desired,status,operation_id)
 VALUES(?,?,?,?,?,?,?,?,?,1,'UNKNOWN',?)`, box.Project, box.UUID, box.Incarnation, peer.UUID, peer.Incarnation, "10.43.18.11", "10.43.18.12", "fd43:18::11", "fd43:18::12", orig.ID); err != nil {
		t.Fatal(err)
	}
	stopRaw, _ := json.Marshal(map[string]string{"box_id": box.UUID})
	stop := Admission{Layer: box.Project, ActorID: token, TokenID: token, Key: "unlock-peer-stop-before", RequestID: "unlock-peer-stop-before", Action: "box_stop", ResourceKey: "box:" + box.Name, BoxUUID: box.UUID, Incarnation: box.Incarnation, SafeIntent: stopRaw}
	if _, err = s.AdmitScoped(ctx, stop); err == nil {
		t.Fatal("unreleased UNKNOWN peer grant did not fence stop")
	}
	if _, err = s.UnlockUnknown(ctx, RecoveryRequest{Layer: box.Project, ActorID: token, TokenID: token, OriginalID: orig.ID, Key: "unlock-peer-release-key"}); err != nil {
		t.Fatal(err)
	}
	if _, err = s.AdmitScoped(ctx, stop); err != nil {
		t.Fatalf("unlocked UNKNOWN peer grant still fenced stop: %v", err)
	}
	view, err := s.ReadActivity(ctx, ActivityQuery{Layer: box.Project, Requester: token, View: "issues", Limit: 20})
	if err != nil {
		t.Fatal(err)
	}
	for _, issue := range view.Issues {
		if issue.Reason == "PEER_LEDGER_UNRESOLVED" && issue.OperationID == orig.ID {
			t.Fatalf("unlocked UNKNOWN peer grant still listed as a blocker: %+v", view.Issues)
		}
	}
	got, err := s.Get(ctx, orig.ID)
	if err != nil || got.State != "UNKNOWN" {
		t.Fatalf("peer original changed: %+v %v", got, err)
	}
}

func TestUnlockUnknownPendingPeerGrantDoesNotKeepFence(t *testing.T) {
	ctx := context.Background()
	s, box, token := n3ScopedOwnedFixture(t)
	peer, err := s.OwnedBox(ctx, box.Project, "11111111-1111-4111-8111-000000000002")
	if err != nil {
		t.Fatal(err)
	}
	raw, _ := json.Marshal(map[string]any{"source_box_id": box.UUID, "target_box_id": peer.UUID, "allow": true})
	orig, err := s.AdmitScoped(ctx, Admission{Layer: box.Project, ActorID: token, TokenID: token, Key: "unlock-pending-peer-original-key", RequestID: "unlock-pending-peer", Action: "box_peer_set", ResourceKey: "box:" + box.Name, BoxUUID: box.UUID, Incarnation: box.Incarnation, SafeIntent: raw, ResourceKeys: []string{"box:" + box.Name, "box:" + peer.Name}})
	if err != nil {
		t.Fatal(err)
	}
	if err = s.Claim(ctx, orig.ID); err != nil {
		t.Fatal(err)
	}
	if err = s.Unknown(ctx, orig.ID, "DISPATCHING", "NEVER_SEEN_PENDING_PEER_CLASS"); err != nil {
		t.Fatal(err)
	}
	if _, err = s.db.ExecContext(ctx, `INSERT INTO peer_grants(project,source_uuid,source_incarnation,target_uuid,target_incarnation,source_ipv4,target_ipv4,source_ipv6,target_ipv6,desired,status,operation_id)
 VALUES(?,?,?,?,?,?,?,?,?,1,'PENDING',?)`, box.Project, box.UUID, box.Incarnation, peer.UUID, peer.Incarnation, "10.43.18.11", "10.43.18.12", "fd43:18::11", "fd43:18::12", orig.ID); err != nil {
		t.Fatal(err)
	}
	stopRaw, _ := json.Marshal(map[string]string{"box_id": box.UUID})
	stop := Admission{Layer: box.Project, ActorID: token, TokenID: token, Key: "unlock-pending-peer-stop-before", RequestID: "unlock-pending-peer-stop-before", Action: "box_stop", ResourceKey: "box:" + box.Name, BoxUUID: box.UUID, Incarnation: box.Incarnation, SafeIntent: stopRaw}
	if _, err = s.AdmitScoped(ctx, stop); err == nil {
		t.Fatal("unreleased UNKNOWN pending peer grant did not fence stop")
	}
	if _, err = s.ReadScopedTerminalPeerPolicy(ctx, box.Project, "incusbr-1001"); err == nil {
		t.Fatal("unreleased pending peer grant admitted as terminal policy")
	}
	if _, err = s.UnlockUnknown(ctx, RecoveryRequest{Layer: box.Project, ActorID: token, TokenID: token, OriginalID: orig.ID, Key: "unlock-pending-peer-release-key"}); err != nil {
		t.Fatal(err)
	}
	if _, err = s.AdmitScoped(ctx, stop); err != nil {
		t.Fatalf("unlocked UNKNOWN pending peer grant still fenced stop: %v", err)
	}
	policy, err := s.ReadScopedTerminalPeerPolicy(ctx, box.Project, "incusbr-1001")
	if err != nil || len(policy.Active) != 0 || len(policy.Historical) != 1 || !policy.Historical[0].Desired || policy.Historical[0].OriginalID != orig.ID || len(policy.ReleasedOriginals) != 1 || policy.ReleasedOriginals[0] != orig.ID {
		t.Fatalf("unlocked pending peer leftover: %+v %v", policy, err)
	}
	view, err := s.ReadActivity(ctx, ActivityQuery{Layer: box.Project, Requester: token, View: "issues", Limit: 20})
	if err != nil {
		t.Fatal(err)
	}
	for _, issue := range view.Issues {
		if issue.Reason == "PEER_LEDGER_UNRESOLVED" && issue.OperationID == orig.ID {
			t.Fatalf("unlocked pending peer grant still listed as a blocker: %+v", view.Issues)
		}
	}
}

func TestUnlockUnknownDoesNotBlockDrainOrRetirement(t *testing.T) {
	ctx := context.Background()
	s, box, token := n3ScopedOwnedFixture(t)
	raw, _ := json.Marshal(map[string]string{"box_id": box.UUID})
	orig, err := s.AdmitScoped(ctx, Admission{Layer: box.Project, ActorID: token, TokenID: token, Key: "unlock-retire-original-exec", RequestID: "unlock-retire", Action: "box_exec", ResourceKey: "box:" + box.Name, BoxUUID: box.UUID, Incarnation: box.Incarnation, SafeIntent: raw})
	if err != nil {
		t.Fatal(err)
	}
	if err = s.Claim(ctx, orig.ID); err != nil {
		t.Fatal(err)
	}
	if err = s.Unknown(ctx, orig.ID, "DISPATCHING", "NEVER_SEEN_RETIRE_CLASS"); err != nil {
		t.Fatal(err)
	}
	if _, err = s.ReadScopedDrainWitness(ctx, box.Project); !errors.Is(err, ErrResourceLocked) {
		t.Fatal("unreleased UNKNOWN permitted drain", err)
	}
	if _, err = s.UnlockUnknown(ctx, RecoveryRequest{Layer: box.Project, ActorID: token, TokenID: token, OriginalID: orig.ID, Key: "unlock-retire-release-key"}); err != nil {
		t.Fatal(err)
	}
	ledger, err := s.ReadScopedDrainWitness(ctx, box.Project)
	if err != nil || len(ledger.Originals) != 1 || !ledger.Originals[0].UnlockedUnknownHistory() || ledger.HasUnsettledRetirementOriginals() {
		t.Fatalf("unlocked history still blocked drain: %+v %v", ledger.Originals, err)
	}
	n3DeleteOwned(t, s, box, token)
	for i := 2; i <= 3; i++ {
		peer, e := s.OwnedBox(ctx, box.Project, fmt.Sprintf("11111111-1111-4111-8111-%012d", i))
		if e != nil {
			t.Fatal(e)
		}
		n3DeleteOwned(t, s, peer, token)
	}
	s.auditReadOnly = true
	retired, err := s.ReadScopedRetirementLedger(ctx, box.Project, "incusbr-1001")
	if err != nil || len(retired.ReviewedUpdates) != 1 || !retired.ReviewedUpdates[0].UnlockedUnknownHistory() {
		t.Fatalf("unlocked history still blocked retirement: %+v %v", retired, err)
	}
	got, err := s.Get(ctx, orig.ID)
	if err != nil || got.State != "UNKNOWN" {
		t.Fatalf("original changed: %+v %v", got, err)
	}
}

func TestUnlockUnknownPeerGrantDoesNotBlockRetirement(t *testing.T) {
	ctx := context.Background()
	s, box, token := n3ScopedOwnedFixture(t)
	peer, err := s.OwnedBox(ctx, box.Project, "11111111-1111-4111-8111-000000000002")
	if err != nil {
		t.Fatal(err)
	}
	raw, _ := json.Marshal(map[string]any{"source_box_id": box.UUID, "target_box_id": peer.UUID, "allow": true})
	orig, err := s.AdmitScoped(ctx, Admission{Layer: box.Project, ActorID: token, TokenID: token, Key: "unlock-peer-retire-original", RequestID: "unlock-peer-retire", Action: "box_peer_set", ResourceKey: "box:" + box.Name, BoxUUID: box.UUID, Incarnation: box.Incarnation, SafeIntent: raw, ResourceKeys: []string{"box:" + box.Name, "box:" + peer.Name}})
	if err != nil {
		t.Fatal(err)
	}
	if err = s.Claim(ctx, orig.ID); err != nil {
		t.Fatal(err)
	}
	if err = s.Unknown(ctx, orig.ID, "DISPATCHING", "NEVER_SEEN_PEER_RETIRE_CLASS"); err != nil {
		t.Fatal(err)
	}
	if _, err = s.db.ExecContext(ctx, `INSERT INTO peer_grants(project,source_uuid,source_incarnation,target_uuid,target_incarnation,source_ipv4,target_ipv4,source_ipv6,target_ipv6,desired,status,operation_id)
 VALUES(?,?,?,?,?,?,?,?,?,1,'UNKNOWN',?)`, box.Project, box.UUID, box.Incarnation, peer.UUID, peer.Incarnation, "10.43.18.11", "10.43.18.12", "fd43:18::11", "fd43:18::12", orig.ID); err != nil {
		t.Fatal(err)
	}
	if _, err = s.UnlockUnknown(ctx, RecoveryRequest{Layer: box.Project, ActorID: token, TokenID: token, OriginalID: orig.ID, Key: "unlock-peer-retire-release"}); err != nil {
		t.Fatal(err)
	}
	n3DeleteOwned(t, s, box, token)
	n3DeleteOwned(t, s, peer, token)
	third, err := s.OwnedBox(ctx, box.Project, "11111111-1111-4111-8111-000000000003")
	if err != nil {
		t.Fatal(err)
	}
	n3DeleteOwned(t, s, third, token)
	s.auditReadOnly = true
	if _, err = s.ReadScopedRetirementLedger(ctx, box.Project, "incusbr-1001"); err != nil {
		t.Fatal("unlocked UNKNOWN peer grant still blocked retirement", err)
	}
}

func TestUnlockUnknownForwardDoesNotBlockRetirement(t *testing.T) {
	ctx := context.Background()
	s, box, token := n3ScopedOwnedFixture(t)
	a := Admission{Layer: box.Project, ActorID: token, TokenID: token, Key: "unlock-forward-retire-original", RequestID: "unlock-forward-retire", Action: "endpoint_forward_create", ResourceKey: "box:" + box.Name, BoxUUID: box.UUID, Incarnation: box.Incarnation, ResourceKeys: []string{"box:" + box.UUID, "listener:tcp:127.0.0.1:18084"}}
	a = testNetworkForward(a, "tcp", "127.0.0.1", 18084, 18084)
	orig, err := s.AdmitScoped(ctx, a)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.Claim(ctx, orig.ID); err != nil {
		t.Fatal(err)
	}
	if err = s.Unknown(ctx, orig.ID, "DISPATCHING", "NEVER_SEEN_FORWARD_RETIRE_CLASS"); err != nil {
		t.Fatal(err)
	}
	if _, err = s.db.ExecContext(ctx, `UPDATE forward_claims SET state='PENDING' WHERE operation_id=?`, orig.ID); err != nil {
		t.Fatal(err)
	}
	if _, err = s.UnlockUnknown(ctx, RecoveryRequest{Layer: box.Project, ActorID: token, TokenID: token, OriginalID: orig.ID, Key: "unlock-forward-retire-release"}); err != nil {
		t.Fatal(err)
	}
	n3DeleteOwned(t, s, box, token)
	var leftover string
	if err = s.db.QueryRowContext(ctx, `SELECT state FROM forward_claims WHERE operation_id=?`, orig.ID).Scan(&leftover); err != nil || leftover != "REVOKED" {
		t.Fatalf("delete did not retire unlocked leftover forward: %s %v", leftover, err)
	}
	for i := 2; i <= 3; i++ {
		peer, e := s.OwnedBox(ctx, box.Project, fmt.Sprintf("11111111-1111-4111-8111-%012d", i))
		if e != nil {
			t.Fatal(e)
		}
		n3DeleteOwned(t, s, peer, token)
	}
	s.auditReadOnly = true
	if _, err = s.ReadScopedRetirementLedger(ctx, box.Project, "incusbr-1001"); err != nil {
		t.Fatal("unlocked leftover forward still blocked retirement", err)
	}
	got, err := s.Get(ctx, orig.ID)
	if err != nil || got.State != "UNKNOWN" {
		t.Fatalf("forward original changed: %+v %v", got, err)
	}
}

func TestUnlockUnknownRewritesActivityReaders(t *testing.T) {
	ctx := context.Background()
	s, box, token := n3ScopedOwnedFixture(t)
	raw, _ := json.Marshal(map[string]string{"box_id": box.UUID})
	orig, err := s.AdmitScoped(ctx, Admission{Layer: box.Project, ActorID: token, TokenID: token, Key: "unlock-activity-original", RequestID: "unlock-activity", Action: "box_exec", ResourceKey: "box:" + box.Name, BoxUUID: box.UUID, Incarnation: box.Incarnation, SafeIntent: raw})
	if err != nil {
		t.Fatal(err)
	}
	if err = s.Claim(ctx, orig.ID); err != nil {
		t.Fatal(err)
	}
	if err = s.Unknown(ctx, orig.ID, "DISPATCHING", "NEVER_SEEN_ACTIVITY_CLASS"); err != nil {
		t.Fatal(err)
	}
	before, err := s.ReadActivity(ctx, ActivityQuery{Layer: box.Project, Requester: token, View: "overview", Limit: 20})
	if err != nil {
		t.Fatal(err)
	}
	found := false
	for _, item := range before.Operations {
		if item.ID == orig.ID {
			found = true
			if item.NextAction.Kind != "INSPECT_RECOVERY" {
				t.Fatalf("unreleased overview next action: %+v", item.NextAction)
			}
		}
	}
	if !found {
		t.Fatal("unreleased UNKNOWN missing from activity overview")
	}
	evidence, err := s.ReadActivity(ctx, ActivityQuery{Layer: box.Project, Requester: token, View: "evidence", OperationID: orig.ID, Limit: 20})
	if err != nil || evidence.Evidence == nil || evidence.Evidence.Original.NextAction.Kind != "INSPECT_RECOVERY" {
		t.Fatalf("unreleased evidence: %+v %v", evidence.Evidence, err)
	}
	retained := false
	for _, limitation := range evidence.Evidence.Limitations {
		if limitation == "HOST_LOCAL_REVIEW_NO_REPLAY" {
			t.Fatalf("unreleased evidence still asked for host-local review: %+v", evidence.Evidence.Limitations)
		}
		if limitation == "PROTECTION_RETAINED_NO_REPLAY" {
			retained = true
		}
	}
	if !retained {
		t.Fatalf("unreleased evidence missing retained protection: %+v", evidence.Evidence.Limitations)
	}
	if _, err = s.UnlockUnknown(ctx, RecoveryRequest{Layer: box.Project, ActorID: token, TokenID: token, OriginalID: orig.ID, Key: "unlock-activity-release-key"}); err != nil {
		t.Fatal(err)
	}
	after, err := s.ReadActivity(ctx, ActivityQuery{Layer: box.Project, Requester: token, View: "overview", Limit: 20})
	if err != nil {
		t.Fatal(err)
	}
	found = false
	for _, item := range after.Operations {
		if item.ID == orig.ID {
			found = true
			if item.NextAction.Kind == "HOST_LOCAL_REVIEW" {
				t.Fatalf("unlocked overview still demanded host-local review: %+v", item.NextAction)
			}
		}
	}
	if !found {
		t.Fatal("unlocked UNKNOWN missing from activity overview")
	}
	evidence, err = s.ReadActivity(ctx, ActivityQuery{Layer: box.Project, Requester: token, View: "evidence", OperationID: orig.ID, Limit: 20})
	if err != nil || evidence.Evidence == nil || evidence.Evidence.Original.NextAction.Kind == "HOST_LOCAL_REVIEW" {
		t.Fatalf("unlocked evidence next action: %+v %v", evidence.Evidence, err)
	}
	for _, limitation := range evidence.Evidence.Limitations {
		if limitation == "HOST_LOCAL_REVIEW_NO_REPLAY" || limitation == "PROTECTION_RETAINED_NO_REPLAY" {
			t.Fatalf("unlocked evidence still treated protection as retained: %+v", evidence.Evidence.Limitations)
		}
	}
}

func TestUnlockUnknownForwardClaimDoesNotKeepFence(t *testing.T) {
	ctx := context.Background()
	s, box, token := n3ScopedOwnedFixture(t)
	a := Admission{Layer: box.Project, ActorID: token, TokenID: token, Key: "unlock-forward-original-key", RequestID: "unlock-forward", Action: "endpoint_forward_create", ResourceKey: "box:" + box.Name, BoxUUID: box.UUID, Incarnation: box.Incarnation, ResourceKeys: []string{"box:" + box.UUID, "listener:tcp:127.0.0.1:18081"}}
	a = testNetworkForward(a, "tcp", "127.0.0.1", 18081, 18081)
	orig, err := s.AdmitScoped(ctx, a)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.Claim(ctx, orig.ID); err != nil {
		t.Fatal(err)
	}
	if err = s.Unknown(ctx, orig.ID, "DISPATCHING", "NEVER_SEEN_FORWARD_CLASS"); err != nil {
		t.Fatal(err)
	}
	if _, err = s.db.ExecContext(ctx, `UPDATE forward_claims SET state='PENDING' WHERE operation_id=?`, orig.ID); err != nil {
		t.Fatal(err)
	}
	stopRaw, _ := json.Marshal(map[string]string{"box_id": box.UUID})
	stop := Admission{Layer: box.Project, ActorID: token, TokenID: token, Key: "unlock-forward-stop-before", RequestID: "unlock-forward-stop-before", Action: "box_stop", ResourceKey: "box:" + box.Name, BoxUUID: box.UUID, Incarnation: box.Incarnation, SafeIntent: stopRaw}
	if _, err = s.AdmitScoped(ctx, stop); err == nil {
		t.Fatal("unreleased UNKNOWN forward claim did not fence stop")
	}
	peerBefore, err := s.OwnedBox(ctx, box.Project, "11111111-1111-4111-8111-000000000002")
	if err != nil {
		t.Fatal(err)
	}
	blocked := Admission{Layer: peerBefore.Project, ActorID: token, TokenID: token, Key: "unlock-forward-later-before", RequestID: "unlock-forward-later-before", Action: "endpoint_forward_create", ResourceKey: "box:" + peerBefore.Name, BoxUUID: peerBefore.UUID, Incarnation: peerBefore.Incarnation, ResourceKeys: []string{"box:" + peerBefore.UUID, "listener:tcp:127.0.0.1:18081"}}
	blocked = testNetworkForward(blocked, "tcp", "127.0.0.1", 18081, 18081)
	if _, err = s.AdmitScoped(ctx, blocked); err == nil {
		t.Fatal("unreleased leftover did not occupy the listener")
	}
	if _, err = s.UnlockUnknown(ctx, RecoveryRequest{Layer: box.Project, ActorID: token, TokenID: token, OriginalID: orig.ID, Key: "unlock-forward-release-key"}); err != nil {
		t.Fatal(err)
	}
	stopped, err := s.AdmitScoped(ctx, stop)
	if err != nil {
		t.Fatalf("unlocked UNKNOWN forward claim still fenced stop: %v", err)
	}
	if err = s.Claim(ctx, stopped.ID); err != nil {
		t.Fatal(err)
	}
	retained, err := s.PowerForwards(ctx, stopped.ID, box)
	if err != nil || len(retained) != 0 {
		t.Fatalf("unlocked leftover forward still blocked power retain: %+v %v", retained, err)
	}
	view, err := s.ReadActivity(ctx, ActivityQuery{Layer: box.Project, Requester: token, View: "issues", Limit: 20})
	if err != nil {
		t.Fatal(err)
	}
	for _, issue := range view.Issues {
		if issue.Reason == "FORWARD_DEPENDENCY" && issue.OperationID == orig.ID {
			t.Fatalf("unlocked UNKNOWN forward claim still listed as a blocker: %+v", view.Issues)
		}
	}
	got, err := s.Get(ctx, orig.ID)
	if err != nil || got.State != "UNKNOWN" {
		t.Fatalf("forward original changed: %+v %v", got, err)
	}
	peer, err := s.OwnedBox(ctx, box.Project, "11111111-1111-4111-8111-000000000002")
	if err != nil {
		t.Fatal(err)
	}
	later := Admission{Layer: peer.Project, ActorID: token, TokenID: token, Key: "unlock-forward-later-create", RequestID: "unlock-forward-later", Action: "endpoint_forward_create", ResourceKey: "box:" + peer.Name, BoxUUID: peer.UUID, Incarnation: peer.Incarnation, ResourceKeys: []string{"box:" + peer.UUID, "listener:tcp:127.0.0.1:18081"}}
	later = testNetworkForward(later, "tcp", "127.0.0.1", 18081, 18081)
	if _, err = s.AdmitScoped(ctx, later); err != nil {
		t.Fatalf("unlocked leftover still occupied the listener: %v", err)
	}
	var leftover string
	if err = s.db.QueryRowContext(ctx, `SELECT state FROM forward_claims WHERE operation_id=?`, orig.ID).Scan(&leftover); err != nil || leftover != "REVOKED" {
		t.Fatalf("later create did not retire historical leftover: %s %v", leftover, err)
	}
}

func TestUnlockUnknownForwardKeepsConfirmedPowerRetain(t *testing.T) {
	ctx := context.Background()
	s, box, token := n3ScopedOwnedFixture(t)
	confirmed := Admission{Layer: box.Project, ActorID: token, TokenID: token, Key: "unlock-forward-confirmed-key", RequestID: "unlock-forward-confirmed", Action: "endpoint_forward_create", ResourceKey: "box:" + box.Name, BoxUUID: box.UUID, Incarnation: box.Incarnation, ResourceKeys: []string{"box:" + box.UUID, "listener:tcp:127.0.0.1:18082"}}
	confirmed = testNetworkForward(confirmed, "tcp", "127.0.0.1", 18082, 18082)
	live, err := s.AdmitScoped(ctx, confirmed)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.Claim(ctx, live.ID); err != nil {
		t.Fatal(err)
	}
	if err = s.NativeAck(ctx, live.ID, "native-unlock-forward-confirmed"); err != nil {
		t.Fatal(err)
	}
	if err = s.FinalizeVerifiedForward(ctx, live.ID, true); err != nil {
		t.Fatal(err)
	}
	leftoverAdm := Admission{Layer: box.Project, ActorID: token, TokenID: token, Key: "unlock-forward-mixed-original", RequestID: "unlock-forward-mixed", Action: "endpoint_forward_create", ResourceKey: "box:" + box.Name, BoxUUID: box.UUID, Incarnation: box.Incarnation, ResourceKeys: []string{"box:" + box.UUID, "listener:tcp:127.0.0.1:18083"}}
	leftoverAdm = testNetworkForward(leftoverAdm, "tcp", "127.0.0.1", 18083, 18083)
	orig, err := s.AdmitScoped(ctx, leftoverAdm)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.Claim(ctx, orig.ID); err != nil {
		t.Fatal(err)
	}
	if err = s.Unknown(ctx, orig.ID, "DISPATCHING", "NEVER_SEEN_MIXED_FORWARD"); err != nil {
		t.Fatal(err)
	}
	if _, err = s.db.ExecContext(ctx, `UPDATE forward_claims SET state='PENDING' WHERE operation_id=?`, orig.ID); err != nil {
		t.Fatal(err)
	}
	if _, err = s.UnlockUnknown(ctx, RecoveryRequest{Layer: box.Project, ActorID: token, TokenID: token, OriginalID: orig.ID, Key: "unlock-forward-mixed-release"}); err != nil {
		t.Fatal(err)
	}
	stopRaw, _ := json.Marshal(map[string]string{"box_id": box.UUID})
	stopped, err := s.AdmitScoped(ctx, Admission{Layer: box.Project, ActorID: token, TokenID: token, Key: "unlock-forward-mixed-stop", RequestID: "unlock-forward-mixed-stop", Action: "box_stop", ResourceKey: "box:" + box.Name, BoxUUID: box.UUID, Incarnation: box.Incarnation, SafeIntent: stopRaw})
	if err != nil {
		t.Fatal(err)
	}
	if err = s.Claim(ctx, stopped.ID); err != nil {
		t.Fatal(err)
	}
	retained, err := s.PowerForwards(ctx, stopped.ID, box)
	if err != nil || len(retained) != 1 || retained[0].ForwardID != live.ID || retained[0].State != "CONFIRMED" {
		t.Fatalf("mixed retain set: %+v %v", retained, err)
	}
}
