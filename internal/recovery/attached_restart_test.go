package recovery

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"os"
	"path/filepath"
	"testing"
	"time"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/state"
)

func TestAttachedExecPersistedExitSettlesAfterReceiptExpiry(t *testing.T) {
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
	_, tok, err := st.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	if err = st.RegisterOwnedBox(ctx, bu, "layer", "owned", bu); err != nil {
		t.Fatal(err)
	}
	intent, _ := json.Marshal(struct {
		BoxID              string `json:"box_id"`
		GuestCommandDigest string `json:"guest_command_digest"`
		TimeoutMS          int    `json:"timeout_ms"`
		Mode               string `json:"mode,omitempty"`
	}{bu, "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", 0, "attached"})
	orig, err := st.Admit(ctx, state.Admission{Layer: "layer", ActorID: tok.ID, TokenID: tok.ID, Key: "attached-restart-original-01", RequestID: "attached", Action: "box_exec", ResourceKey: "box:owned", BoxUUID: bu, Incarnation: bu, SafeIntent: intent})
	if err != nil {
		t.Fatal(err)
	}
	if err = st.Claim(ctx, orig.ID); err != nil {
		t.Fatal(err)
	}
	if err = st.NativeAck(ctx, orig.ID, nu); err != nil {
		t.Fatal(err)
	}
	if err = st.SaveExecOutput(ctx, orig.ID, state.AttachedExecPath(orig.ID, "stdout"), state.AttachedExecPath(orig.ID, "stderr"), nil); err != nil {
		t.Fatal(err)
	}
	if err = st.Unknown(ctx, orig.ID, "VERIFYING", "PROCESS_RESTART_OR_LOST_ACK"); err != nil {
		t.Fatal(err)
	}
	w := known()
	w.opErr = api.StatusErrorf(http.StatusNotFound, "Operation not found")
	svc := Service{Store: st, Native: w, Layer: "layer"}
	got, err := svc.Inspect(ctx, orig.ID, "")
	if err != nil || got.View.Reason != "ORIGINAL_NATIVE_RECEIPT_UNAVAILABLE" {
		t.Fatalf("missing persisted exit settled: %+v %v", got.View, err)
	}
	exit := 137
	if err = st.SaveExecOutput(ctx, orig.ID, state.AttachedExecPath(orig.ID, "stdout"), state.AttachedExecPath(orig.ID, "stderr"), &exit); err != nil {
		t.Fatal(err)
	}
	got, err = svc.Inspect(ctx, orig.ID, "")
	if err != nil || got.View.Reason != "ORIGINAL_TERMINAL_POSTSTATE_VERIFIED" || got.View.GuestExitCode == nil || *got.View.GuestExitCode != 137 {
		t.Fatalf("persisted attached exit not settled: %+v %v", got.View, err)
	}
}

func TestPersistAttachedTerminalIfPresent(t *testing.T) {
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
	_, tok, err := st.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	if err = st.RegisterOwnedBox(ctx, bu, "layer", "owned", bu); err != nil {
		t.Fatal(err)
	}
	orig, err := st.Admit(ctx, state.Admission{Layer: "layer", ActorID: tok.ID, TokenID: tok.ID, Key: "attached-persist-original-01", RequestID: "persist", Action: "box_exec", ResourceKey: "box:owned", BoxUUID: bu, Incarnation: bu, SafeIntent: []byte(`{"mode":"attached"}`)})
	if err != nil {
		t.Fatal(err)
	}
	if err = st.Claim(ctx, orig.ID); err != nil {
		t.Fatal(err)
	}
	if err = st.NativeAck(ctx, orig.ID, nu); err != nil {
		t.Fatal(err)
	}
	if err = st.Unknown(ctx, orig.ID, "VERIFYING", "PROCESS_RESTART_OR_LOST_ACK"); err != nil {
		t.Fatal(err)
	}
	target, err := st.ReadRecoveryTarget(ctx, "layer", orig.ID)
	if err != nil {
		t.Fatal(err)
	}
	w := known()
	w.op.StatusCode = api.Success
	w.op.Metadata = map[string]any{"return": float64(143)}
	svc := Service{Store: st, Native: w, Layer: "layer"}
	if err = svc.PersistAttachedTerminalIfPresent(ctx, target); err != nil {
		t.Fatal(err)
	}
	out, err := st.ExecOutput(ctx, orig.ID)
	if err != nil || out.ExitCode == nil || *out.ExitCode != 143 || !state.IsAttachedExecPath(orig.ID, "stdout", out.StdoutPath) {
		t.Fatalf("terminal attached exit not persisted: %+v %v", out, err)
	}
}

