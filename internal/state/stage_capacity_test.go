package state

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"math"
	"os"
	"path/filepath"
	"testing"
	"time"
)

func TestP4StageSpaceArithmetic(t *testing.T) {
	const large = int64(2 << 40)
	for _, tc := range []struct {
		free    uint64
		request int64
		want    error
	}{
		{stageSpaceMargin - 1, 0, ErrStageSpaceLow},
		{stageSpaceMargin, 0, nil},
		{stageSpaceMargin, 1, ErrStageSpaceLow},
		{stageSpaceMargin + uint64(large), large, nil},
		{stageSpaceMargin + uint64(large) - 1, large, ErrStageSpaceLow},
		{math.MaxUint64, math.MaxInt64, nil},
		{math.MaxUint64, -1, ErrInvalid},
	} {
		if got := stageSpaceFits(tc.free, tc.request); !errors.Is(got, tc.want) {
			t.Fatal(tc, got)
		}
	}
	for _, tc := range []struct {
		blocks uint64
		size   int64
		want   uint64
		err    error
	}{
		{1024, 4096, 4 << 20, nil}, {0, 4096, 0, nil}, {1, 0, 0, ErrStageSpaceUnverified},
		{math.MaxUint64, 4096, 0, ErrStageSpaceUnverified},
		{uint64(large / 4096), 4096, uint64(large), nil},
	} {
		got, e := stageAvailableBytes(tc.blocks, tc.size)
		if got != tc.want || !errors.Is(e, tc.err) {
			t.Fatal(tc, got, e)
		}
	}
}

func TestP4StageCapacityRetainsOriginalAndRefusesAlias(t *testing.T) {
	ctx := context.Background()
	s, tok, b := s3OwnedFileFixture(t)
	artifact := ArtifactIntent{Kind: "image", Size: 1 << 20, SHA256: hashTransferBytes([]byte("synthetic-reservation"))}
	adm := func(layer, key string) Admission {
		return Admission{Layer: layer, ActorID: tok.ID, TokenID: tok.ID, Key: "p4-stage-capacity-" + key, RequestID: "p4"}
	}
	first, e := s.AdmitArtifact(ctx, adm(b.Project, "first"), "artifact_begin", artifact)
	if e != nil {
		t.Fatal(e)
	}
	if e = s.Claim(ctx, first.ID); e != nil {
		t.Fatal(e)
	}
	if e = s.Unknown(ctx, first.ID, "DISPATCHING", "TEST_UNCERTAIN_STAGE"); e != nil {
		t.Fatal(e)
	}
	foreign, e := s.AdmitArtifact(ctx, adm("foreign", "foreign"), "artifact_begin", artifact)
	if e != nil {
		t.Fatal(e)
	}
	req := TransferRequest{Mode: "begin", Destination: TransferRef{b.UUID, "/tmp/stage-capacity"}, Size: 7, SHA256: hashTransferBytes([]byte("1234567"))}
	tr, e := s.AdmitFileTransfer(ctx, transferTestAdmission(b, tok, "capacity-first"), req, OwnedBox{}, b)
	if e != nil {
		t.Fatal(e)
	}
	cap, e := s.ReadStageCapacity(ctx, b.Project)
	if e != nil || cap.Artifacts.Scope != "PROJECT" || cap.Artifacts.ReservedObjects != 1 || cap.Artifacts.ReservedBytes != artifact.Size || cap.Artifacts.AvailableBytes == nil || cap.FileTransfers.Scope != "CONTROLLER" || cap.FileTransfers.ReservedObjects != 1 || cap.FileTransfers.ReservedBytes != 7 || cap.FileTransfers.AvailableBytes == nil {
		t.Fatal(cap, e)
	}
	// Observation did not create staging directories. An unexpected alias
	// is refused, and already admitted originals remain accessible.
	for _, p := range []string{s.artifactDirectory(), s.transferDirectory()} {
		if _, e = os.Lstat(p); !errors.Is(e, os.ErrNotExist) {
			t.Fatal("status created stage", p, e)
		}
		if e = os.Symlink(filepath.Dir(p), p); e != nil {
			t.Fatal(e)
		}
	}
	if _, e = s.AdmitArtifact(ctx, adm(b.Project, "new"), "artifact_begin", artifact); !errors.Is(e, ErrStageSpaceUnverified) {
		t.Fatal("alias admitted", e)
	}
	duplicate, e := s.AdmitArtifact(ctx, adm(b.Project, "first"), "artifact_begin", artifact)
	if e != nil || !duplicate.Duplicate || duplicate.ID != first.ID || duplicate.State != "UNKNOWN" {
		t.Fatal(duplicate, e)
	}
	cap, e = s.ReadStageCapacity(ctx, b.Project)
	if e != nil || cap.Artifacts.AvailableBytes != nil || cap.Artifacts.FilesystemStatus != "UNVERIFIED" || cap.FileTransfers.AvailableBytes != nil || cap.FileTransfers.ReservedObjects != 1 || cap.Artifacts.ReservedObjects != 1 {
		t.Fatal(cap, e)
	}
	// Exact cancellation releases only the queued reservation, not UNKNOWN.
	if e = s.CancelQueued(ctx, b.Project, tr.ID); e != nil {
		t.Fatal(e)
	}
	if e = s.CancelQueued(ctx, "foreign", foreign.ID); e != nil {
		t.Fatal(e)
	}
	cap, e = s.ReadStageCapacity(ctx, b.Project)
	if e != nil || cap.FileTransfers.ReservedObjects != 0 || cap.Artifacts.ReservedObjects != 1 {
		t.Fatal(cap, e)
	}
}

