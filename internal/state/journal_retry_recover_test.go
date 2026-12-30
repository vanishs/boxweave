package state

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

func openRecoverFixture(t *testing.T) (string, *Store, Token) {
	t.Helper()
	dir := t.TempDir()
	if err := os.Chmod(dir, 0700); err != nil {
		t.Fatal(err)
	}
	path := filepath.Join(dir, "ledger.db")
	s, err := Open(path)
	if err != nil {
		t.Fatal(err)
	}
	_, token, err := s.IssueToken(context.Background(), time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	return path, s, token
}

func installJournalOutage(t *testing.T, s *Store, states string) {
	t.Helper()
	if _, err := s.db.Exec(`CREATE TRIGGER journal_retry_outage BEFORE UPDATE ON operations
		WHEN NEW.state IN (` + states + `)
		BEGIN SELECT RAISE(ABORT,'journal retry outage'); END`); err != nil {
		t.Fatal(err)
	}
}

func dropJournalOutage(t *testing.T, s *Store) {
	t.Helper()
	if _, err := s.db.Exec("DROP TRIGGER IF EXISTS journal_retry_outage"); err != nil {
		t.Fatal(err)
	}
}

func eventCount(t *testing.T, s *Store, id, state, detail string) int {
	t.Helper()
	var n int
	if err := s.db.QueryRow("SELECT COUNT(*) FROM operation_events WHERE operation_id=? AND state=? AND safe_detail=?", id, state, detail).Scan(&n); err != nil {
		t.Fatal(err)
	}
	return n
}

func TestRestartRecoverTakesOverAfterJournalRetryWindow(t *testing.T) {
	ctx := context.Background()
	path, s, token := openRecoverFixture(t)

	admitted, err := s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "recover-admitted-retry-0001", Action: "box_create", ResourceKey: "box:admitted", SafeIntent: []byte(`{"name":"admitted"}`), RequestID: "admitted"})
	if err != nil {
		t.Fatal(err)
	}
	dispatching, err := s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "recover-dispatch-retry-0001", Action: "box_create", ResourceKey: "box:dispatch", SafeIntent: []byte(`{"name":"dispatch"}`), RequestID: "dispatch"})
	if err != nil {
		t.Fatal(err)
	}
	if err = s.Claim(ctx, dispatching.ID); err != nil {
		t.Fatal(err)
	}
	verifying, err := s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "recover-verify-retry-0001", Action: "box_create", ResourceKey: "box:verify", SafeIntent: []byte(`{"name":"verify"}`), RequestID: "verify"})
	if err != nil {
		t.Fatal(err)
	}
	if err = s.Claim(ctx, verifying.ID); err != nil {
		t.Fatal(err)
	}
	if err = s.NativeAck(ctx, verifying.ID, "native-verify-1"); err != nil {
		t.Fatal(err)
	}

	installJournalOutage(t, s, "'SUCCEEDED','FAILED','UNKNOWN','TIMED_OUT'")
	if err = retryTerminalJournal(admitted.ID, "FAILED", func() error {
		return s.transition(ctx, admitted.ID, "ADMITTED", "FAILED", "", "CLAIM_BEFORE_DISPATCH_UNVERIFIED")
	}); err == nil {
		t.Fatal("ADMITTED journal write unexpectedly succeeded during outage")
	}
	if err = retryTerminalJournal(dispatching.ID, "UNKNOWN", func() error {
		return s.Unknown(ctx, dispatching.ID, "DISPATCHING", "CLAIM_COMMIT_UNVERIFIED")
	}); err == nil {
		t.Fatal("DISPATCHING journal write unexpectedly succeeded during outage")
	}
	if err = retryTerminalJournal(verifying.ID, "SUCCEEDED", func() error {
		return s.Verified(ctx, verifying.ID)
	}); err == nil {
		t.Fatal("VERIFYING journal write unexpectedly succeeded during outage")
	}
	got, err := s.Get(ctx, admitted.ID)
	if err != nil || got.State != "ADMITTED" {
		t.Fatalf("ADMITTED leftover during outage: %+v %v", got, err)
	}
	got, err = s.Get(ctx, dispatching.ID)
	if err != nil || got.State != "DISPATCHING" || got.NativeOperationID != "" {
		t.Fatalf("DISPATCHING leftover during outage: %+v %v", got, err)
	}
	got, err = s.Get(ctx, verifying.ID)
	if err != nil || got.State != "VERIFYING" || got.NativeOperationID != "native-verify-1" {
		t.Fatalf("VERIFYING leftover during outage: %+v %v", got, err)
	}
	dropJournalOutage(t, s)
	if err = s.Close(); err != nil {
		t.Fatal(err)
	}

	reopened, err := OpenExistingRecovery(path)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = reopened.Close() })
	n, err := reopened.Recover(ctx)
	if err != nil || n != 3 {
		t.Fatalf("recover count: %d %v", n, err)
	}

	got, err = reopened.Get(ctx, admitted.ID)
	if err != nil || got.State != "FAILED" || got.ErrorClass != "PROCESS_RESTART_BEFORE_DISPATCH" || got.ID != admitted.ID {
		t.Fatalf("admitted takeover: %+v %v", got, err)
	}
	if eventCount(t, reopened, admitted.ID, "FAILED", "PROCESS_RESTART_BEFORE_DISPATCH") != 1 {
		t.Fatal("missing ADMITTED restart event")
	}
	if _, err = reopened.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "recover-admitted-retry-0002", Action: "box_create", ResourceKey: "box:admitted", SafeIntent: []byte(`{"name":"admitted"}`), RequestID: "admitted-2"}); err != nil {
		t.Fatalf("FAILED leftover still locked: %v", err)
	}

	got, err = reopened.Get(ctx, dispatching.ID)
	if err != nil || got.State != "UNKNOWN" || got.ErrorClass != "PROCESS_RESTART_OR_LOST_ACK" || got.NativeOperationID != "" || got.ID != dispatching.ID {
		t.Fatalf("dispatching takeover: %+v %v", got, err)
	}
	if eventCount(t, reopened, dispatching.ID, "UNKNOWN", "PROCESS_RESTART_OR_LOST_ACK") != 1 {
		t.Fatal("missing DISPATCHING restart event")
	}
	if _, err = reopened.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "recover-dispatch-retry-0002", Action: "box_create", ResourceKey: "box:dispatch", SafeIntent: []byte(`{"name":"dispatch"}`), RequestID: "dispatch-2"}); err == nil {
		t.Fatal("UNKNOWN dispatch leftover released the resource lock")
	}

	got, err = reopened.Get(ctx, verifying.ID)
	if err != nil || got.State != "UNKNOWN" || got.NativeOperationID != "native-verify-1" || got.ID != verifying.ID {
		t.Fatalf("verifying takeover: %+v %v", got, err)
	}
	if eventCount(t, reopened, verifying.ID, "UNKNOWN", "PROCESS_RESTART_OR_LOST_ACK") != 1 {
		t.Fatal("missing VERIFYING restart event")
	}
	if _, err = reopened.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "recover-verify-retry-0002", Action: "box_create", ResourceKey: "box:verify", SafeIntent: []byte(`{"name":"verify"}`), RequestID: "verify-2"}); err == nil {
		t.Fatal("UNKNOWN verifying leftover released the resource lock")
	}

	called := 0
	if err = (Worker{Store: reopened}).Submit(dispatching.ID, func(context.Context) (string, error) {
		called++
		return "native", nil
	}, func(context.Context) error { return nil }); err == nil {
		t.Fatal("recovered UNKNOWN original was resubmitted")
	}
	if called != 0 {
		t.Fatal("native effect repeated after restart takeover")
	}
}

