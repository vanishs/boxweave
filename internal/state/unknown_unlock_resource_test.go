package state

import (
	"bytes"
	"context"
	"os"
	"testing"
)

func TestUnlockUnknownArtifactBecomesHistory(t *testing.T) {
	ctx := context.Background()
	s, tok, b := s3OwnedFileFixture(t)
	w := Worker{Store: s}
	data := []byte("abcdefg")
	start, err := s.AdmitArtifact(ctx, transferTestAdmission(b, tok, "unlock-art-begin"), "artifact_begin", ArtifactIntent{Kind: "file", Size: 7, SHA256: hashTransferBytes(data), ChunkBytes: 4, MaxRangeAttempts: 3})
	if err != nil {
		t.Fatal(err)
	}
	if err = w.SubmitArtifact(start.ID, nil); err != nil {
		t.Fatal(err)
	}
	waitTransferTest(t, s, start.ID, "SUCCEEDED")
	first := data[:4]
	chunk, err := s.AdmitArtifact(ctx, transferTestAdmission(b, tok, "unlock-art-first"), "artifact_chunk", ArtifactIntent{ArtifactID: start.ID, Size: 4, SHA256: hashTransferBytes(first)})
	if err != nil {
		t.Fatal(err)
	}
	if err = w.SubmitArtifact(chunk.ID, first); err != nil {
		t.Fatal(err)
	}
	waitTransferTest(t, s, chunk.ID, "SUCCEEDED")
	tail := data[4:]
	pending, err := s.AdmitArtifact(ctx, transferTestAdmission(b, tok, "unlock-art-tail"), "artifact_chunk", ArtifactIntent{ArtifactID: start.ID, Offset: 4, Size: 3, SHA256: hashTransferBytes(tail)})
	if err != nil {
		t.Fatal(err)
	}
	if err = s.Claim(ctx, pending.ID); err != nil {
		t.Fatal(err)
	}
	a, err := s.Artifact(ctx, b.Project, start.ID)
	if err != nil {
		t.Fatal(err)
	}
	root, err := s.openArtifactDirectory(false)
	if err != nil {
		t.Fatal(err)
	}
	f, err := openTransferStage(root, a.ID, a.identity, os.O_RDWR)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = f.WriteAt([]byte("xxx"), 4); err != nil {
		t.Fatal(err)
	}
	f.Close()
	root.Close()
	if _, err = s.Recover(ctx); err != nil {
		t.Fatal(err)
	}
	if err = s.RecoverArtifactRanges(ctx); err != nil {
		t.Fatal(err)
	}
	got, err := s.Get(ctx, pending.ID)
	if err != nil || got.State != "UNKNOWN" {
		t.Fatalf("artifact chunk: %+v %v", got, err)
	}
	beforeCount, _, err := readArtifactReservation(ctx, s.db, b.Project)
	if err != nil || beforeCount < 1 {
		t.Fatalf("reservation before unlock: %d %v", beforeCount, err)
	}
	if _, err = s.AdmitArtifact(ctx, transferTestAdmission(b, tok, "unlock-art-abort-before"), "artifact_abort", ArtifactIntent{ArtifactID: start.ID}); err == nil {
		t.Fatal("unreleased UNKNOWN artifact abort was admitted")
	}
	if _, err = s.UnlockUnknown(ctx, RecoveryRequest{Layer: b.Project, ActorID: tok.ID, TokenID: tok.ID, OriginalID: pending.ID, Key: "unlock-art-release-key"}); err != nil {
		t.Fatal(err)
	}
	afterCount, _, err := readArtifactReservation(ctx, s.db, b.Project)
	if err != nil || afterCount != 0 {
		t.Fatalf("unlocked UNKNOWN artifact still reserved: %d %v", afterCount, err)
	}
	if _, err = s.AdmitArtifact(ctx, transferTestAdmission(b, tok, "unlock-art-continue"), "artifact_chunk", ArtifactIntent{ArtifactID: start.ID, Offset: 4, Size: 3, SHA256: hashTransferBytes(tail)}); err == nil {
		t.Fatal("unlocked UNKNOWN artifact continued")
	}
	abort, err := s.AdmitArtifact(ctx, transferTestAdmission(b, tok, "unlock-art-abort-after"), "artifact_abort", ArtifactIntent{ArtifactID: start.ID})
	if err != nil {
		t.Fatal(err)
	}
	if err = w.SubmitArtifact(abort.ID, nil); err != nil {
		t.Fatal(err)
	}
	waitTransferTest(t, s, abort.ID, "SUCCEEDED")
	if _, err = s.Artifact(ctx, b.Project, start.ID); err == nil {
		t.Fatal("aborted historical artifact still readable")
	}
	if err = s.RecoverArtifactRanges(ctx); err != nil {
		t.Fatalf("restart recovery after abort: %v", err)
	}
	orig, err := s.Get(ctx, pending.ID)
	if err != nil || orig.State != "UNKNOWN" {
		t.Fatalf("original changed: %+v %v", orig, err)
	}
}

