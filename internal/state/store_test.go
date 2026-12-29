package state

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"strconv"
	"testing"
	"time"
)

func newStore(t *testing.T) *Store {
	t.Helper()
	dir := t.TempDir()
	if err := os.Chmod(dir, 0700); err != nil {
		t.Fatal(err)
	}
	s, err := Open(filepath.Join(dir, "ledger.db"))
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = s.Close() })
	return s
}
func TestAdmissionIdempotencyAndRevocation(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	raw, token, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	verified, err := s.VerifyToken(ctx, raw)
	if err != nil || verified.ID != token.ID {
		t.Fatal(err)
	}
	a := Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "reusable-client-key-001", Action: "test-no-native-side-effect", SafeIntent: []byte(`{"safe":"value"}`), RequestID: "request-one"}
	first, err := s.AdmitScoped(ctx, a)
	if err != nil {
		t.Fatal(err)
	}
	if first.CreatedAtNS != strconv.FormatInt(first.CreatedAt, 10) || first.UpdatedAtNS != strconv.FormatInt(first.UpdatedAt, 10) {
		t.Fatal("missing initial timestamp strings", first)
	}
	a.RequestID = "request-two"
	again, err := s.AdmitScoped(ctx, a)
	if err != nil || !again.Duplicate || first.ID != again.ID || first.TrackingID != again.TrackingID {
		t.Fatalf("bad duplicate: %+v, %v", again, err)
	}
	if again.CreatedAtNS != first.CreatedAtNS || again.UpdatedAtNS != first.UpdatedAtNS {
		t.Fatal("duplicate timestamp mismatch", again)
	}
	replay, e := s.Replay(ctx, a)
	if e != nil || replay.CreatedAtNS != first.CreatedAtNS || !replay.Duplicate {
		t.Fatal(replay, e)
	}
	a.SafeIntent = []byte(`{"safe":"other"}`)
	if _, err = s.AdmitScoped(ctx, a); !errors.Is(err, ErrConflict) {
		t.Fatalf("wanted conflict: %v", err)
	}
	if err = s.RevokeToken(ctx, token.ID); err != nil {
		t.Fatal(err)
	}
	if _, err = s.VerifyToken(ctx, raw); !errors.Is(err, ErrRevoked) {
		t.Fatalf("revocation: %v", err)
	}
	if err = s.Claim(ctx, first.ID); !errors.Is(err, ErrRevoked) {
		t.Fatalf("expected revoked refusal: %v", err)
	}
	got, err := s.Get(ctx, first.ID)
	if err != nil || got.State != "FAILED" {
		t.Fatalf("revoked dispatch: %+v %v", got, err)
	}
}
func TestCrashRecoveryNeverRedispatches(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	_, token, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	a := Admission{Layer: "L1", ActorID: token.ID, TokenID: token.ID, Key: "client-intent-recovery-1", Action: "test", SafeIntent: []byte(`{"safe":1}`), RequestID: "r"}
	r, err := s.AdmitScoped(ctx, a)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.Claim(ctx, r.ID); err != nil {
		t.Fatal(err)
	}
	if n, err := s.Recover(ctx); err != nil || n != 1 {
		t.Fatalf("recover: %v %v", n, err)
	}
	got, err := s.Get(ctx, r.ID)
	if err != nil || got.State != "UNKNOWN" {
		t.Fatalf("must preserve unknown: %+v %v", got, err)
	}
	called := 0
	w := Worker{Store: s}
	if err = w.Submit(r.ID, func(context.Context) (string, error) { called++; return "native", nil }, func(context.Context) error { return nil }); !errors.Is(err, ErrState) {
		t.Fatalf("unsafe resubmit: %v", err)
	}
	if called != 0 {
		t.Fatal("unexpected native redispatch")
	}
	a.RequestID = "retry"
	duplicate, err := s.AdmitScoped(ctx, a)
	if err != nil || duplicate.ID != r.ID || duplicate.State != "UNKNOWN" {
		t.Fatalf("unknown dedupe: %+v %v", duplicate, err)
	}
}
func TestPermissionsRejectUnsafeFile(t *testing.T) {
	dir := t.TempDir()
	if err := os.Chmod(dir, 0755); err != nil {
		t.Fatal(err)
	}
	if _, err := Open(filepath.Join(dir, "unsafe.db")); err == nil {
		t.Fatal("world-readable database directory unexpectedly accepted")
	}
	if err := os.Chmod(dir, 0700); err != nil {
		t.Fatal(err)
	}
	s, err := Open(filepath.Join(dir, "safe.db"))
	if err != nil {
		t.Fatal(err)
	}
	if err := s.Close(); err != nil {
		t.Fatal(err)
	}
	if err := os.Chmod(filepath.Join(dir, "safe.db"), 0644); err != nil {
		t.Fatal(err)
	}
	if _, err := Open(filepath.Join(dir, "safe.db")); err == nil {
		t.Fatal("world-readable existing DB unexpectedly accepted")
	}
}