func TestWorkerRestartAfterTerminalOutageDoesNotReplay(t *testing.T) {
	ctx := context.Background()
	path, s, token := openRecoverFixture(t)
	rec, err := s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "worker-outage-restart-0001", Action: "box_create", ResourceKey: "box:worker-outage", SafeIntent: []byte(`{"name":"worker-outage"}`), RequestID: "worker-outage"})
	if err != nil {
		t.Fatal(err)
	}
	installJournalOutage(t, s, "'VERIFYING','SUCCEEDED','FAILED','UNKNOWN','TIMED_OUT'")
	dispatched := 0
	Worker{Store: s, Budget: 3 * time.Second}.Execute(rec.ID,
		func(context.Context) (string, error) {
			dispatched++
			return "native-outage-1", nil
		},
		func(context.Context) error { return nil })
	if dispatched != 1 {
		t.Fatalf("native effect count %d", dispatched)
	}
	got, err := s.Get(ctx, rec.ID)
	if err != nil || got.State != "DISPATCHING" || got.NativeOperationID != "" {
		t.Fatalf("worker leftover after outage: %+v %v", got, err)
	}
	dropJournalOutage(t, s)
	if err = s.Close(); err != nil {
		t.Fatal(err)
	}

	reopened, err := OpenExistingRecovery(path)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = reopened.Close() })
	if n, recoverErr := reopened.Recover(ctx); recoverErr != nil || n != 1 {
		t.Fatalf("recover after worker outage: %d %v", n, recoverErr)
	}
	got, err = reopened.Get(ctx, rec.ID)
	if err != nil || got.State != "UNKNOWN" || got.ErrorClass != "PROCESS_RESTART_OR_LOST_ACK" || got.ID != rec.ID {
		t.Fatalf("worker restart takeover: %+v %v", got, err)
	}
	if _, err = reopened.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "worker-outage-restart-0002", Action: "box_create", ResourceKey: "box:worker-outage", SafeIntent: []byte(`{"name":"worker-outage"}`), RequestID: "worker-outage-2"}); err == nil {
		t.Fatal("UNKNOWN worker leftover released the resource lock")
	}
	replay := 0
	if err = (Worker{Store: reopened}).Submit(rec.ID, func(context.Context) (string, error) {
		replay++
		return "native-outage-2", nil
	}, func(context.Context) error { return nil }); err == nil {
		t.Fatal("restarted UNKNOWN original was resubmitted")
	}
	if replay != 0 {
		t.Fatal("native effect repeated after worker restart")
	}
	dup, err := reopened.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "worker-outage-restart-0001", Action: "box_create", ResourceKey: "box:worker-outage", SafeIntent: []byte(`{"name":"worker-outage"}`), RequestID: "worker-outage-replay"})
	if err != nil || !dup.Duplicate || dup.ID != rec.ID {
		t.Fatalf("idempotency receipt: %+v %v", dup, err)
	}
}

