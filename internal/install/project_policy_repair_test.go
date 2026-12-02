package install

import (
	"errors"
	"fmt"
	"reflect"
	"strings"
	"testing"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/state"
)

func TestPR211ProjectPolicySharedAndMinimal(t *testing.T) {
	base := api.ProjectPut{Description: "unchanged", Config: scopedProjectScope("incusbr-1001")}
	base.Config["user.unrelated"] = "keep"
	for k, v := range scopedProjectCapabilities() {
		base.Config[k] = v
	}
	delete(base.Config, "restricted.snapshots")
	delete(base.Config, "restricted.backups")
	settings, drift, unsafe := projectPolicySettings(base.Config, "incusbr-1001")
	if !drift || unsafe || len(settings) != 9 {
		t.Fatal(settings, drift, unsafe)
	}
	count := 0
	for _, s := range settings {
		if s.Repairable {
			count++
			if s.Present || s.Expected != "allow" {
				t.Fatal(s)
			}
		}
	}
	if count != 2 {
		t.Fatal(count)
	}
	after := nativePrepareProject(base)
	if after.Description != base.Description || after.Config["user.unrelated"] != "keep" || base.Config["restricted.snapshots"] != "" {
		t.Fatal(after)
	}
	_, drift, unsafe = projectPolicySettings(after.Config, "incusbr-1001")
	if drift || unsafe || !reflect.DeepEqual(after, nativePrepareProject(after)) {
		t.Fatal(after)
	}
	after.Config["restricted.networks.access"] = "foreign-bridge"
	_, drift, unsafe = projectPolicySettings(after.Config, "incusbr-1001")
	if !drift || !unsafe {
		t.Fatal("scope drift not distinguished")
	}
}

func TestPR211ProjectRepairJournalExactApproval(t *testing.T) {
	r := state.ProjectRepairRequest{Layer: "user-1001", ActorID: strings.Repeat("a", 32), TokenID: strings.Repeat("b", 32), Key: "pr211-journal-project-key", ReviewSHA256: strings.Repeat("c", 64)}
	rec := state.Receipt{ID: strings.Repeat("d", 32), TrackingID: strings.Repeat("e", 32)}
	h := strings.Repeat("f", 64)
	j := reviewedProjectRepairJournal{Schema: 1, Project: r.Layer, ReceiptID: rec.ID, TrackingID: rec.TrackingID, ActorID: r.ActorID, KeySHA256: nativePrepareStateDigest("project-repair-key-v1", r.Key), ReviewSHA256: r.ReviewSHA256, HostSHA256: h, GuardSHA256: h, IdentitySHA256: h, LedgerSHA256: h, InstalledSHA256: h, TagSHA256: h, BeforeSHA256: h, AfterSHA256: strings.Repeat("1", 64)}
	if !projectRepairJournalMatches(j, r, rec) {
		t.Fatal("exact reviewed journal refused")
	}
	rotated := r
	rotated.TokenID = strings.Repeat("9", 32)
	if !projectRepairJournalMatches(j, rotated, rec) {
		t.Fatal("same actor credential refresh changed durable approval")
	}
	for _, bad := range []state.ProjectRepairRequest{
		func() state.ProjectRepairRequest { x := r; x.ActorID = strings.Repeat("2", 32); return x }(),
		func() state.ProjectRepairRequest { x := r; x.ReviewSHA256 = h; return x }(),
		func() state.ProjectRepairRequest { x := r; x.Key = "pr211-different-project-key"; return x }(),
	} {
		if projectRepairJournalMatches(j, bad, rec) {
			t.Fatal("wrong reviewed tuple accepted")
		}
	}
	j.AfterSHA256 = j.BeforeSHA256
	if projectRepairJournalMatches(j, r, rec) {
		t.Fatal("no-op journal misrepresented as repair")
	}
}

func TestPR211ProjectPendingFailureClass(t *testing.T) {
	for _, code := range []string{"DISCARD_CREATE_CONFLICT_SCOPE_UNVERIFIED", "PROJECT_REPAIR_PENDING_NATIVE_IDLE_UNVERIFIED", "DISCARD_NATIVE_LEASE_REFERENCE"} {
		if got := projectRepairPendingFailureClass(errors.New(code)); got != code {
			t.Fatal(got)
		}
	}
	if got := projectRepairPendingFailureClass(errors.New("private native payload")); got != "PROJECT_REPAIR_PENDING_ORIGINAL_UNVERIFIED" {
		t.Fatal(got)
	}
}

func TestPR211ProjectRepairLedgerOpenFailureClass(t *testing.T) {
	for _, tc := range []struct {
		err  error
		want string
	}{
		{state.ErrDiagnosticMissing, "PROJECT_REPAIR_LEDGER_CAPTURE_MISSING"},
		{state.ErrDiagnosticUnsafe, "PROJECT_REPAIR_LEDGER_CAPTURE_IDENTITY_UNVERIFIED"},
		{state.ErrDiagnosticBusy, "PROJECT_REPAIR_LEDGER_CAPTURE_BUSY"},
		{state.ErrDiagnosticBound, "PROJECT_REPAIR_LEDGER_CAPTURE_LIMIT"},
		{state.ErrDiagnosticInvalid, "PROJECT_REPAIR_LEDGER_CAPTURE_SCHEMA_UNVERIFIED"},
		{errors.New("private ledger path or SQL payload"), "PROJECT_REPAIR_LEDGER_OPEN_UNVERIFIED"},
	} {
		if got := projectRepairLedgerOpenFailureClass(fmt.Errorf("private context: %w", tc.err)); got != tc.want {
			t.Fatalf("got %q, want %q", got, tc.want)
		}
	}
}
