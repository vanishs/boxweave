package control

import (
	"context"
	"fmt"
	"os"
	"path/filepath"
	"testing"
	"time"

	"github.com/vanishs/boxweave/internal/native"
	"github.com/vanishs/boxweave/internal/state"
)

func TestAttachedRecoveryScanWalksCapturedAndUncapturedPages(t *testing.T) {
	ctx := context.Background()
	dir := t.TempDir()
	if err := os.Chmod(dir, 0700); err != nil {
		t.Fatal(err)
	}
	st, err := state.Open(filepath.Join(dir, "ledger.sqlite"))
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { st.Close() })
	_, token, err := st.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	const project = "user-scan"
	want := map[string]bool{}
	for i := 0; i < 33; i++ {
		r, e := st.Admit(ctx, state.Admission{
			Layer: project, ActorID: token.ID, TokenID: token.ID,
			Key: fmt.Sprintf("attached-scan-page-%02d-xxxx", i), RequestID: fmt.Sprintf("scan-%02d", i),
			Action: "box_exec", SafeIntent: []byte(`{"mode":"attached"}`),
		})
		if e != nil {
			t.Fatal(e)
		}
		if e = st.Claim(ctx, r.ID); e != nil {
			t.Fatal(e)
		}
		if e = st.NativeAck(ctx, r.ID, fmt.Sprintf("native-scan-%02d", i)); e != nil {
			t.Fatal(e)
		}
		if e = st.Unknown(ctx, r.ID, "VERIFYING", "PROCESS_RESTART_OR_LOST_ACK"); e != nil {
			t.Fatal(e)
		}
		want[r.ID] = true
		if i < 32 {
			exit := 0
			if e = st.SaveExecOutput(ctx, r.ID, state.AttachedExecPath(r.ID, "stdout"), state.AttachedExecPath(r.ID, "stderr"), &exit); e != nil {
				t.Fatal(e)
			}
		}
	}
	svc := &Service{Store: st, Native: native.Reader{Project: project}}
	first := svc.nextAttachedExecScanPage(ctx, true)
	if len(first) != 1 || !want[first[0]] {
		t.Fatalf("uncaptured page %v", first)
	}
	seen := map[string]bool{first[0]: true}
	for i := 0; i < 3; i++ {
		page := svc.nextAttachedExecScanPage(ctx, false)
		for _, id := range page {
			seen[id] = true
		}
	}
	if len(seen) != 33 {
		t.Fatalf("scan wrap missed originals: %d", len(seen))
	}
}