func TestClaimLostCommitRolledBackAndCommitted(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	_, token, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}

	rolled, err := s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "claim-rollback-0001", Action: "box_create", ResourceKey: "box:rollback", SafeIntent: []byte(`{"name":"rollback"}`), RequestID: "rollback"})
	if err != nil {
		t.Fatal(err)
	}
	if _, err = s.db.Exec(`CREATE TRIGGER claim_rollback BEFORE UPDATE ON operations
		WHEN OLD.state='ADMITTED' AND NEW.state='DISPATCHING'
		BEGIN SELECT RAISE(ABORT,'claim rollback'); END`); err != nil {
		t.Fatal(err)
	}
	if err = s.ClaimAndSettle(ctx, rolled.ID); err == nil {
		t.Fatal("rolled-back claim unexpectedly succeeded")
	}
	got, err := s.Get(ctx, rolled.ID)
	if err != nil || got.State != "FAILED" || got.ErrorClass != "CLAIM_BEFORE_DISPATCH_UNVERIFIED" || got.ID != rolled.ID {
		t.Fatalf("rolled-back claim settlement: %+v %v", got, err)
	}
	if _, err = s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "claim-rollback-0002", Action: "box_create", ResourceKey: "box:rollback", SafeIntent: []byte(`{"name":"rollback"}`), RequestID: "rollback-2"}); err != nil {
		t.Fatalf("undispatched FAILED leftover still locked: %v", err)
	}
	if _, err = s.db.Exec("DROP TRIGGER claim_rollback"); err != nil {
		t.Fatal(err)
	}

	committed, err := s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "claim-lost-commit-0001", Action: "box_create", ResourceKey: "box:lost-commit", SafeIntent: []byte(`{"name":"lost-commit"}`), RequestID: "lost-commit"})
	if err != nil {
		t.Fatal(err)
	}
	s.claimAfterCommitTestHook = func() error {
		return errors.New("lost claim commit acknowledgement")
	}
	called := 0
	(Worker{Store: s, Budget: 5 * time.Second}).Execute(committed.ID, func(context.Context) (string, error) {
		called++
		return "native", nil
	}, func(context.Context) error { return nil })
	s.claimAfterCommitTestHook = nil
	got, err = s.Get(ctx, committed.ID)
	if err != nil || got.State != "UNKNOWN" || got.ErrorClass != "CLAIM_COMMIT_UNVERIFIED" || got.NativeOperationID != "" || got.ID != committed.ID {
		t.Fatalf("lost COMMIT claim settlement: %+v %v", got, err)
	}
	if called != 0 {
		t.Fatal("native effect ran after committed-but-error claim")
	}
	if _, err = s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "claim-lost-commit-0002", Action: "box_create", ResourceKey: "box:lost-commit", SafeIntent: []byte(`{"name":"lost-commit"}`), RequestID: "lost-commit-2"}); err == nil {
		t.Fatal("UNKNOWN lost-COMMIT leftover released the resource lock")
	}
	if err = (Worker{Store: s}).Submit(committed.ID, func(context.Context) (string, error) {
		called++
		return "native", nil
	}, func(context.Context) error { return nil }); err == nil {
		t.Fatal("lost-COMMIT original was resubmitted")
	}
	if called != 0 {
		t.Fatal("native effect ran after lost-COMMIT settlement")
	}
}

