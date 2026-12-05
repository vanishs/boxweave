package state

import (
	"bytes"
	"context"
	"errors"
	"io"
	"strings"
	"testing"
	"time"
)

type p4CancelReader struct {
	cancel context.CancelFunc
	calls  int
}

func (r *p4CancelReader) Read(p []byte) (int, error) {
	r.calls++
	clear(p)
	r.cancel()
	return len(p), nil
}

func TestP4StageHashCancellationAndExactBytes(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	r := &p4CancelReader{cancel: cancel}
	if got, e := hashPrivateStage(ctx, r, 1<<20); !errors.Is(e, context.Canceled) || got != "" || r.calls != 1 {
		t.Fatalf("cancelled hash returned evidence: calls=%d digest=%q err=%v", r.calls, got, e)
	}
	if got, e := hashPrivateStage(ctx, bytes.NewReader(nil), 0); !errors.Is(e, context.Canceled) || got != "" {
		t.Fatal("cancelled empty hash", got, e)
	}
	data := bytes.Repeat([]byte("exact-stage"), 12345)
	for _, n := range []int64{0, 1, 128 << 10, int64(len(data))} {
		if n > int64(len(data)) {
			continue
		}
		got, e := hashPrivateStage(context.Background(), bytes.NewReader(data), n)
		if e != nil || got != hashTransferBytes(data[:n]) {
			t.Fatal("wrong digest", n, got, e)
		}
	}
	if got, e := hashPrivateStage(context.Background(), bytes.NewReader(data), int64(len(data))+1); !errors.Is(e, ErrState) || got != "" {
		t.Fatal("short read accepted", got, e)
	}
}

func TestP4PrivateStageRangeArithmetic(t *testing.T) {
	data := []byte("data")
	const huge int64 = 2 << 40
	for _, tc := range []struct {
		offset, max int64
		want        bool
	}{
		{huge - 4, huge, true}, {huge - 3, huge, false}, {huge, huge, false},
		{1 << 62, 1 << 40, false}, {-1, huge, false}, {0, -1, false},
		{1<<62 - 4, 1 << 62, true}, {1<<62 - 3, 1 << 62, false},
	} {
		if got := validPrivateStageRange(tc.offset, data, hashTransferBytes(data), tc.max, 1<<20); got != tc.want {
			t.Fatal(tc, got)
		}
	}
	// Hypothetical offset arithmetic only; current public limits unchanged.
}

func TestP4PrivateStageMeasuredHash(t *testing.T) {
	root, e := openPrivateStageDirectory(t.TempDir()+"/staged", true)
	if e != nil {
		t.Fatal(e)
	}
	defer root.Close()
	id := strings.Repeat("a", 32)
	identity, e := createPrivateStage(root, id)
	if e != nil {
		t.Fatal(e)
	}
	ctx := context.Background()
	const total = 32 << 20
	chunk := bytes.Repeat([]byte{0x7b}, 1<<20)
	at := time.Now()
	for offset := int64(0); offset < total; offset += int64(len(chunk)) {
		if e = writePrivateStageRange(ctx, root, id, identity, offset, chunk, hashTransferBytes(chunk), ArtifactMaxBytes, ArtifactChunkBytes); e != nil {
			t.Fatal(e)
		}
	}
	writeElapsed := time.Since(at)
	f, e := openTransferStage(root, id, identity, 0)
	if e != nil {
		t.Fatal(e)
	}
	at = time.Now()
	digest, e := hashPrivateStage(ctx, f, total)
	if e != nil {
		t.Fatal(e)
	}
	hashElapsed := time.Since(at)
	if _, e = f.Seek(0, io.SeekStart); e != nil {
		t.Fatal(e)
	}
	if e = f.Close(); e != nil {
		t.Fatal(e)
	}
	at = time.Now()
	verified, e := verifyPrivateStage(ctx, root, id, identity, total, digest, ArtifactMaxBytes)
	if e != nil {
		t.Fatal(e)
	}
	verifyElapsed := time.Since(at)
	verified.Close()
	t.Logf("actual staged bytes=%d, 32 write+sync+readback ranges=%s, hash=%s (%.1f MiB/s), exact pinned verification=%s", total, writeElapsed, hashElapsed, 32/hashElapsed.Seconds(), verifyElapsed)
}

func TestP4ArtifactRetryFeasibility(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	_, tok, e := s.IssueToken(ctx, time.Hour)
	if e != nil {
		t.Fatal(e)
	}
	admission := func(key string) Admission {
		return Admission{Layer: "L0", ActorID: tok.ID, TokenID: tok.ID, Key: "p4-artifact-retry-" + key, RequestID: "p4"}
	}
	data := []byte("1234567")
	begin := ArtifactIntent{Kind: "image", Size: 7, SHA256: hashTransferBytes(data), ChunkBytes: 4, MaxRangeAttempts: 2}
	r, e := s.AdmitArtifact(ctx, admission("begin"), "artifact_begin", begin)
	if e != nil {
		t.Fatal(e)
	}
	if e = (Worker{Store: s}).SubmitArtifact(r.ID, nil); e != nil {
		t.Fatal(e)
	}
	waitTransferTest(t, s, r.ID, "SUCCEEDED")
	chunk := ArtifactIntent{ArtifactID: r.ID, Size: 4, SHA256: hashTransferBytes(data[:4])}
	first, e := s.AdmitArtifact(ctx, admission("first"), "artifact_chunk", chunk)
	if e != nil {
		t.Fatal(e)
	}
	if e = s.CancelQueued(ctx, "L0", first.ID); e != nil {
		t.Fatal(e)
	}
	a, e := s.Artifact(ctx, "L0", r.ID)
	if e != nil || a.BlockedReason != "RANGE_ATTEMPTS_EXHAUSTED" || a.NextRange != nil || a.AttemptsRemaining != 1 || a.VerifiedBytes != 0 {
		t.Fatal(a, e)
	}
	if _, e = s.AdmitArtifact(ctx, admission("retry"), "artifact_chunk", chunk); !errors.Is(e, ErrInvalid) {
		t.Fatal("infeasible retry", e)
	}
	duplicate, e := s.AdmitArtifact(ctx, admission("first"), "artifact_chunk", chunk)
	if e != nil || !duplicate.Duplicate || duplicate.ID != first.ID {
		t.Fatal("lost original receipt", duplicate, e)
	}
	abort, e := s.AdmitArtifact(ctx, admission("abort"), "artifact_abort", ArtifactIntent{ArtifactID: r.ID})
	if e != nil {
		t.Fatal(e)
	}
	if e = (Worker{Store: s}).SubmitArtifact(abort.ID, nil); e != nil {
		t.Fatal(e)
	}
	waitTransferTest(t, s, abort.ID, "SUCCEEDED")
	if _, e = s.Artifact(ctx, "L0", r.ID); !errors.Is(e, ErrNotFound) {
		t.Fatal("abort failed", e)
	}
}
