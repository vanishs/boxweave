package install

import (
	"context"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestPR304P26DiagnosticAbsentIsLegacy(t *testing.T) {
	got := observeDiagnosticLANEgressAt(context.Background(), filepath.Join(t.TempDir(), "missing"), uint32(os.Geteuid()))
	if got.State != "ABSENT" || got.Identity != string(nativeEgressPolicyLegacyBlockedRangesV1) {
		t.Fatalf("absent topology must report legacy identity: %+v", got)
	}
	id, err := nativeLANEgressSelectVerifier(filepath.Join(t.TempDir(), "missing2"), uint32(os.Geteuid()))
	if err != nil || id != nativeEgressPolicyLegacyBlockedRangesV1 {
		t.Fatalf("select verifier absent: %v %v", id, err)
	}
}

func TestPR304P26DiagnosticPresentTopologyAndTamper(t *testing.T) {
	fence, guard := pr304LANWriterPlans(t)
	uid := uint32(os.Geteuid())
	dir := filepath.Join(t.TempDir(), "lan-diag")
	p := pr304LANInstalledPolicy(t, fence, guard)
	if err := nativeLANInstalledPolicyStoreAt(dir, uid, p); err != nil {
		t.Fatal(err)
	}
	got := observeDiagnosticLANEgressAt(context.Background(), dir, uid)
	if got.State != "OBSERVED" || got.Identity != string(nativeEgressPolicyTopologyLANV1) {
		t.Fatalf("present topology observation: %+v", got)
	}
	// Non-root workspaces cannot witness live nft; kernel may be unverified.
	if got.Kernel != "ROOT_AUTHORITY_REQUIRED" && got.Kernel != "UNVERIFIED" && got.Kernel != "OBSERVED" && got.Kernel != "NOT_CHECKED" {
		t.Fatalf("unexpected kernel observation: %+v", got)
	}
	id, err := nativeLANEgressSelectVerifier(dir, uid)
	if err != nil || id != nativeEgressPolicyTopologyLANV1 {
		t.Fatalf("select verifier topology: %v %v", id, err)
	}
	// Tamper by truncating the durable file must fail closed, not guess.
	path := nativeLANInstalledPolicyPathAt(dir)
	if err := os.WriteFile(path, []byte("{"), 0600); err != nil {
		t.Fatal(err)
	}
	bad := observeDiagnosticLANEgressAt(context.Background(), dir, uid)
	if bad.State != "UNSAFE" || !strings.Contains(bad.Reason, "UNTRUSTED") {
		t.Fatalf("tampered policy must be UNSAFE: %+v", bad)
	}
	if _, err := nativeLANEgressSelectVerifier(dir, uid); err == nil {
		t.Fatal("tampered policy selected a verifier")
	}
}
