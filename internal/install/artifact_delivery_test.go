package install

import (
	"github.com/vanishs/boxweave/internal/endpoint"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestDeliveryUnitCanonicalTransition(t *testing.T) {
	p := Plan{User: "boxweave", StateDir: "/var/lib/boxweave/state", BinaryPath: "/usr/local/bin/boxweave", Project: "user-1001", Socket: "/var/lib/incus/unix.socket.user"}
	old, newUnit := legacyDeliveryUnit(p), unit(p)
	if old == newUnit || strings.Replace(newUnit, " -"+deliveryRoot+" "+endpoint.HostSocketDir, "", 1) != old {
		t.Fatal("unit has unrelated changes")
	}
	r := ForwardUpgradeReview{Transition: "FORWARD", UnitSHA256: legacyDeliveryUnitSHA(p), DeliveryUnitSHA256: deliveryUnitSHA(p)}
	r.Target.Build.ArtifactHostDelivery = true
	if !deliveryUnitTransitionValid(p, r) {
		t.Fatal("canonical migration refused")
	}
	digest := forwardReviewDigest(r)
	copy := r
	copy.DeliveryUnitSHA256 = ""
	if deliveryUnitTransitionValid(p, copy) || digest == forwardReviewDigest(copy) {
		t.Fatal("target unit not bound")
	}
	copy = r
	copy.DeliveryUnitSHA256 = strings.Repeat("a", 64)
	if deliveryUnitTransitionValid(p, copy) {
		t.Fatal("arbitrary target unit accepted")
	}
	m := forwardTargetManifest(ForwardUpgradeReceipt{Review: r, SourceManifest: Manifest{UnitSHA256: r.UnitSHA256}})
	if m.UnitSHA256 != r.DeliveryUnitSHA256 {
		t.Fatal("manifest did not follow unit")
	}
}
func TestDeliveryDirectoryPreservesAndRefusesConflict(t *testing.T) {
	if os.Geteuid() != 0 {
		t.Skip("root-only installer fixture")
	}
	path := filepath.Join(t.TempDir(), "delivery")
	const uid, gid = 1001, 1001
	if err := ensureDeliveryDirectory(path, uid, gid); err != nil {
		t.Fatal(err)
	}
	output := filepath.Join(path, "retained.bin")
	if err := os.WriteFile(output, []byte("retained"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := ensureDeliveryDirectory(path, uid, gid); err != nil {
		t.Fatal(err)
	}
	got, err := os.ReadFile(output)
	if err != nil || string(got) != "retained" {
		t.Fatal("data changed", err)
	}
	if err = os.Chmod(path, 0755); err != nil {
		t.Fatal(err)
	}
	if err = ensureDeliveryDirectory(path, uid, gid); err == nil {
		t.Fatal("accepted unsafe mode")
	}
	st, err := os.Stat(path)
	if err != nil || st.Mode().Perm() != 0755 {
		t.Fatal("changed conflicting mode", err)
	}
	alias := path + ".alias"
	if err = os.Symlink(path, alias); err != nil {
		t.Fatal(err)
	}
	if err = ensureDeliveryDirectory(alias, uid, gid); err == nil {
		t.Fatal("accepted symlink")
	}
}
