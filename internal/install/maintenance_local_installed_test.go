package install

import (
	"context"
	"fmt"
	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/native"
	"github.com/vanishs/boxweave/internal/state"
	"os"
	"os/exec"
	"testing"
	"time"
)

// Test-only acknowledged power original with intentionally omitted business
// finalization. The actual native ACK is required; this is not a historical
// fault reproduction and never a production recovery path.
func TestMaintenanceLocalInstalledFixture(t *testing.T) {
	lab := os.Getenv("BW_PR283_LOCAL_LAB")
	if lab != "pr276-fresh-uninstall-lab" && lab != "pr238-unified-fresh-lab" && lab != "pr276-bob-repeat-lab" {
		t.Skip("dedicated lab only")
	}
	host, e := os.Hostname()
	if e != nil || host != lab || os.Geteuid() != 1001 || exec.Command("systemctl", "is-active", "--quiet", "boxweave.service").Run() == nil {
		t.Fatal("wrong fixture or active controller")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 100*time.Second)
	defer cancel()
	const project = "user-1001"
	db, e := state.OpenExistingRecovery(nativePeerRootInstalledDB)
	if e != nil {
		t.Fatal(e)
	}
	defer db.Close()
	l, e := db.ReadNativeNetworkLedger(ctx, project)
	if e != nil || len(l.Boxes) != 2 || l.Unsettled != 0 {
		t.Fatal("wrong fixture inventory", e)
	}
	_, tok, e := db.IssueToken(ctx, time.Hour)
	if e != nil {
		t.Fatal(e)
	}
	n := native.Reader{Project: project, Socket: "/var/lib/incus/unix.socket.user"}
	for _, b := range l.Boxes {
		if !b.OriginalProof || (b.Name != "pr283-local-a" && b.Name != "pr283-local-b") {
			t.Fatal("wrong owned fixture")
		}
		a := state.Admission{Layer: project, ActorID: tok.ID, TokenID: tok.ID, Key: "pr283-fixture-" + b.Name, RequestID: "pr283-fixture-" + b.Name, Action: "box_stop", ResourceKey: "box:" + b.Name, BoxUUID: b.UUID, Incarnation: b.Incarnation, SafeIntent: []byte(fmt.Sprintf("{%q:%q,%q:30}", "box_id", b.UUID, "timeout_seconds"))}
		r, e := db.AdmitScoped(ctx, a)
		if e != nil || r.Duplicate {
			t.Fatal(r, e)
		}
		if e = db.Claim(ctx, r.ID); e != nil {
			t.Fatal(e)
		}
		ack, e := n.SetPower(ctx, b.Name, b.UUID, "stop")
		if e != nil {
			t.Fatal(e)
		}
		if e = db.NativeAck(ctx, r.ID, ack); e != nil {
			t.Fatal(e)
		}
		for {
			op, e := n.NativeOperation(ctx, ack)
			if e != nil {
				t.Fatal(e)
			}
			if op.StatusCode.IsFinal() {
				if op.StatusCode != api.Success {
					t.Fatal("native stop failed")
				}
				break
			}
			select {
			case <-ctx.Done():
				t.Fatal(ctx.Err())
			case <-time.After(100 * time.Millisecond):
			}
		}
		// Synthetic verification gap in an authorized isolated test; preserve
		// the real original ACK/claim and never edit an existing original.
		if e = db.Unknown(ctx, r.ID, "VERIFYING", "POSTCONDITION_UNVERIFIED"); e != nil {
			t.Fatal(e)
		}
		t.Logf("PR283_LOCAL_FIXTURE=%s %s %s", b.Name, r.ID, ack)
	}
}
