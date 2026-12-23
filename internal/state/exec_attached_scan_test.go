package state

import (
	"context"
	"fmt"
	"testing"
	"time"
)

func admitUnknownExec(t *testing.T, st *Store, token Token, project, key, intent, nativeID string) string {
	t.Helper()
	ctx := context.Background()
	r, err := st.Admit(ctx, Admission{
		Layer: project, ActorID: token.ID, TokenID: token.ID,
		Key: key, RequestID: key, Action: "box_exec", SafeIntent: []byte(intent),
	})
	if err != nil {
		t.Fatal(err)
	}
	if err = st.Claim(ctx, r.ID); err != nil {
		t.Fatal(err)
	}
	if err = st.NativeAck(ctx, r.ID, nativeID); err != nil {
		t.Fatal(err)
	}
	if err = st.Unknown(ctx, r.ID, "VERIFYING", "PROCESS_RESTART_OR_LOST_ACK"); err != nil {
		t.Fatal(err)
	}
	return r.ID
}

func TestAttachedUnknownScanIgnoresRecordedBacklog(t *testing.T) {
	ctx := context.Background()
	st := newStore(t)
	_, token, err := st.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	const project = "user-scan"
	for i := 0; i < 32; i++ {
		admitUnknownExec(t, st, token, project, fmt.Sprintf("recorded-unknown-backlog-%02d", i), `{}`, fmt.Sprintf("recorded-native-%02d", i))
	}
	attached := admitUnknownExec(t, st, token, project, "attached-unknown-after-recorded", `{"mode":"attached"}`, "attached-native-hidden")
	ids, err := st.UnknownAttachedExecIDs(ctx, project, 32)
	if err != nil || len(ids) != 1 || ids[0] != attached {
		t.Fatalf("recorded backlog hid attached original: %v %v", ids, err)
	}
	n, err := st.CountUnknownAttachedExec(ctx, project, false)
	if err != nil || n != 1 {
		t.Fatalf("attached count %d %v", n, err)
	}
}

func TestAttachedUnknownScanWalksMoreThanOnePage(t *testing.T) {
	ctx := context.Background()
	st := newStore(t)
	_, token, err := st.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	const project = "user-scan"
	want := map[string]bool{}
	for i := 0; i < 40; i++ {
		id := admitUnknownExec(t, st, token, project, fmt.Sprintf("attached-unknown-page-%02d-xxxx", i), `{"mode":"attached"}`, fmt.Sprintf("attached-native-%02d", i))
		want[id] = true
	}
	seen := map[string]bool{}
	after := ""
	for pass := 0; pass < 3; pass++ {
		ids, err := st.ScanUnknownAttachedExecIDs(ctx, project, after, 32, true)
		if err != nil {
			t.Fatal(err)
		}
		if len(ids) == 0 {
			after = ""
			continue
		}
		for _, id := range ids {
			if !want[id] {
				t.Fatalf("unexpected id %s", id)
			}
			seen[id] = true
		}
		after = ids[len(ids)-1]
		if len(ids) < 32 {
			after = ""
		}
	}
	if len(seen) != 40 {
		t.Fatalf("starved attached originals: saw %d", len(seen))
	}
}

func TestAttachedUnknownScanPrefersUncapturedEvidence(t *testing.T) {
	ctx := context.Background()
	st := newStore(t)
	_, token, err := st.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	const project = "user-scan"
	var captured []string
	for i := 0; i < 32; i++ {
		id := admitUnknownExec(t, st, token, project, fmt.Sprintf("attached-captured-%02d-xxxx", i), `{"mode":"attached"}`, fmt.Sprintf("attached-cap-%02d", i))
		exit := 0
		if err = st.SaveExecOutput(ctx, id, AttachedExecPath(id, "stdout"), AttachedExecPath(id, "stderr"), &exit); err != nil {
			t.Fatal(err)
		}
		captured = append(captured, id)
	}
	uncaptured := admitUnknownExec(t, st, token, project, "attached-uncaptured-tail-0001", `{"mode":"attached"}`, "attached-uncaptured")
	ids, err := st.ScanUnknownAttachedExecIDs(ctx, project, "", 32, true)
	if err != nil || len(ids) != 1 || ids[0] != uncaptured {
		t.Fatalf("captured evidence hid uncaptured original: %v %v", ids, err)
	}
	n, err := st.CountUnknownAttachedExec(ctx, project, true)
	if err != nil || n != 1 {
		t.Fatalf("uncaptured count %d %v", n, err)
	}
	_ = captured
}