func TestDatabaseSymlinkCannotAdoptOtherFile(t *testing.T) {
	dir := t.TempDir()
	if err := os.Chmod(dir, 0700); err != nil {
		t.Fatal(err)
	}
	target := filepath.Join(dir, "unmanaged.db")
	if err := os.WriteFile(target, []byte("untouched"), 0600); err != nil {
		t.Fatal(err)
	}
	link := filepath.Join(dir, "ledger.db")
	if err := os.Symlink(target, link); err != nil {
		t.Fatal(err)
	}
	if _, err := Open(link); err == nil {
		t.Fatal("unsafe symlinked database was accepted")
	}
	got, err := os.ReadFile(target)
	if err != nil || string(got) != "untouched" {
		t.Fatalf("unmanaged target changed: %v", err)
	}
}

func TestForeignDatabaseContentsAreNotModified(t *testing.T) {
	dir := t.TempDir()
	if err := os.Chmod(dir, 0700); err != nil {
		t.Fatal(err)
	}
	path := filepath.Join(dir, "foreign.sqlite")
	original := []byte("external-sentinel-must-not-change")
	if err := os.WriteFile(path, original, 0600); err != nil {
		t.Fatal(err)
	}
	if _, err := Open(path); err == nil {
		t.Fatal("foreign database unexpectedly adopted")
	}
	got, err := os.ReadFile(path)
	if err != nil || string(got) != string(original) {
		t.Fatalf("foreign database was changed: %v", err)
	}
}

func TestClaimAndSettleKeepsRevocationAndClaimedOutcomes(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	_, token, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	ok, err := s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "claim-and-settle-ok-0001", Action: "box_create", ResourceKey: "box:ok", SafeIntent: []byte(`{"name":"ok"}`), RequestID: "ok"})
	if err != nil {
		t.Fatal(err)
	}
	if err = s.ClaimAndSettle(ctx, ok.ID); err != nil {
		t.Fatal(err)
	}
	got, err := s.Get(ctx, ok.ID)
	if err != nil || got.State != "DISPATCHING" {
		t.Fatalf("successful claim: %+v %v", got, err)
	}
	if err = s.ClaimAndSettle(ctx, ok.ID); !errors.Is(err, ErrState) {
		t.Fatalf("already claimed: %v", err)
	}
	got, err = s.Get(ctx, ok.ID)
	if err != nil || got.State != "DISPATCHING" {
		t.Fatalf("claimed original was rewritten: %+v %v", got, err)
	}
	pending, err := s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "claim-and-settle-revoked-01", Action: "box_create", ResourceKey: "box:revoked", SafeIntent: []byte(`{"name":"revoked"}`), RequestID: "revoked"})
	if err != nil {
		t.Fatal(err)
	}
	if err = s.RevokeToken(ctx, token.ID); err != nil {
		t.Fatal(err)
	}
	if err = s.ClaimAndSettle(ctx, pending.ID); !errors.Is(err, ErrRevoked) {
		t.Fatalf("revoked claim: %v", err)
	}
	got, err = s.Get(ctx, pending.ID)
	if err != nil || got.State != "FAILED" || got.ErrorClass != "AUTH_REVOKED_BEFORE_DISPATCH" {
		t.Fatalf("revoked original: %+v %v", got, err)
	}
}

func TestUnclaimedAdmissionSettlesAndReleasesLock(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	_, token, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	first, err := s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "unclaimed-admission-lock-01", Action: "box_create", ResourceKey: "box:held", SafeIntent: []byte(`{"name":"held"}`), RequestID: "held"})
	if err != nil {
		t.Fatal(err)
	}
	if _, err = s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "unclaimed-admission-lock-02", Action: "box_create", ResourceKey: "box:held", SafeIntent: []byte(`{"name":"held"}`), RequestID: "held-2"}); !errors.Is(err, ErrResourceLocked) {
		t.Fatalf("admitted original did not hold the resource: %v", err)
	}
	if err = s.settleUnclaimedAdmission(ctx, first.ID); err != nil {
		t.Fatal(err)
	}
	got, err := s.Get(ctx, first.ID)
	if err != nil || got.State != "FAILED" || got.ErrorClass != "CLAIM_BEFORE_DISPATCH_UNVERIFIED" {
		t.Fatalf("unclaimed admission: %+v %v", got, err)
	}
	if _, err = s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "unclaimed-admission-lock-03", Action: "box_create", ResourceKey: "box:held", SafeIntent: []byte(`{"name":"held"}`), RequestID: "held-3"}); err != nil {
		t.Fatalf("settled admission still locked the resource: %v", err)
	}
}

