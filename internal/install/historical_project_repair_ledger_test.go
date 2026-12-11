package install

import (
	"context"
	"errors"
	"strings"
	"testing"

	"github.com/vanishs/boxweave/internal/state"
)

func TestHistoricalProjectRepairLedgerWitness(t *testing.T) {
	released := state.MaintenanceOriginal{
		ID: "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", Action: "box_update",
		State: "UNKNOWN", ClaimProtection: "REVIEWED_RELEASED", Claims: 1,
		NativeReceipt: true, ReviewedContainedUpdate: true,
	}
	l := state.MaintenanceLedger{Project: "user-1001", Originals: []state.MaintenanceOriginal{released}}
	digest, err := historicalProjectRepairLedgerWitness(l, nil)
	if err != nil || digest == "" {
		t.Fatal("reviewed release not recognized", err)
	}
	empty, err := historicalProjectRepairLedgerWitness(state.MaintenanceLedger{Project: l.Project}, nil)
	if err != nil || empty == digest {
		t.Fatal("historical original missing from digest", err)
	}
	changed := l
	changed.Originals = []state.MaintenanceOriginal{released}
	changed.Originals[0].ID = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
	next, err := historicalProjectRepairLedgerWitness(changed, nil)
	if err != nil || next == digest {
		t.Fatal("reviewed history change not bound", err)
	}
	for _, tc := range []struct {
		name string
		edit func(*state.MaintenanceLedger)
		want string
	}{
		{"unproved release", func(l *state.MaintenanceLedger) { l.Originals[0].ReviewedContainedUpdate = false }, "PROJECT_REPAIR_HISTORICAL_LEDGER_UNSETTLED"},
		{"retained claim", func(l *state.MaintenanceLedger) { l.Originals[0].ClaimProtection = "RETAINED" }, "PROJECT_REPAIR_HISTORICAL_LEDGER_UNSETTLED"},
		{"missing native receipt", func(l *state.MaintenanceLedger) { l.Originals[0].NativeReceipt = false }, "PROJECT_REPAIR_HISTORICAL_LEDGER_UNSETTLED"},
		{"multiple claims", func(l *state.MaintenanceLedger) { l.Originals[0].Claims = 2 }, "PROJECT_REPAIR_HISTORICAL_LEDGER_UNSETTLED"},
		{"different action", func(l *state.MaintenanceLedger) { l.Originals[0].Action = "box_create" }, "PROJECT_REPAIR_HISTORICAL_LEDGER_UNSETTLED"},
		{"admitted original", func(l *state.MaintenanceLedger) {
			l.Originals = append(l.Originals, state.MaintenanceOriginal{Action: "box_exec", State: "ADMITTED"})
		}, "PROJECT_REPAIR_HISTORICAL_LEDGER_UNSETTLED"},
		{"foreign rows", func(l *state.MaintenanceLedger) { l.ForeignRows = 1 }, "PROJECT_REPAIR_HISTORICAL_FOREIGN_ROWS"},
		{"orphan bindings", func(l *state.MaintenanceLedger) { l.OrphanBindings = 1 }, "PROJECT_REPAIR_HISTORICAL_ORPHAN_NETWORK_RECORDS"},
		{"orphan fences", func(l *state.MaintenanceLedger) { l.OrphanFences = 1 }, "PROJECT_REPAIR_HISTORICAL_ORPHAN_NETWORK_RECORDS"},
		{"legacy pending", func(l *state.MaintenanceLedger) { l.LegacyPending = []string{"pending"} }, "PROJECT_REPAIR_HISTORICAL_LEGACY_WORK_PENDING"},
		{"legacy compaction", func(l *state.MaintenanceLedger) { l.LegacyCompactions = []string{"pending"} }, "PROJECT_REPAIR_HISTORICAL_LEGACY_WORK_PENDING"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			candidate := l
			candidate.Originals = []state.MaintenanceOriginal{released}
			tc.edit(&candidate)
			got, err := historicalProjectRepairLedgerWitness(candidate, nil)
			if got != "" || err == nil || err.Error() != tc.want {
				t.Fatalf("digest=%q error=%v want=%s", got, err, tc.want)
			}
		})
	}
	if got, err := historicalProjectRepairLedgerWitness(l, errors.New("private ledger path")); got != "" || err == nil || err.Error() != "PROJECT_REPAIR_HISTORICAL_LEDGER_READ_UNVERIFIED" {
		t.Fatal("read failure not classified safely", got, err)
	}
}