func TestRebootDuringUnclaimedSettlementRecoversFailed(t *testing.T) {
	ctx := context.Background()
	path, s, token := openRecoverFixture(t)
	rec, err := s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "reboot-settlement-0001", Action: "box_create", ResourceKey: "box:reboot-settle", SafeIntent: []byte(`{"name":"reboot-settle"}`), RequestID: "reboot-settle"})
	if err != nil {
		t.Fatal(err)
	}
	installJournalOutage(t, s, "'FAILED'")
	if err = s.SettleUnclaimedAdmission(rec.ID); err == nil {
		t.Fatal("settlement unexpectedly succeeded during outage")
	}
	got, err := s.Get(ctx, rec.ID)
	if err != nil || got.State != "ADMITTED" {
		t.Fatalf("settlement leftover: %+v %v", got, err)
	}
	dropJournalOutage(t, s)
	if err = s.Close(); err != nil {
		t.Fatal(err)
	}
	reopened, err := OpenExistingRecovery(path)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = reopened.Close() })
	if n, recoverErr := reopened.Recover(ctx); recoverErr != nil || n != 1 {
		t.Fatalf("recover during settlement: %d %v", n, recoverErr)
	}
	got, err = reopened.Get(ctx, rec.ID)
	if err != nil || got.State != "FAILED" || got.ErrorClass != "PROCESS_RESTART_BEFORE_DISPATCH" || got.ID != rec.ID {
		t.Fatalf("reboot settlement takeover: %+v %v", got, err)
	}
	if _, err = reopened.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "reboot-settlement-0002", Action: "box_create", ResourceKey: "box:reboot-settle", SafeIntent: []byte(`{"name":"reboot-settle"}`), RequestID: "reboot-settle-2"}); err != nil {
		t.Fatalf("safe undispatched reboot leftover stayed locked: %v", err)
	}
}

func TestStaleSubmitDoesNotSettleLiveDispatch(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	_, token, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	rec, err := s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "stale-submit-live-0001", Action: "box_create", ResourceKey: "box:live", SafeIntent: []byte(`{"name":"live"}`), RequestID: "live"})
	if err != nil {
		t.Fatal(err)
	}
	if err = s.Claim(ctx, rec.ID); err != nil {
		t.Fatal(err)
	}
	if err = (Worker{Store: s}).Submit(rec.ID, func(context.Context) (string, error) {
		t.Fatal("stale submit dispatched")
		return "", nil
	}, func(context.Context) error { return nil }); err == nil {
		t.Fatal("stale submit unexpectedly accepted")
	}
	got, err := s.Get(ctx, rec.ID)
	if err != nil || got.State != "DISPATCHING" || got.ID != rec.ID {
		t.Fatalf("stale submit settled a live claim: %+v %v", got, err)
	}
	dup, err := s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "stale-submit-live-0001", Action: "box_create", ResourceKey: "box:live", SafeIntent: []byte(`{"name":"live"}`), RequestID: "live-replay"})
	if err != nil || !dup.Duplicate || dup.ID != rec.ID {
		t.Fatalf("idempotency receipt after stale submit: %+v %v", dup, err)
	}
}

