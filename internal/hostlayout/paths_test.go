package hostlayout

import (
	"path/filepath"
	"strings"
	"testing"
)

func TestFixedLayoutRoots(t *testing.T) {
	if V1StateDir != "/var/lib/boxweave" || V1Ledger != V1StateDir+"/ledger.sqlite" ||
		V1ForwardFence != "/var/lib/boxweave-forward-upgrade-v1.json" {
		t.Fatal("published v1.6.0 paths changed")
	}
	if V2Root != V1StateDir || V2Ledger != V2StateDir+"/ledger.sqlite" ||
		V2HomeConfig != V2HomeDir+"/.config" {
		t.Fatal("inconsistent v2 paths")
	}
	roots := []string{V2StateDir, V2HomeDir, V2DeliveryDir, V2ScopedDir, V2BackupDir,
		V2UpgradeDir, V2MaintenanceDir, V2RetiredDir, V2SharesDir}
	seen := map[string]bool{}
	for _, root := range roots {
		if filepath.Dir(root) != V2Root || seen[root] {
			t.Fatalf("not a distinct direct child: %q", root)
		}
		seen[root] = true
	}
	for _, p := range []string{V2ForwardFence, V2ForwardCandidate, V2DowngradeSource, V2DowngradeHandoff} {
		if filepath.Dir(p) != V2UpgradeDir {
			t.Fatalf("wrong upgrade directory: %q", p)
		}
	}
	for _, p := range []string{V2NativeMigration, V2NativePrereq, V2NativeScriptlet,
		V2NativeScriptletLock, V2NativePeerGuard, V2NativeLANRouteGuard, V2NativePeerConntrackDir,
		V2NativePeerConntrackJournal, V2NativePeerConntrackLock, V2ScopedDrain,
		V2DrainCancellations, V2ScopedRetirement, V2OfflineRetirement, V2PurgeFence,
		V2UninstallAudit} {
		if !strings.HasPrefix(p, V2MaintenanceDir+"/") || filepath.Dir(p) != V2MaintenanceDir {
			t.Fatalf("wrong maintenance directory: %q", p)
		}
	}
}
