package install

import (
	"strings"
	"testing"

	"github.com/vanishs/boxweave/internal/state"
)

func TestForwardRetainedUpdateReview(t *testing.T) {
	id := strings.Repeat("a", 32)
	uuid := "11111111-1111-4111-8111-111111111111"
	o := state.MaintenanceOriginal{ID: id, Action: "box_update", State: "UNKNOWN", NativeReceipt: true, Claims: 1, ClaimProtection: "RETAINED", BoxUUID: uuid, Incarnation: uuid}
	b := state.MaintenanceBox{UUID: uuid, Incarnation: uuid, CreateProof: true, BindingState: "PINNED"}
	l := state.MaintenanceLedger{Originals: []state.MaintenanceOriginal{o}, Boxes: []state.MaintenanceBox{b}}
	if !forwardRetainableUpdate(l, id) || forwardRetainableUpdate(l, "") {
		t.Fatal("exact retained Update not recognized")
	}
	for _, edit := range []func(*state.MaintenanceOriginal){
		func(v *state.MaintenanceOriginal) { v.State = "RUNNING" },
		func(v *state.MaintenanceOriginal) { v.Action = "box_delete" },
		func(v *state.MaintenanceOriginal) { v.Claims = 2 },
		func(v *state.MaintenanceOriginal) { v.NativeReceipt = false },
		func(v *state.MaintenanceOriginal) { v.ClaimProtection = "REVIEWED_RELEASED" },
		func(v *state.MaintenanceOriginal) { v.Incarnation = "other" },
	} {
		x := o
		edit(&x)
		l.Originals = []state.MaintenanceOriginal{x}
		if forwardRetainableUpdate(l, id) {
			t.Fatal("unproved original accepted", x)
		}
	}
	l.Originals = []state.MaintenanceOriginal{o, o}
	if forwardRetainableUpdate(l, id) {
		t.Fatal("multiple originals accepted")
	}
	l.Originals = []state.MaintenanceOriginal{o}
	l.Boxes[0].BindingState = "MISSING"
	if forwardRetainableUpdate(l, id) {
		t.Fatal("unpinned Box accepted")
	}
	r := ForwardUpgradeReview{RetainedUpdateID: id, RetainedUpdateSHA: strings.Repeat("c", 64)}
	before := forwardReviewDigest(r)
	r.RetainedUpdateSHA = strings.Repeat("d", 64)
	if forwardReviewDigest(r) == before {
		t.Fatal("review does not bind retained update proof")
	}
}