func TestInvalidSubmitDoesNotSettleAdmittedHandoff(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	_, token, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	rec, err := s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "invalid-submit-admitted-0001", Action: "box_create", ResourceKey: "box:admitted-handoff", SafeIntent: []byte(`{"name":"admitted-handoff"}`), RequestID: "admitted-handoff"})
	if err != nil {
		t.Fatal(err)
	}
	started := make(chan struct{})
	release := make(chan struct{})
	s.beforeClaimTestHook = func() {
		select {
		case <-started:
		default:
			close(started)
		}
		<-release
	}
	var calls atomic.Int32
	if err = (Worker{Store: s, Budget: 5 * time.Second}).Submit(rec.ID, func(context.Context) (string, error) {
		calls.Add(1)
		return "native-admitted", nil
	}, func(context.Context) error { return nil }); err != nil {
		t.Fatal(err)
	}
	select {
	case <-started:
	case <-time.After(2 * time.Second):
		t.Fatal("valid worker did not reach claim")
	}
	got, err := s.Get(ctx, rec.ID)
	if err != nil || got.State != "ADMITTED" || got.ID != rec.ID {
		t.Fatalf("valid worker left ADMITTED before claim: %+v %v", got, err)
	}
	if err = (Worker{Store: s}).Submit(rec.ID, nil, nil); err == nil {
		t.Fatal("invalid submit unexpectedly accepted")
	}
	got, err = s.Get(ctx, rec.ID)
	if err != nil || got.State != "ADMITTED" || got.ID != rec.ID {
		t.Fatalf("invalid submit settled the live ADMITTED handoff: %+v %v", got, err)
	}
	close(release)
	deadline := time.Now().Add(2 * time.Second)
	for time.Now().Before(deadline) {
		got, err = s.Get(ctx, rec.ID)
		if err == nil && got.State == "SUCCEEDED" {
			break
		}
		time.Sleep(20 * time.Millisecond)
	}
	s.beforeClaimTestHook = nil
	if err != nil || got.State != "SUCCEEDED" || calls.Load() != 1 || got.ID != rec.ID {
		t.Fatalf("valid worker outcome: %+v calls=%d err=%v", got, calls.Load(), err)
	}
	if _, err = s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "invalid-submit-admitted-0002", Action: "box_create", ResourceKey: "box:admitted-handoff", SafeIntent: []byte(`{"name":"admitted-handoff"}`), RequestID: "admitted-handoff-2"}); err != nil {
		t.Fatalf("SUCCEEDED original stayed locked: %v", err)
	}
}

func TestCompetingClaimStorageErrorDoesNotSettleLiveDispatch(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	_, token, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	rec, err := s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "competing-claim-live-0001", Action: "box_create", ResourceKey: "box:competing", SafeIntent: []byte(`{"name":"competing"}`), RequestID: "competing"})
	if err != nil {
		t.Fatal(err)
	}
	started := make(chan struct{})
	release := make(chan struct{})
	var calls atomic.Int32
	done := make(chan struct{})
	go func() {
		defer close(done)
		(Worker{Store: s, Budget: 5 * time.Second}).Execute(rec.ID, func(context.Context) (string, error) {
			if calls.Add(1) == 1 {
				close(started)
			}
			<-release
			return "native-competing", nil
		}, func(context.Context) error { return nil })
	}()
	select {
	case <-started:
	case <-time.After(2 * time.Second):
		t.Fatal("healthy winner did not reach the native effect")
	}
	cancelled, cancel := context.WithCancel(ctx)
	cancel()
	if err = s.ClaimAndSettle(cancelled, rec.ID); err == nil {
		t.Fatal("competing cancelled claim unexpectedly succeeded")
	}
	got, err := s.Get(ctx, rec.ID)
	if err != nil || got.State != "DISPATCHING" || got.ID != rec.ID || got.NativeOperationID != "" {
		t.Fatalf("competing storage-error loser settled the live winner: %+v %v", got, err)
	}
	close(release)
	<-done
	got, err = s.Get(ctx, rec.ID)
	if err != nil || got.State != "SUCCEEDED" || calls.Load() != 1 {
		t.Fatalf("healthy winner outcome: %+v calls=%d err=%v", got, calls.Load(), err)
	}
}