func TestP4ArtifactLedgerScale(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	_, tok, e := s.IssueToken(ctx, time.Hour)
	if e != nil {
		t.Fatal(e)
	}
	// Valid synthetic durable range rows, not staged data or native proof.
	const count = 2048
	in := ArtifactIntent{Kind: "image", Size: count, SHA256: hashTransferBytes(make([]byte, count)), ChunkBytes: 1, MaxRangeAttempts: count}
	r, e := s.AdmitArtifact(ctx, Admission{Layer: "L0", ActorID: tok.ID, TokenID: tok.ID, Key: "p4-artifact-ledger-scale-begin", RequestID: "p4"}, "artifact_begin", in)
	if e != nil {
		t.Fatal(e)
	}
	if e = (Worker{Store: s}).SubmitArtifact(r.ID, nil); e != nil {
		t.Fatal(e)
	}
	waitTransferTest(t, s, r.ID, "SUCCEEDED")
	previous := 0
	for _, n := range []int{32, 256, 1024, count} {
		tx, e := s.db.BeginTx(ctx, nil)
		if e != nil {
			t.Fatal(e)
		}
		for i := previous; i < n; i++ {
			id := fmt.Sprintf("%032x", i+1)
			raw, e := json.Marshal(ArtifactIntent{ArtifactID: r.ID, Offset: int64(i), Size: 1, SHA256: hashTransferBytes([]byte{0})})
			if e != nil {
				t.Fatal(e)
			}
			now := time.Now().UnixNano()
			_, e = tx.ExecContext(ctx, `INSERT INTO operations(id,tracking_id,request_id,layer,actor_id,token_id,key_digest,action,intent_digest,safe_intent,resource_key,box_uuid,incarnation,state,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)`, id, id, "p4-scale", "L0", tok.ID, tok.ID, digest(id), "artifact_chunk", digest(string(raw)), raw, artifactClaim(r.ID), "", "", "SUCCEEDED", now, now)
			if e != nil {
				tx.Rollback()
				t.Fatal(e)
			}
			if _, e = tx.ExecContext(ctx, "INSERT INTO operation_events(operation_id,at,state,safe_detail) VALUES(?,?,'SUCCEEDED',?)", id, now, artifactRangeEvidence); e != nil {
				tx.Rollback()
				t.Fatal(e)
			}
		}
		if e = tx.Commit(); e != nil {
			t.Fatal(e)
		}
		previous = n
		at := time.Now()
		const repetitions = 8
		for i := 0; i < repetitions; i++ {
			a, e := s.Artifact(ctx, "L0", r.ID)
			if e != nil || a.VerifiedBytes != int64(n) || a.VerifiedRanges != int64(n) || a.AttemptsRemaining != count-int64(n) {
				t.Fatal(a, e)
			}
		}
		t.Logf("synthetic artifact history ranges=%d mean_full_read=%s (8 reads)", n, time.Since(at)/repetitions)
	}
	// A late historical corruption must still fail closed, not use a cached
	// authorization or unvalidated prefix.
	if _, e = s.db.ExecContext(ctx, "UPDATE operation_events SET safe_detail='CORRUPT' WHERE operation_id=?", fmt.Sprintf("%032x", count)); e != nil {
		t.Fatal(e)
	}
	if _, e = s.Artifact(ctx, "L0", r.ID); !errors.Is(e, ErrState) {
		t.Fatal("corrupt history accepted", e)
	}
}