func TestP4aRepairHistoryProjection(t *testing.T) {
	closed := state.MaintenanceOriginal{ID: "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", Action: "box_start", State: "UNKNOWN", ClaimProtection: "REVIEWED_RELEASED", Claims: 1, ReviewedLocalClosure: true}
	ledger := state.MaintenanceLedger{Project: "user-1001", Originals: []state.MaintenanceOriginal{closed}}
	before, e := historicalProjectRepairLedgerWitness(ledger, nil)
	if e != nil || before == "" || len(projectRepairBlockingOriginals(ledger)) != 0 {
		t.Fatal(before, e)
	}
	for _, change := range []func(*state.MaintenanceOriginal){
		func(o *state.MaintenanceOriginal) { o.ReviewedLocalClosure = false },
		func(o *state.MaintenanceOriginal) { o.ClaimProtection = "RETAINED" },
		func(o *state.MaintenanceOriginal) { o.Claims = 2 },
		func(o *state.MaintenanceOriginal) { o.Action = "box_peer_set" },
		func(o *state.MaintenanceOriginal) { o.State = "VERIFYING" },
	} {
		o := closed
		change(&o)
		ledger.Originals = []state.MaintenanceOriginal{o}
		if len(projectRepairBlockingOriginals(ledger)) != 1 {
			t.Fatal("unproved history excluded", o)
		}
		if _, e = historicalProjectRepairLedgerWitness(ledger, nil); e == nil {
			t.Fatal("unproved historical repair", o)
		}
	}
}

func TestP4aRetainedLocalNativeWitness(t *testing.T) {
	box := "11111111-1111-4111-8111-000000000001"
	id := strings.Repeat("a", 32)
	target := state.RecoveryTarget{ID: id, Layer: "user-1001", State: "UNKNOWN", UUID: box, Incarnation: box}
	l := state.MaintenanceLedger{Project: target.Layer, Originals: []state.MaintenanceOriginal{{ID: id, Action: "box_start", State: "UNKNOWN", Claims: 1, BoxUUID: box, Incarnation: box, ClaimProtection: "RETAINED"}}, RepairLocalOriginals: []state.MaintenanceLocalOriginal{{Original: state.DiagnosticOriginal{Target: target, Digest: strings.Repeat("b", 64)}, Impact: state.ImpactBoxLocal}}}
	observe := func(context.Context, state.RecoveryTarget) (string, error) { return strings.Repeat("c", 64), nil }
	d, e := projectRepairLocalWitness(t.Context(), l, l.Originals, observe)
	if e != nil || len(d) != 64 {
		t.Fatal(d, e)
	}
	other, e := projectRepairLocalWitness(t.Context(), l, l.Originals, func(context.Context, state.RecoveryTarget) (string, error) { return strings.Repeat("d", 64), nil })
	if e != nil || other == d {
		t.Fatal("native drift unbound", other, e)
	}
	if _, e = projectRepairLocalWitness(t.Context(), l, l.Originals, func(context.Context, state.RecoveryTarget) (string, error) { return "", errors.New("native running") }); e == nil {
		t.Fatal("unproved native accepted")
	}
	l.Originals[0].ClaimProtection = "REVIEWED_RELEASED"
	if _, e = projectRepairLocalWitness(t.Context(), l, l.Originals, observe); e == nil {
		t.Fatal("inconsistent retained set")
	}
}
