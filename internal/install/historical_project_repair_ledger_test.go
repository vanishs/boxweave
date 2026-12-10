package install

import (
	"errors"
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