func TestPersistAttachedTerminalRejectsMismatchAndRetriesTransientRead(t *testing.T) {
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
	_, tok, err := st.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	if err = st.RegisterOwnedBox(ctx, bu, "layer", "owned", bu); err != nil {
		t.Fatal(err)
	}
	orig, err := st.Admit(ctx, state.Admission{Layer: "layer", ActorID: tok.ID, TokenID: tok.ID, Key: "attached-persist-negative-01", RequestID: "persist-neg", Action: "box_exec", ResourceKey: "box:owned", BoxUUID: bu, Incarnation: bu, SafeIntent: []byte(`{"mode":"attached"}`)})
	if err != nil {
		t.Fatal(err)
	}
	if err = st.Claim(ctx, orig.ID); err != nil {
		t.Fatal(err)
	}
	if err = st.NativeAck(ctx, orig.ID, nu); err != nil {
		t.Fatal(err)
	}
	if err = st.Unknown(ctx, orig.ID, "VERIFYING", "PROCESS_RESTART_OR_LOST_ACK"); err != nil {
		t.Fatal(err)
	}
	target, err := st.ReadRecoveryTarget(ctx, "layer", orig.ID)
	if err != nil {
		t.Fatal(err)
	}
	w := known()
	w.op.StatusCode = api.Success
	w.op.Metadata = map[string]any{"return": float64(143)}
	svc := Service{Store: st, Native: w, Layer: "layer"}
	wrong := target
	wrong.UUID = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"
	if err = svc.PersistAttachedTerminalIfPresent(ctx, wrong); err == nil {
		t.Fatal("identity mismatch persisted")
	}
	if _, err = st.ExecOutput(ctx, orig.ID); err == nil {
		t.Fatal("mismatched persist wrote output")
	}
	w.opErr = errors.New("temporary native read failure")
	svc.Native = w
	if err = svc.PersistAttachedTerminalIfPresent(ctx, target); err == nil {
		t.Fatal("transient native read looked successful")
	}
	w.opErr = api.StatusErrorf(http.StatusNotFound, "Operation not found")
	svc.Native = w
	if err = svc.PersistAttachedTerminalIfPresent(ctx, target); err != nil {
		t.Fatalf("expired receipt treated as persist failure: %v", err)
	}
	w = known()
	w.op.StatusCode = api.Success
	w.op.Metadata = map[string]any{"return": float64(143)}
	svc.Native = w
	cancelled, cancel := context.WithCancel(ctx)
	cancel()
	if err = svc.PersistAttachedTerminalIfPresent(cancelled, target); err == nil {
		t.Fatal("cancelled persist looked successful")
	}
	if err = svc.PersistAttachedTerminalIfPresent(ctx, target); err != nil {
		t.Fatal(err)
	}
	if err = svc.PersistAttachedTerminalIfPresent(ctx, target); err != nil {
		t.Fatalf("repeated persist refused: %v", err)
	}
	out, err := st.ExecOutput(ctx, orig.ID)
	if err != nil || out.ExitCode == nil || *out.ExitCode != 143 {
		t.Fatalf("retry persist lost evidence: %+v %v", out, err)
	}
}