func TestUnlockUnknownTransferBecomesHistory(t *testing.T) {
	ctx := context.Background()
	s, tok, b := s3OwnedFileFixture(t)
	data := bytes.Repeat([]byte("r"), int(TransferDefaultChunkBytes+7))
	begin := beginTransferTest(t, s, b, tok, "unlock-xfer-begin", int64(len(data)), hashTransferBytes(data))
	w := Worker{Store: s}
	first := data[:TransferDefaultChunkBytes]
	rec := admitTransferTest(t, s, b, tok, "unlock-xfer-first", TransferRequest{Mode: "chunk", TransferID: begin.ID, Size: int64(len(first)), SHA256: hashTransferBytes(first)})
	if err := w.SubmitFileTransfer(rec.ID, first, nil, nil); err != nil {
		t.Fatal(err)
	}
	waitTransferTest(t, s, rec.ID, "SUCCEEDED")
	tail := data[TransferDefaultChunkBytes:]
	req := TransferRequest{Mode: "chunk", TransferID: begin.ID, Offset: TransferDefaultChunkBytes, Size: int64(len(tail)), SHA256: hashTransferBytes(tail)}
	pending := admitTransferTest(t, s, b, tok, "unlock-xfer-pending", req)
	if err := s.Claim(ctx, pending.ID); err != nil {
		t.Fatal(err)
	}
	tr, err := readTransfer(ctx, s.db, b.Project, begin.ID)
	if err != nil {
		t.Fatal(err)
	}
	if err = s.writeTransferRange(ctx, tr.StageID, tr.Identity, req.Offset, tail, req.SHA256); err != nil {
		t.Fatal(err)
	}
	root, err := s.openTransferDirectory(false)
	if err != nil {
		t.Fatal(err)
	}
	f, err := openTransferStage(root, tr.StageID, tr.Identity, os.O_RDWR)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = f.WriteAt([]byte("X"), 0); err != nil {
		t.Fatal(err)
	}
	if err = f.Sync(); err != nil {
		t.Fatal(err)
	}
	f.Close()
	root.Close()
	if _, err = s.Recover(ctx); err != nil {
		t.Fatal(err)
	}
	if err = s.RecoverFileTransfers(ctx); err != nil {
		t.Fatal(err)
	}
	got, err := s.Get(ctx, pending.ID)
	if err != nil || got.State != "UNKNOWN" {
		t.Fatalf("transfer chunk: %+v %v", got, err)
	}
	beforeN, _, err := readTransferReservation(ctx, s.db)
	if err != nil || beforeN < 1 {
		t.Fatalf("transfer reservation before unlock: %d %v", beforeN, err)
	}
	if _, err = s.AdmitFileTransfer(ctx, transferTestAdmission(b, tok, "unlock-xfer-abort-before"), TransferRequest{Mode: "abort", TransferID: begin.ID}, OwnedBox{}, b); err == nil {
		t.Fatal("unreleased UNKNOWN transfer abort was admitted")
	}
	if _, err = s.UnlockUnknown(ctx, RecoveryRequest{Layer: b.Project, ActorID: tok.ID, TokenID: tok.ID, OriginalID: pending.ID, Key: "unlock-xfer-release-key"}); err != nil {
		t.Fatal(err)
	}
	afterN, _, err := readTransferReservation(ctx, s.db)
	if err != nil || afterN != 0 {
		t.Fatalf("unlocked UNKNOWN transfer still reserved: %d %v", afterN, err)
	}
	snap := &DiagnosticSnapshot{store: s}
	blockers, err := snap.ReviewForwardPersistentWork(ctx)
	if err != nil {
		t.Fatal(err)
	}
	for _, blocker := range blockers {
		if blocker.Domain == "file_transfers" || blocker.Domain == "file_transfer_ranges" {
			t.Fatalf("unlocked UNKNOWN transfer still blocked upgrade: %+v", blockers)
		}
	}
	if _, err = s.AdmitFileTransfer(ctx, transferTestAdmission(b, tok, "unlock-xfer-continue"), req, OwnedBox{}, b); err == nil {
		t.Fatal("unlocked UNKNOWN transfer continued")
	}
	abort := admitTransferTest(t, s, b, tok, "unlock-xfer-abort-after", TransferRequest{Mode: "abort", TransferID: begin.ID})
	if err = w.SubmitFileTransfer(abort.ID, nil, nil, nil); err != nil {
		t.Fatal(err)
	}
	waitTransferTest(t, s, abort.ID, "SUCCEEDED")
	if err = s.RecoverFileTransfers(ctx); err != nil {
		t.Fatalf("restart recovery after transfer abort: %v", err)
	}
	orig, err := s.Get(ctx, pending.ID)
	if err != nil || orig.State != "UNKNOWN" {
		t.Fatalf("original changed: %+v %v", orig, err)
	}
}
