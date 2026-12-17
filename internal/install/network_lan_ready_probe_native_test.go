package install

import (
	"context"
	"os"
	"testing"
)

// TestPR304KaLifecycleReadyProbe prints Ready outcome for Ka disproof scripts.
// Env: BOXWEAVE_PR304_LAN_READY_PROBE=1
// Optional: BOXWEAVE_PR304_LAN_C2=1 to exercise C2 Ready.
func TestPR304KaLifecycleReadyProbe(t *testing.T) {
	if os.Getenv("BOXWEAVE_PR304_LAN_READY_PROBE") != "1" {
		t.Skip("BOXWEAVE_PR304_LAN_READY_PROBE not set")
	}
	if os.Geteuid() != 0 {
		t.Fatal("root required")
	}
	ctx := context.Background()
	var (
		id  nativeEgressPolicyIdentity
		err error
	)
	mode := "A"
	if nativeLANC2Enabled() {
		mode = "C2"
		id, _, _, err = nativeLANLifecycleReadyC2(ctx)
	} else {
		id, _, _, err = nativeLANLifecycleReady(ctx)
	}
	if err != nil {
		t.Logf("KA_READY_PROBE_MODE=%s", mode)
		t.Logf("KA_READY_PROBE_FAIL=%v", err)
		t.Fatalf("ready refused: %v", err)
	}
	t.Logf("KA_READY_PROBE_MODE=%s", mode)
	t.Logf("KA_READY_PROBE_PASS identity=%s", id)
}