func TestConcurrentSubmitDispatchesOnce(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	_, token, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	rec, err := s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "concurrent-submit-once-0001", Action: "box_create", ResourceKey: "box:once", SafeIntent: []byte(`{"name":"once"}`), RequestID: "once"})
	if err != nil {
		t.Fatal(err)
	}
	var calls atomic.Int32
	started := make(chan struct{})
	release := make(chan struct{})
	effect := func(context.Context) (string, error) {
		if calls.Add(1) == 1 {
			close(started)
			<-release
		}
		return "native-once", nil
	}
	verify := func(context.Context) error { return nil }
	var wg sync.WaitGroup
	wg.Add(2)
	errs := make([]error, 2)
	for i := 0; i < 2; i++ {
		go func(i int) {
			defer wg.Done()
			errs[i] = (Worker{Store: s, Budget: 5 * time.Second}).Submit(rec.ID, effect, verify)
		}(i)
	}
	select {
	case <-started:
	case <-time.After(2 * time.Second):
		t.Fatal("first native effect did not start")
	}
	close(release)
	wg.Wait()
	deadline := time.Now().Add(2 * time.Second)
	var got Receipt
	for time.Now().Before(deadline) {
		got, err = s.Get(ctx, rec.ID)
		if err == nil && (got.State == "SUCCEEDED" || got.State == "UNKNOWN" || got.State == "FAILED") {
			break
		}
		time.Sleep(20 * time.Millisecond)
	}
	if calls.Load() != 1 {
		t.Fatalf("native effect count %d", calls.Load())
	}
	if got.ID != rec.ID || got.State != "SUCCEEDED" {
		t.Fatalf("original identity or terminal state: %+v", got)
	}
	dup, err := s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "concurrent-submit-once-0001", Action: "box_create", ResourceKey: "box:once", SafeIntent: []byte(`{"name":"once"}`), RequestID: "once-retry"})
	if err != nil || !dup.Duplicate || dup.ID != rec.ID {
		t.Fatalf("idempotency receipt: %+v %v", dup, err)
	}
	if _, err = s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "concurrent-submit-once-0002", Action: "box_create", ResourceKey: "box:once", SafeIntent: []byte(`{"name":"once"}`), RequestID: "once-next"}); err != nil {
		t.Fatalf("SUCCEEDED original stayed locked: %v", err)
	}
}

