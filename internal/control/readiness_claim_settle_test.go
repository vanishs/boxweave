package control

import (
	"context"
	"encoding/json"
	"os"
	"path/filepath"
	"testing"
	"time"

	"github.com/vanishs/boxweave/internal/state"
)

func TestSettleReadinessClaimFailureUsesDurableState(t *testing.T) {
	ctx := context.Background()
	open := func() (*state.Store, state.Token) {
		t.Helper()
		dir := t.TempDir()
		if err := os.Chmod(dir, 0700); err != nil {
			t.Fatal(err)
		}
		st, openErr := state.Open(filepath.Join(dir, "state.sqlite"))
		if openErr != nil {
			t.Fatal(openErr)
		}
		t.Cleanup(func() { _ = st.Close() })
		_, tok, tokErr := st.IssueToken(ctx, time.Hour)
		if tokErr != nil {
			t.Fatal(tokErr)
		}
		return st, tok
	}
	admit := func(st *state.Store, tok state.Token, box, name, key string) (state.Receipt, state.ReadinessIntent) {
		t.Helper()
		if err := st.RegisterOwnedBox(ctx, box, "user-1001", name, box); err != nil {
			t.Fatal(err)
		}
		intent, intentErr := state.NormalizeReadinessIntent(state.ReadinessIntent{BoxID: box, Checks: []string{"running", "exec"}, TimeoutSeconds: 60})
		if intentErr != nil {
			t.Fatal(intentErr)
		}
		raw, _ := json.Marshal(intent)
		rec, admitErr := st.AdmitScoped(ctx, state.Admission{Layer: "user-1001", ActorID: tok.ID, TokenID: tok.ID, Key: key, Action: state.ReadinessAction, BoxUUID: box, Incarnation: box, ResourceKey: "box:" + name, SafeIntent: raw, RequestID: key})
		if admitErr != nil {
			t.Fatal(admitErr)
		}
		return rec, intent
	}
	save := func(st *state.Store, id string, intent state.ReadinessIntent) func(from, to, reason string) error {
		return func(from, to, reason string) error {
			return st.SaveReadiness(context.Background(), id, from, to, reason, state.NewReadinessSample(intent))
		}
	}

	st, tok := open()
	observing, observingIntent := admit(st, tok, "44444444-4444-4444-8444-444444444441", "bw-obs", "readiness-settle-observing-0001")
	settleReadinessClaimFailure(st, observing.ID, save(st, observing.ID, observingIntent))
	got, err := st.Get(ctx, observing.ID)
	if err != nil || got.State != "FAILED" || got.ID != observing.ID {
		t.Fatalf("observing claim failure: %+v %v", got, err)
	}

	st, tok = open()
	dispatching, dispatchIntent := admit(st, tok, "44444444-4444-4444-8444-444444444442", "bw-disp", "readiness-settle-dispatch-0001")
	if err = st.ClaimReadiness(ctx, dispatching.ID); err != nil {
		t.Fatal(err)
	}
	settleReadinessClaimFailure(st, dispatching.ID, save(st, dispatching.ID, dispatchIntent))
	got, err = st.Get(ctx, dispatching.ID)
	if err != nil || got.State != "UNKNOWN" || got.ErrorClass != "CLAIM_COMMIT_UNVERIFIED" || got.ID != dispatching.ID {
		t.Fatalf("dispatching claim failure: %+v %v", got, err)
	}
	settleReadinessClaimFailure(st, dispatching.ID, save(st, dispatching.ID, dispatchIntent))
	got, err = st.Get(ctx, dispatching.ID)
	if err != nil || got.State != "UNKNOWN" {
		t.Fatalf("terminal claim settlement rewrote original: %+v %v", got, err)
	}

	st, tok = open()
	verifying, verifyIntent := admit(st, tok, "44444444-4444-4444-8444-444444444443", "bw-ver", "readiness-settle-verify-0001")
	if err = st.ClaimReadiness(ctx, verifying.ID); err != nil {
		t.Fatal(err)
	}
	if err = st.NativeAck(ctx, verifying.ID, "native-ready-1"); err != nil {
		t.Fatal(err)
	}
	settleReadinessClaimFailure(st, verifying.ID, save(st, verifying.ID, verifyIntent))
	got, err = st.Get(ctx, verifying.ID)
	if err != nil || got.State != "UNKNOWN" || got.NativeOperationID != "native-ready-1" || got.ID != verifying.ID {
		t.Fatalf("verifying claim failure: %+v %v", got, err)
	}

	st, tok = open()
	terminal, terminalIntent := admit(st, tok, "44444444-4444-4444-8444-444444444444", "bw-term", "readiness-settle-terminal-0001")
	sample := state.NewReadinessSample(terminalIntent)
	sample.CheckedAt = time.Now().UnixNano()
	if err = st.SaveReadiness(ctx, terminal.ID, "OBSERVING", "FAILED", "READINESS_AUTH_OR_STATE_UNAVAILABLE", sample); err != nil {
		t.Fatal(err)
	}
	settleReadinessClaimFailure(st, terminal.ID, save(st, terminal.ID, terminalIntent))
	got, err = st.Get(ctx, terminal.ID)
	if err != nil || got.State != "FAILED" {
		t.Fatalf("concurrent terminal claim settlement rewrote original: %+v %v", got, err)
	}
}