func TestClaimAndSettleStorageErrorSettlesLeftoverAdmission(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	_, token, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	rec, err := s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "claim-storage-error-0001", Action: "box_create", ResourceKey: "box:storage", SafeIntent: []byte(`{"name":"storage"}`), RequestID: "storage"})
	if err != nil {
		t.Fatal(err)
	}
	cancelled, cancel := context.WithCancel(ctx)
	cancel()
	if err = s.ClaimAndSettle(cancelled, rec.ID); err == nil {
		t.Fatal("cancelled claim unexpectedly succeeded")
	}
	got, err := s.Get(ctx, rec.ID)
	if err != nil || got.State != "FAILED" || got.ErrorClass != "CLAIM_BEFORE_DISPATCH_UNVERIFIED" {
		t.Fatalf("claim leftover: %+v %v", got, err)
	}
	if _, err = s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "claim-storage-error-0002", Action: "box_create", ResourceKey: "box:storage", SafeIntent: []byte(`{"name":"storage"}`), RequestID: "storage-2"}); err != nil {
		t.Fatalf("settled claim leftover still locked the resource: %v", err)
	}
}

func TestSubmitLeftoverSettlesUnclaimedAdmission(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	_, token, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	rec, err := s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "submit-leftover-0001", Action: "box_create", ResourceKey: "box:submit", SafeIntent: []byte(`{"name":"submit"}`), RequestID: "submit"})
	if err != nil {
		t.Fatal(err)
	}
	if err = (Worker{Store: s}).Submit(rec.ID, nil, nil); err == nil {
		t.Fatal("unconfigured submit unexpectedly started")
	}
	got, err := s.Get(ctx, rec.ID)
	if err != nil || got.State != "FAILED" || got.ErrorClass != "CLAIM_BEFORE_DISPATCH_UNVERIFIED" {
		t.Fatalf("submit leftover: %+v %v", got, err)
	}
	if _, err = s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "submit-leftover-0002", Action: "box_create", ResourceKey: "box:submit", SafeIntent: []byte(`{"name":"submit"}`), RequestID: "submit-2"}); err != nil {
		t.Fatalf("settled submit leftover still locked the resource: %v", err)
	}
}

func TestSettleAmbiguousClaimQueuedFailedAndClaimedUnknown(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	_, token, err := s.IssueToken(ctx, time.Hour)
	if err != nil {
		t.Fatal(err)
	}
	queued, err := s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "ambiguous-claim-queued-0001", Action: "box_create", ResourceKey: "box:queued", SafeIntent: []byte(`{"name":"queued"}`), RequestID: "queued"})
	if err != nil {
		t.Fatal(err)
	}
	if err = s.SettleAmbiguousClaim(queued.ID, "CLAIM_BEFORE_DISPATCH_UNVERIFIED"); err != nil {
		t.Fatal(err)
	}
	got, err := s.Get(ctx, queued.ID)
	if err != nil || got.State != "FAILED" || got.ErrorClass != "CLAIM_BEFORE_DISPATCH_UNVERIFIED" {
		t.Fatalf("queued ambiguous claim: %+v %v", got, err)
	}

	claimed, err := s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "ambiguous-claim-dispatch-0001", Action: "box_create", ResourceKey: "box:claimed", SafeIntent: []byte(`{"name":"claimed"}`), RequestID: "claimed"})
	if err != nil {
		t.Fatal(err)
	}
	if err = s.Claim(ctx, claimed.ID); err != nil {
		t.Fatal(err)
	}
	if err = s.SettleAmbiguousClaim(claimed.ID, "CLAIM_BEFORE_DISPATCH_UNVERIFIED"); err != nil {
		t.Fatal(err)
	}
	got, err = s.Get(ctx, claimed.ID)
	if err != nil || got.State != "UNKNOWN" || got.ErrorClass != "CLAIM_COMMIT_UNVERIFIED" || got.NativeOperationID != "" {
		t.Fatalf("claimed ambiguous claim: %+v %v", got, err)
	}
	if _, err = s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "ambiguous-claim-dispatch-0002", Action: "box_create", ResourceKey: "box:claimed", SafeIntent: []byte(`{"name":"claimed"}`), RequestID: "claimed-2"}); err == nil {
		t.Fatal("UNKNOWN claim leftover released the resource lock")
	}

	acked, err := s.Admit(ctx, Admission{Layer: "L0", ActorID: token.ID, TokenID: token.ID, Key: "ambiguous-claim-acked-0001", Action: "box_create", ResourceKey: "box:acked", SafeIntent: []byte(`{"name":"acked"}`), RequestID: "acked"})
	if err != nil {
		t.Fatal(err)
	}
	if err = s.Claim(ctx, acked.ID); err != nil {
		t.Fatal(err)
	}
	if err = s.NativeAck(ctx, acked.ID, "native-ack-1"); err != nil {
		t.Fatal(err)
	}
	if err = s.SettleAmbiguousClaim(acked.ID, ""); err != nil {
		t.Fatal(err)
	}
	got, err = s.Get(ctx, acked.ID)
	if err != nil || got.State != "VERIFYING" || got.NativeOperationID != "native-ack-1" {
		t.Fatalf("acked original was rewritten: %+v %v", got, err)
	}
}
