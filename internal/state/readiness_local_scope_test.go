package state

import (
	"encoding/json"
	"errors"
	"testing"
	"time"
)

func TestP287ReadinessIndependentLocalOriginals(t *testing.T) {
	for _, mode := range []string{"independent", "same-target", "active", "extra-claim", "gc-name-alias", "gc-uuid-alias"} {
		t.Run(mode, func(t *testing.T) {
			ctx := t.Context()
			s, first, token := n3ScopedOwnedFixture(t)
			second, e := s.OwnedBox(ctx, first.Project, "11111111-1111-4111-8111-000000000002")
			mustUnknownTest(t, e)
			third, e := s.OwnedBox(ctx, first.Project, "11111111-1111-4111-8111-000000000003")
			mustUnknownTest(t, e)
			for i, box := range []OwnedBox{first, third} {
				a := unknownPowerAdmission(box, token, "p287-readiness-"+box.Name)
				r, e := s.AdmitScoped(ctx, a)
				mustUnknownTest(t, e)
				mustUnknownTest(t, s.Claim(ctx, r.ID))
				if i == 0 && mode == "active" {
					continue
				}
				if i == 0 {
					mustUnknownTest(t, s.Unknown(ctx, r.ID, "DISPATCHING", "NO_NATIVE_OPERATION_RECEIPT"))
				} else {
					mustUnknownTest(t, s.NativeAck(ctx, r.ID, "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"))
					mustUnknownTest(t, s.Unknown(ctx, r.ID, "VERIFYING", "POSTCONDITION_UNVERIFIED"))
				}
				if i == 0 && (mode == "gc-name-alias" || mode == "gc-uuid-alias") {
					// A retained output-GC witness is not made independent
					// by an inconsistent historical UUID or native name.
					gcUUID, gcName := second.UUID, first.Name
					if mode == "gc-uuid-alias" {
						gcUUID, gcName = first.UUID, second.Name
					}
					_, e = s.db.Exec("INSERT INTO exec_output_gc(operation_id,stream,project,box_uuid,incarnation,name,native_operation_id,path,state,claimed_at) VALUES(?,'stdout',?,?,?,?,?,'fixture-out','REVIEW_REQUIRED',1)", r.ID, box.Project, gcUUID, gcUUID, gcName, "fixture-native")
					mustUnknownTest(t, e)
				}
				if i == 0 && mode == "extra-claim" {
					_, e = s.db.Exec("INSERT INTO operation_resource_claims(operation_id,layer,resource_key) VALUES(?,?,?)", r.ID, first.Project, "box:foreign")
					mustUnknownTest(t, e)
				}
			}
			target := second
			if mode == "same-target" {
				target = first
			}
			for _, checks := range [][]string{{"running"}, {"exec"}} {
				in := ReadinessIntent{BoxID: target.UUID, Checks: checks, TimeoutSeconds: 60}
				raw, _ := json.Marshal(in)
				a := unknownPowerAdmission(target, token, "p287-readiness-probe-"+checks[0])
				a.Action = ReadinessAction
				a.SafeIntent = raw
				r, e := s.AdmitScoped(ctx, a)
				mustUnknownTest(t, e)
				if checks[0] == "exec" {
					e = s.ClaimReadiness(ctx, r.ID)
				} else {
					sample := NewReadinessSample(in)
					sample.Running = "ready"
					sample.CheckedAt = time.Now().UnixNano()
					e = s.SaveReadiness(ctx, r.ID, "OBSERVING", "SUCCEEDED", "", sample)
				}
				if mode == "independent" {
					mustUnknownTest(t, e)
				} else if !errors.Is(e, ErrResourceLocked) {
					t.Fatalf("unproved scope allowed: %v", e)
				}
				if checks[0] == "running" && mode != "independent" {
					mustUnknownTest(t, s.SaveReadiness(ctx, r.ID, "OBSERVING", "FAILED", "TEST_FIXTURE_COMPLETE", NewReadinessSample(in)))
				}
			}
		})
	}
}

func TestP287AutomaticRecoveryIndependentLocalOriginals(t *testing.T) {
	ctx := t.Context()
	s, first, token := n3ScopedOwnedFixture(t)
	second, e := s.OwnedBox(ctx, first.Project, "11111111-1111-4111-8111-000000000002")
	mustUnknownTest(t, e)
	var targets []RecoveryTarget
	for i, box := range []OwnedBox{first, second} {
		a := unknownPowerAdmission(box, token, "p287-independent-auto-"+box.Name)
		r, e := s.AdmitScoped(ctx, a)
		mustUnknownTest(t, e)
		mustUnknownTest(t, s.Claim(ctx, r.ID))
		mustUnknownTest(t, s.NativeAck(ctx, r.ID, []string{"aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee", "aaaaaaaa-bbbb-4ccc-8ddd-ffffffffffff"}[i]))
		mustUnknownTest(t, s.Unknown(ctx, r.ID, "VERIFYING", "POSTCONDITION_UNVERIFIED"))
		o, e := s.ReadRecoveryTarget(ctx, box.Project, r.ID)
		mustUnknownTest(t, e)
		targets = append(targets, o)
	}
	ids, e := s.AutomaticRecoveryCandidates(ctx, first.Project, "", time.Now().Add(time.Minute), 8)
	mustUnknownTest(t, e)
	if len(ids) != 2 {
		t.Fatal(ids)
	}
	firstResult, e := s.CommitAutomaticRecovery(ctx, targets[0], recoverProofWithPin(targets[0]))
	mustUnknownTest(t, e)
	other, e := s.Get(ctx, targets[1].ID)
	mustUnknownTest(t, e)
	if other.State != "UNKNOWN" {
		t.Fatal(other)
	}
	_, e = s.CommitAutomaticRecovery(ctx, targets[1], recoverProofWithPin(targets[1]))
	mustUnknownTest(t, e)
	replay, e := s.CommitAutomaticRecovery(ctx, targets[0], recoverProofWithPin(targets[0]))
	mustUnknownTest(t, e)
	if !replay.Receipt.Duplicate || replay.Receipt.ID != firstResult.Receipt.ID {
		t.Fatal(replay)
	}
}