func TestClaimSettlementGateBlocksContenderUntilOwnerSettles(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	_, token, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	rec, err := s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "claim-gate-window-0001", Action: "box_create", ResourceKey: "box:gate", SafeIntent: []byte(`{"name":"gate"}`), RequestID: "gate"})
	if err != nil {
		t.Fatal(err)
	}
	s.claimAfterCommitTestHook = func() error {
		return errors.New("lost claim commit acknowledgement")
	}
	window := make(chan struct{})
	release := make(chan struct{})
	s.afterClaimStorageErrorTestHook = func() {
		close(window)
		<-release
	}
	var ownerCalls atomic.Int32
	ownerDone := make(chan struct{})
	go func() {
		defer close(ownerDone)
		(Worker{Store: s, Budget: 5 * time.Second}).Execute(rec.ID, func(context.Context) (string, error) {
			ownerCalls.Add(1)
			return "native-owner", nil
		}, func(context.Context) error { return nil })
	}()
	select {
	case <-window:
	case <-time.After(2 * time.Second):
		t.Fatal("owner did not reach the claim settlement window")
	}
	blocked := make(chan struct{})
	var once sync.Once
	s.claimGateLockTestHook = func() {
		once.Do(func() { close(blocked) })
	}
	contenderDone := make(chan struct{})
	var contenderCalls atomic.Int32
	go func() {
		defer close(contenderDone)
		(Worker{Store: s, Budget: 5 * time.Second}).Execute(rec.ID, func(context.Context) (string, error) {
			contenderCalls.Add(1)
			return "native-contender", nil
		}, func(context.Context) error { return nil })
	}()
	select {
	case <-blocked:
	case <-time.After(2 * time.Second):
		t.Fatal("contender did not reach the claim gate")
	}
	got, err := s.Get(ctx, rec.ID)
	if err != nil || got.State != "DISPATCHING" || got.ID != rec.ID {
		t.Fatalf("contender settled before the owner finished: %+v %v", got, err)
	}
	close(release)
	<-ownerDone
	<-contenderDone
	s.claimAfterCommitTestHook = nil
	s.afterClaimStorageErrorTestHook = nil
	s.claimGateLockTestHook = nil
	got, err = s.Get(ctx, rec.ID)
	if err != nil || got.State != "UNKNOWN" || got.ErrorClass != "CLAIM_COMMIT_UNVERIFIED" || got.ID != rec.ID {
		t.Fatalf("owner settlement after gated contender: %+v %v", got, err)
	}
	if ownerCalls.Load() != 0 || contenderCalls.Load() != 0 {
		t.Fatalf("native effects owner=%d contender=%d", ownerCalls.Load(), contenderCalls.Load())
	}
	if _, err = s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "claim-gate-window-0002", Action: "box_create", ResourceKey: "box:gate", SafeIntent: []byte(`{"name":"gate"}`), RequestID: "gate-2"}); err == nil {
		t.Fatal("UNKNOWN gated leftover released the resource lock")
	}
}

func TestTwoWorkersPostCommitErrorSettlesOnce(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	_, token, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	rec, err := s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "two-workers-post-commit-0001", Action: "box_create", ResourceKey: "box:two-workers", SafeIntent: []byte(`{"name":"two-workers"}`), RequestID: "two-workers"})
	if err != nil {
		t.Fatal(err)
	}
	var commits atomic.Int32
	s.claimAfterCommitTestHook = func() error {
		if commits.Add(1) == 1 {
			return errors.New("lost claim commit acknowledgement")
		}
		return nil
	}
	var calls atomic.Int32
	var wg sync.WaitGroup
	wg.Add(2)
	for i := 0; i < 2; i++ {
		go func() {
			defer wg.Done()
			(Worker{Store: s, Budget: 5 * time.Second}).Execute(rec.ID, func(context.Context) (string, error) {
				calls.Add(1)
				return "native-two", nil
			}, func(context.Context) error { return nil })
		}()
	}
	wg.Wait()
	s.claimAfterCommitTestHook = nil
	got, err := s.Get(ctx, rec.ID)
	if err != nil || got.ID != rec.ID {
		t.Fatalf("two-worker original: %+v %v", got, err)
	}
	if calls.Load() != 0 {
		t.Fatalf("native effect count %d", calls.Load())
	}
	if commits.Load() != 1 {
		t.Fatalf("claim commit count %d", commits.Load())
	}
	if got.State != "UNKNOWN" || got.ErrorClass != "CLAIM_COMMIT_UNVERIFIED" {
		t.Fatalf("two-worker post-commit settlement: %+v", got)
	}
	if _, err = s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "two-workers-post-commit-0002", Action: "box_create", ResourceKey: "box:two-workers", SafeIntent: []byte(`{"name":"two-workers"}`), RequestID: "two-workers-2"}); err == nil {
		t.Fatal("UNKNOWN two-worker leftover released the resource lock")
	}
	dup, err := s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "two-workers-post-commit-0001", Action: "box_create", ResourceKey: "box:two-workers", SafeIntent: []byte(`{"name":"two-workers"}`), RequestID: "two-workers-replay"})
	if err != nil || !dup.Duplicate || dup.ID != rec.ID {
		t.Fatalf("idempotency receipt: %+v %v", dup, err)
	}
}
