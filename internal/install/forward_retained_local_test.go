package install

import (
	"github.com/vanishs/boxweave/internal/state"
	"strings"
	"testing"
)

func TestForwardLocalReviewSet(t *testing.T) {
	a := ForwardLocalOriginal{ID: strings.Repeat("a", 32), SHA256: strings.Repeat("1", 64)}
	b := ForwardLocalOriginal{ID: strings.Repeat("b", 32), SHA256: strings.Repeat("2", 64)}
	r := ForwardUpgradeReview{Transition: "FORWARD", Pending: 2, RetainedLocal: []ForwardLocalOriginal{a, b}}
	if !forwardLocalReviewValid(r) {
		t.Fatal("valid local review rejected")
	}
	old := forwardReviewDigest(r)
	for _, bad := range []ForwardUpgradeReview{
		{Transition: "FORWARD", Pending: 1, RetainedLocal: []ForwardLocalOriginal{a, b}},
		{Transition: "FORWARD", Pending: 2, RetainedLocal: []ForwardLocalOriginal{b, a}},
		{Transition: "FORWARD", Pending: 2, RetainedLocal: []ForwardLocalOriginal{a, a}},
		{Transition: "EXACT_NOOP", Pending: 2, RetainedLocal: []ForwardLocalOriginal{a, b}},
		{Transition: "FORWARD", Pending: 2, RetainedLocal: []ForwardLocalOriginal{a, b}, RetainedUpdateID: a.ID},
	} {
		if forwardLocalReviewValid(bad) {
			t.Fatal("ambiguous review accepted", bad)
		}
	}
	r.RetainedLocal[0].SHA256 = strings.Repeat("3", 64)
	if old == forwardReviewDigest(r) {
		t.Fatal("review does not bind evidence")
	}
}

func TestForwardLocalLedgerCandidates(t *testing.T) {
	a, b := strings.Repeat("a", 32), strings.Repeat("b", 32)
	makeBox := func(uuid string) state.MaintenanceBox {
		return state.MaintenanceBox{UUID: uuid, Incarnation: uuid, CreateProof: true, BindingState: "PINNED"}
	}
	makeOriginal := func(id, uuid string) state.MaintenanceOriginal {
		return state.MaintenanceOriginal{ID: id, BoxUUID: uuid, Incarnation: uuid, State: "UNKNOWN", Claims: 1, ClaimProtection: "RETAINED", NativeReceipt: true}
	}
	l := state.MaintenanceLedger{Boxes: []state.MaintenanceBox{makeBox("box-a"), makeBox("box-b")}, Originals: []state.MaintenanceOriginal{makeOriginal(b, "box-b"), makeOriginal(a, "box-a")}}
	ids, e := forwardLocalIDs(l)
	if e != nil || len(ids) != 2 || ids[0] != a || ids[1] != b {
		t.Fatal(ids, e)
	}
	l.Originals[0].State = "RUNNING"
	if _, e = forwardLocalIDs(l); e == nil {
		t.Fatal("active original accepted")
	}
	l.Originals[0].State = "UNKNOWN"
	l.Boxes[0].BindingState = "UNPINNED"
	if _, e = forwardLocalIDs(l); e == nil {
		t.Fatal("unpinned box accepted")
	}
	l.Boxes[0].BindingState = "PINNED"
	l.Originals[0].BoxUUID = "box-a"
	l.Originals[0].Incarnation = "box-a"
	if _, e = forwardLocalIDs(l); e == nil {
		t.Fatal("shared box claim accepted")
	}
}

func TestP4bMigrationLocalReviewBindsExactSeals(t *testing.T) {
	r := ForwardUpgradeReview{Transition: "FORWARD", Pending: 1, SchemaRoute: []state.ForwardSchemaStep{{From: 8, To: 9}}, RetainedLocal: []ForwardLocalOriginal{{ID: strings.Repeat("a", 32), SHA256: strings.Repeat("b", 64), LedgerSHA256: strings.Repeat("c", 64)}}}
	if !forwardLocalReviewValid(r) {
		t.Fatal("valid migration local set refused")
	}
	digest := forwardReviewDigest(r)
	r.RetainedLocal[0].LedgerSHA256 = strings.Repeat("d", 64)
	if !forwardLocalReviewValid(r) || forwardReviewDigest(r) == digest {
		t.Fatal("ledger seal not bound")
	}
	r.RetainedLocal[0].LedgerSHA256 = ""
	if forwardLocalReviewValid(r) {
		t.Fatal("unsealed migration original")
	}
}
