package install

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestP4aActivationLedgerPreflight(t *testing.T) {
	m := Manifest{Project: "user-1001", ScopedPeerMode: nativePeerFreshMode, RestartRequired: true, BinarySHA256: "binary", UnitSHA256: "unit"}
	ready := StageRecoveryReview{Project: m.Project, State: "STAGED", Next: "INSTALL_ACTIVATE", BinarySHA256: m.BinarySHA256, UnitSHA256: m.UnitSHA256}
	path := filepath.Join(t.TempDir(), "ledger.sqlite")
	if e := activationLedgerPreflight(path, m, func() StageRecoveryReview { return ready }); e != nil {
		t.Fatal(e)
	}
	for _, change := range []func(*StageRecoveryReview){
		func(r *StageRecoveryReview) { r.State = "BLOCKED" },
		func(r *StageRecoveryReview) { r.Project = "foreign" },
		func(r *StageRecoveryReview) { r.BinarySHA256 = "different" },
		func(r *StageRecoveryReview) { r.UnitSHA256 = "different" },
		func(r *StageRecoveryReview) { r.MissingArtifacts = []string{"quarantine_receipt"} },
	} {
		r := ready
		change(&r)
		if e := activationLedgerPreflight(path, m, func() StageRecoveryReview { return r }); e == nil {
			t.Fatal("unverified missing ledger", r)
		}
	}
	blocked := ready
	blocked.State = "BLOCKED"
	blocked.Reason = "STAGE_NATIVE_GUARD_OR_SCOPE_DRIFT"
	if e := activationLedgerPreflight(path, m, func() StageRecoveryReview { return blocked }); e == nil || !strings.Contains(e.Error(), "stage_reason="+blocked.Reason) {
		t.Fatal("missing exact original stage diagnostic", e)
	}
	m.RestartRequired = false
	if e := activationLedgerPreflight(path, m, func() StageRecoveryReview { t.Fatal("non-fresh activation observed empty stage"); return ready }); e == nil {
		t.Fatal("initialized installed missing ledger")
	}
	if e := os.WriteFile(path, []byte("fixture original"), 0600); e != nil {
		t.Fatal(e)
	}
	if e := activationLedgerPreflight(path, m, func() StageRecoveryReview { t.Fatal("existing ledger sent to fresh initializer"); return ready }); e != nil {
		t.Fatal(e)
	}
	if got, e := os.ReadFile(path); e != nil || string(got) != "fixture original" {
		t.Fatal(string(got), e)
	}
}