func TestSaveExecOutputRefusesNilAndConflictingRewrite(t *testing.T) {
	ctx := context.Background()
	st := newStore(t)
	_, token, err := st.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	r, err := st.Admit(ctx, Admission{
		Layer: "user-scan", ActorID: token.ID, TokenID: token.ID,
		Key: "attached-output-rewrite-0001", RequestID: "rewrite",
		Action: "box_exec", SafeIntent: []byte(`{"mode":"attached"}`),
	})
	if err != nil {
		t.Fatal(err)
	}
	stdout, stderr := AttachedExecPath(r.ID, "stdout"), AttachedExecPath(r.ID, "stderr")
	if err = st.SaveExecOutput(ctx, r.ID, stdout, stderr, nil); err != nil {
		t.Fatal(err)
	}
	exit := 143
	if err = st.SaveExecOutput(ctx, r.ID, stdout, stderr, &exit); err != nil {
		t.Fatal(err)
	}
	if err = st.SaveExecOutput(ctx, r.ID, stdout, stderr, &exit); err != nil {
		t.Fatalf("repeated same exit refused: %v", err)
	}
	if err = st.SaveExecOutput(ctx, r.ID, stdout, stderr, nil); err == nil {
		t.Fatal("nil rewrite erased recorded exit")
	}
	other := 0
	if err = st.SaveExecOutput(ctx, r.ID, stdout, stderr, &other); err == nil {
		t.Fatal("conflicting exit overwrite accepted")
	}
	out, err := st.ExecOutput(ctx, r.ID)
	if err != nil || out.ExitCode == nil || *out.ExitCode != 143 {
		t.Fatalf("terminal evidence lost: %+v %v", out, err)
	}
}

func TestSaveAttachedExecTerminalBindsOriginalIdentity(t *testing.T) {
	ctx := context.Background()
	st := newStore(t)
	_, token, err := st.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	const uuid = "87654321-4321-4abc-8def-abcdef012345"
	r, err := st.Admit(ctx, Admission{
		Layer: "user-scan", ActorID: token.ID, TokenID: token.ID,
		Key: "attached-terminal-identity-01", RequestID: "identity",
		Action: "box_exec", ResourceKey: "box:owned", BoxUUID: uuid, Incarnation: uuid,
		SafeIntent: []byte(`{"mode":"attached"}`),
	})
	if err != nil {
		t.Fatal(err)
	}
	if err = st.Claim(ctx, r.ID); err != nil {
		t.Fatal(err)
	}
	if err = st.NativeAck(ctx, r.ID, "12345678-1234-4abc-8def-123456789abc"); err != nil {
		t.Fatal(err)
	}
	if err = st.Unknown(ctx, r.ID, "VERIFYING", "PROCESS_RESTART_OR_LOST_ACK"); err != nil {
		t.Fatal(err)
	}
	if err = st.SaveAttachedExecTerminal(ctx, "user-scan", r.ID, "12345678-1234-4abc-8def-123456789abc", "other-uuid", uuid, 9); err == nil {
		t.Fatal("mismatched UUID wrote terminal evidence")
	}
	if err = st.SaveAttachedExecTerminal(ctx, "user-other", r.ID, "12345678-1234-4abc-8def-123456789abc", uuid, uuid, 9); err == nil {
		t.Fatal("mismatched project wrote terminal evidence")
	}
	if _, err = st.ExecOutput(ctx, r.ID); err == nil {
		t.Fatal("identity mismatch left output evidence")
	}
	if err = st.SaveAttachedExecTerminal(ctx, "user-scan", r.ID, "12345678-1234-4abc-8def-123456789abc", uuid, uuid, 9); err != nil {
		t.Fatal(err)
	}
	cancelled, cancel := context.WithCancel(ctx)
	cancel()
	if err = st.SaveAttachedExecTerminal(cancelled, "user-scan", r.ID, "12345678-1234-4abc-8def-123456789abc", uuid, uuid, 9); err == nil {
		t.Fatal("cancelled persist looked successful")
	}
	out, err := st.ExecOutput(ctx, r.ID)
	if err != nil || out.ExitCode == nil || *out.ExitCode != 9 {
		t.Fatalf("committed terminal evidence lost after cancelled retry: %+v %v", out, err)
	}
}