func TestSettleReadinessClaimFailurePersistentGetLeavesNonterminal(t *testing.T) {
	ctx := context.Background()
	dir := t.TempDir()
	if err := os.Chmod(dir, 0700); err != nil {
		t.Fatal(err)
	}
	path := filepath.Join(dir, "state.sqlite")
	st, err := state.Open(path)
	if err != nil {
		t.Fatal(err)
	}
	_, tok, err := st.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	box := "55555555-5555-4555-8555-555555555555"
	if err = st.RegisterOwnedBox(ctx, box, "user-1001", "bw-getfail", box); err != nil {
		t.Fatal(err)
	}
	intent, err := state.NormalizeReadinessIntent(state.ReadinessIntent{BoxID: box, Checks: []string{"running", "exec"}, TimeoutSeconds: 60})
	if err != nil {
		t.Fatal(err)
	}
	raw, _ := json.Marshal(intent)
	rec, err := st.AdmitScoped(ctx, state.Admission{Layer: "user-1001", ActorID: tok.ID, TokenID: tok.ID, Key: "readiness-getfail-0001", Action: state.ReadinessAction, BoxUUID: box, Incarnation: box, ResourceKey: "box:bw-getfail", SafeIntent: raw, RequestID: "getfail"})
	if err != nil {
		t.Fatal(err)
	}
	if err = st.ClaimReadiness(ctx, rec.ID); err != nil {
		t.Fatal(err)
	}
	if err = st.Close(); err != nil {
		t.Fatal(err)
	}
	settleReadinessClaimFailure(st, rec.ID, func(from, to, reason string) error {
		t.Fatal("closed ledger settlement wrote a terminal state")
		return nil
	})

	reopened, err := state.OpenExistingRecovery(path)
	if err != nil {
		t.Fatal(err)
	}
	defer reopened.Close()
	got, err := reopened.Get(ctx, rec.ID)
	if err != nil || got.State != "DISPATCHING" || got.ID != rec.ID {
		t.Fatalf("persistent Get failure rewrote original before restart: %+v %v", got, err)
	}
	if _, err = reopened.Recover(ctx); err != nil {
		t.Fatal(err)
	}
	got, err = reopened.Get(ctx, rec.ID)
	if err != nil || got.State != "UNKNOWN" || got.NativeOperationID != "" || got.ID != rec.ID {
		t.Fatalf("restart after persistent Get failure: %+v %v", got, err)
	}
}