func TestP4InterruptedExportRetainsReservation(t *testing.T) {
	for _, tc := range []struct {
		name    string
		failure error
		class   string
	}{
		{"timeout", context.DeadlineExceeded, "ARTIFACT_EXPORT_INTERRUPTED_EFFECT_UNVERIFIED"},
		{"low_space", ErrStageSpaceLow, "ARTIFACT_EXPORT_STAGE_SPACE_LOW_EFFECT_UNVERIFIED"},
		{"unverified_space", ErrStageSpaceUnverified, "ARTIFACT_EXPORT_STAGE_SPACE_UNVERIFIED"},
	} {
		t.Run(tc.name, func(t *testing.T) { testExportRefusalRetainsReservation(t, tc.failure, tc.class) })
	}
}

func testExportRefusalRetainsReservation(t *testing.T, failure error, class string) {
	ctx := context.Background()
	s, tok, b := s3OwnedFileFixture(t)
	raw, e := json.Marshal(ArtifactIntent{SourceBoxID: b.UUID, SourcePath: "/tmp/p4-interrupted"})
	if e != nil {
		t.Fatal(e)
	}
	a := transferTestAdmission(b, tok, "p4-interrupted-export")
	a.Action = "artifact_from_file"
	a.SafeIntent = raw
	a.BoxUUID = b.UUID
	a.Incarnation = b.Incarnation
	a.ResourceKey = "box:" + b.Name
	r, e := s.AdmitScoped(ctx, a)
	if e != nil {
		t.Fatal(e)
	}
	// Inject an interrupted effect after one real staged write. Do not use a
	// scheduling-dependent tiny worker deadline as a test fixture.
	if e = (Worker{Store: s}).SubmitFileArtifact(r.ID, func(_ context.Context, dst io.WriteSeeker) (int64, error) {
		n, e := dst.Write([]byte("partial"))
		if e != nil {
			return int64(n), e
		}
		return int64(n), failure
	}); e != nil {
		t.Fatal(e)
	}
	r = waitTransferTest(t, s, r.ID, "UNKNOWN")
	if r.ErrorClass != class || OperationCause(r) != "ARTIFACT_EVIDENCE" {
		t.Fatal(r)
	}
	cap, e := s.ReadStageCapacity(ctx, b.Project)
	if e != nil || cap.Artifacts.ReservedBytes != TransferMaxBytes || cap.Artifacts.ReservedObjects != 1 {
		t.Fatal(cap, e)
	}
	dup, e := s.AdmitScoped(ctx, a)
	if e != nil || !dup.Duplicate || dup.ID != r.ID || dup.State != "UNKNOWN" {
		t.Fatal(dup, e)
	}
}

