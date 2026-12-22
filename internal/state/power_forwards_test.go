package state

import (
	"context"
	"errors"
	"testing"
)

func TestPowerForwardKeepsIdentityAndRejectsDrift(t *testing.T) {
	ctx := context.Background()
	s, a, _, _, target := n3OwnedCreateForRepair(t)
	box, err := s.OwnedBox(ctx, a.Layer, target.UUID)
	if err != nil {
		t.Fatal(err)
	}
	a.BoxUUID, a.Incarnation = box.UUID, box.Incarnation
	a.SafeIntent = []byte(`{"box_id":"` + box.UUID + `"}`)
	original := b5ForwardFixture(t, s, a, 24113)
	for _, action := range []string{"box_update", "box_restart", "box_rebuild"} {
		a.Action, a.Key = action, "retained-forward-fence-"+action
		if _, err = s.Admit(ctx, a); !errors.Is(err, ErrDependencyReview) {
			t.Fatalf("%s escaped dependency review: %v", action, err)
		}
	}
	for _, action := range []string{"box_stop", "box_start"} {
		a.Action, a.Key = action, "retained-forward-power-"+action
		r, e := s.Admit(ctx, a)
		if e != nil {
			t.Fatal(e)
		}
		if _, e = s.PowerForwards(ctx, r.ID, box); e == nil {
			t.Fatal("unclaimed power operation authorized")
		}
		mustUnknownTest(t, s.Claim(ctx, r.ID))
		check := func() {
			got, e := s.PowerForwards(ctx, r.ID, box)
			if e != nil || len(got) != 1 || got[0].ForwardID != original.ID || got[0].State != "CONFIRMED" {
				t.Fatal(got, e)
			}
		}
		check()
		mustUnknownTest(t, s.NativeAck(ctx, r.ID, rNative))
		check()
		if action == "box_stop" {
			mustUnknownTest(t, s.Verified(ctx, r.ID))
			continue
		}
		mustUnknownTest(t, s.Unknown(ctx, r.ID, "VERIFYING", "POWER_FORWARD_TEST"))
		rec, e := s.ReadRecoveryTarget(ctx, a.Layer, r.ID)
		if e != nil || rec.PowerForwardJSON == "" || rec.LifecyclePinStatus != "PINNED" {
			t.Fatal("missing forward recovery evidence", e, rec.LifecyclePinStatus)
		}
		_, e = s.db.Exec("UPDATE forward_claims SET state='REVOKED' WHERE forward_id=?", original.ID)
		mustUnknownTest(t, e)
		rec, e = s.ReadRecoveryTarget(ctx, a.Layer, r.ID)
		if e != nil || rec.LifecyclePinStatus != "CONFLICT" {
			t.Fatal("removed claim passed recovery", e, rec.LifecyclePinStatus)
		}
	}
}

func TestPowerForwardRejectsUntrustedClaim(t *testing.T) {
	for _, change := range []string{
		"state='UNKNOWN'", "state='PENDING'", "operation_id='other'",
		"listen_address='0.0.0.0'", "connect_port=8888", "native_device='other'",
		"incarnation='other'", "forward_id='bad'",
	} {
		t.Run(change, func(t *testing.T) {
			s, a, _, _, target := n3OwnedCreateForRepair(t)
			a.BoxUUID, a.Incarnation = target.UUID, target.UUID
			original := b5ForwardFixture(t, s, a, 24114)
			_, err := s.db.Exec("UPDATE forward_claims SET "+change+" WHERE forward_id=?", original.ID)
			mustUnknownTest(t, err)
			a.Action, a.Key = "box_stop", "reject-changed-power-forward"
			a.SafeIntent = []byte(`{"box_id":"` + target.UUID + `"}`)
			if _, err = s.Admit(t.Context(), a); !errors.Is(err, ErrDependencyReview) {
				t.Fatal("changed forward passed admission", err)
			}
		})
	}
}