func TestPremergeArchiveWriterRechecksPinnedSpace(t *testing.T) {
	f, e := os.CreateTemp(t.TempDir(), "archive")
	if e != nil {
		t.Fatal(e)
	}
	defer f.Close()
	calls := 0
	h := sha256.New()
	w := boundedArchiveWriter{ctx: context.Background(), f: f, limit: 64 << 20, h: h, spaceCheck: func(got *os.File) (uint64, error) {
		if got != f {
			t.Fatal("wrong stage")
		}
		calls++
		if calls == 1 {
			return stageSpaceMargin + 64<<20, nil
		}
		return stageSpaceMargin, nil
	}}
	// Write actual small bytes, then place the next periodic checkpoint
	// at the next write; no physical low-space fixture or disk filling.
	if n, e := w.Write([]byte("abc")); e != nil || n != 3 || calls != 1 {
		t.Fatal(n, e, calls)
	}
	if n, e := w.Write([]byte("def")); e != nil || n != 3 || calls != 1 {
		t.Fatal(n, e, calls)
	}
	w.nextSpaceCheck = w.n + 1
	if n, e := w.Write([]byte("g")); !errors.Is(e, ErrStageSpaceLow) || n != 0 || calls != 2 || w.n != 6 {
		t.Fatal(n, e, calls, w.n)
	}
	info, e := f.Stat()
	sum := sha256.Sum256([]byte("abcdef"))
	if e != nil || info.Size() != 6 || !bytes.Equal(h.Sum(nil), sum[:]) {
		t.Fatal(info, e)
	}
	for _, e := range []error{ErrStageSpaceLow, ErrStageSpaceUnverified} {
		class := artifactFailureClass(context.Background(), e, true)
		if OperationCause(Receipt{State: "UNKNOWN", ErrorClass: class}) != "ARTIFACT_EVIDENCE" {
			t.Fatal(class)
		}
	}
}

func TestPremergeStageDirectoryModeParity(t *testing.T) {
	path := filepath.Join(t.TempDir(), "stage")
	if e := os.Mkdir(path, 0700); e != nil {
		t.Fatal(e)
	}
	for _, mode := range []os.FileMode{0500, 0600, 0750, 0777, 0700} {
		if e := os.Chmod(path, mode); e != nil {
			t.Fatal(e)
		}
		_, observed := stageFilesystemSpace(path)
		root, opened := openPrivateStageDirectory(path, false)
		if root != nil {
			root.Close()
		}
		if mode == 0700 {
			if observed != nil || opened != nil {
				t.Fatal(mode, observed, opened)
			}
		} else if !errors.Is(observed, ErrStageSpaceUnverified) || opened == nil {
			t.Fatal(mode, observed, opened)
		}
	}
}

func TestPremergeMalformedArtifactReservationFailsClosed(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	_, tok, e := s.IssueToken(ctx, time.Hour)
	if e != nil {
		t.Fatal(e)
	}
	admit := func(key string) (Receipt, error) {
		return s.AdmitArtifact(ctx, Admission{Layer: "L0", ActorID: tok.ID, TokenID: tok.ID, Key: "premerge-reservation-" + key, RequestID: "test"}, "artifact_begin", ArtifactIntent{Kind: "image", Size: 16, SHA256: hashTransferBytes([]byte("fixture"))})
	}
	first, e := admit("original")
	if e != nil {
		t.Fatal(e)
	}
	if _, e = admit("second"); e != nil {
		t.Fatal(e)
	}
	var original string
	if e = s.db.QueryRow("SELECT safe_intent FROM operations WHERE id=?", first.ID).Scan(&original); e != nil {
		t.Fatal(e)
	}
	for i, bad := range []string{`{}`, `{"size":-1}`, `{"size":"12"}`, `{"size":1.5}`, `{"size":2147483649}`, `{"size":0}`} {
		if _, e = s.db.Exec("UPDATE operations SET safe_intent=? WHERE id=?", bad, first.ID); e != nil {
			t.Fatal(e)
		}
		if _, e = s.ReadStageCapacity(ctx, "L0"); e == nil {
			t.Fatal("invalid capacity accepted", bad)
		}
		if _, e = admit(fmt.Sprintf("refused-%d", i)); e == nil {
			t.Fatal("fresh reservation admitted", bad)
		}
	}
	if _, e = s.db.Exec("UPDATE operations SET safe_intent=? WHERE id=?", original, first.ID); e != nil {
		t.Fatal(e)
	}
	c, e := s.ReadStageCapacity(ctx, "L0")
	if e != nil || c.Artifacts.ReservedObjects != 2 || c.Artifacts.ReservedBytes != 32 {
		t.Fatal(c, e)
	}
	duplicate, e := admit("original")
	if e != nil || !duplicate.Duplicate || duplicate.ID != first.ID {
		t.Fatal(duplicate, e)
	}
}
