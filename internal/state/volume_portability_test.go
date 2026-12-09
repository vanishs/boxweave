package state

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"io"
	"strings"
	"testing"
	"time"
)

func TestVolumePortabilityClaimsAndRecovery(t *testing.T) {
	ctx := context.Background()
	s := newStore(t)
	_, tok, err := s.IssueToken(ctx, time.Hour)
	must := func(err error) {
		t.Helper()
		if err != nil {
			t.Fatal(err)
		}
	}
	must(err)
	const layer = "user-1001"
	const created = "2026-12-09T00:00:00Z"
	base := func(key string) Admission {
		return Admission{Layer: layer, ActorID: tok.ID, TokenID: tok.ID, Key: "volume-portability-" + key, RequestID: key}
	}
	admit := func(action, key, resource string, in VolumeIntent, claims ...string) (Receipt, error) {
		raw, err := json.Marshal(in)
		must(err)
		a := base(key)
		a.Action, a.ResourceKey, a.SafeIntent, a.ResourceKeys = action, resource, raw, claims
		return s.AdmitScoped(ctx, a)
	}
	volume, err := admit("volume_create", "source", volumeNameClaim("source"), VolumeIntent{Name: "source", SizeGiB: 1})
	must(err)
	must(s.Claim(ctx, volume.ID))
	must(s.RecordVolumePreparation(ctx, volume.ID, "default"))
	must(s.RecordVolumeSyncAck(ctx, volume.ID))
	must(s.RecordVolumeIdentity(ctx, volume.ID, "", VolumeIdentityEvidence{Pool: "default", CreatedAt: created}))
	must(s.Verified(ctx, volume.ID))
	raw := []byte("synthetic validated portable archive")
	export, err := admit("volume_export", "export", volumeClaim(volume.ID), VolumeIntent{VolumeID: volume.ID})
	must(err)
	count, reserved, err := readArtifactReservation(ctx, s.db, layer)
	must(err)
	if count != 1 || reserved != ArtifactMaxBytes {
		t.Fatal("missing export reservation", count, reserved)
	}
	if _, err = admit("volume_delete", "delete-busy", volumeClaim(volume.ID), VolumeIntent{VolumeID: volume.ID}); err == nil {
		t.Fatal("source claim not held during export")
	}
	w := Worker{Store: s}
	must(w.SubmitVolumeExport(export.ID, func(_ context.Context, dst io.WriteSeeker) (int64, error) {
		n, err := dst.Write(raw)
		return int64(n), err
	}, func(_ context.Context, f io.ReadSeeker) error {
		got, err := io.ReadAll(f)
		if err != nil || !bytes.Equal(got, raw) {
			return ErrState
		}
		return nil
	}))
	waitTransferTest(t, s, export.ID, "SUCCEEDED")
	a, err := s.Artifact(ctx, layer, export.ID)
	must(err)
	if a.Kind != "volume_backup" || a.State != "SEALED" || a.SourceVolumeID != volume.ID || a.SHA256 != hashTransferBytes(raw) {
		t.Fatal(a)
	}
	if !artifactMatchesLocalReview(a, LocalArtifactReview{Project: layer, ArtifactID: a.ID, Size: a.Size, SHA256: a.SHA256}) {
		t.Fatal("exported Volume archive cannot use reviewed local delivery")
	}
	in := VolumeIntent{Name: "restore", SizeGiB: 2, ImportArtifactID: a.ID}
	imp, err := admit("volume_import", "import", volumeNameClaim(in.Name), in, artifactClaim(a.ID))
	must(err)
	if _, err = s.AdmitArtifact(ctx, base("busy-artifact-delete"), "artifact_delete", ArtifactIntent{ArtifactID: a.ID}); err == nil {
		t.Fatal("import did not retain source artifact claim")
	}
	must(s.Claim(ctx, imp.ID))
	f, err := s.OpenVolumeArtifactForImport(ctx, layer, a.ID, imp.ID)
	must(err)
	got, err := io.ReadAll(f)
	must(err)
	must(f.Close())
	if !bytes.Equal(got, raw) {
		t.Fatal("wrong pinned source bytes")
	}
	if f, err = s.OpenArtifactForImport(ctx, layer, a.ID, imp.ID); err == nil {
		f.Close()
		t.Fatal("root/image import opener accepted volume archive")
	}
	must(s.RecordVolumePreparation(ctx, imp.ID, "default"))
	must(s.NativeAck(ctx, imp.ID, rNative))
	must(s.Unknown(ctx, imp.ID, "VERIFYING", "TEST_LOST_ACK"))
	target, err := s.ReadRecoveryTarget(ctx, layer, imp.ID)
	must(err)
	if target.Volume.Intent.ImportArtifactID != a.ID || target.Volume.TargetPool != "default" {
		t.Fatal(target.Volume)
	}
	req := RecoveryRequest{Layer: layer, ActorID: tok.ID, TokenID: tok.ID, OriginalID: imp.ID, Key: "volume-portability-recovery"}
	proof := RecoveryProof{Kind: RecoverySettle, Reason: "VOLUME_TERMINAL_NO_REPLAY", Fingerprint: strings.Repeat("f", 64), NativeID: rNative, Volume: target.Volume, VolumeCreatedAt: created}
	wrong := proof
	wrong.Volume.Intent.ImportArtifactID = strings.Repeat("a", 32)
	if _, err = s.CommitScopedRecovery(ctx, req, target, wrong); !errors.Is(err, ErrResourceLocked) {
		t.Fatal("wrong artifact recovery accepted", err)
	}
	_, err = s.CommitScopedRecovery(ctx, req, target, proof)
	must(err)
	v, err := s.OwnedVolume(ctx, layer, imp.ID)
	must(err)
	if v.ID == volume.ID || v.Name != in.Name || v.CreatedAt != created {
		t.Fatal(v)
	}
	replay, err := admit("volume_import", "import", volumeNameClaim(in.Name), in, artifactClaim(a.ID))
	must(err)
	if !replay.Duplicate || replay.ID != imp.ID || replay.State != "SUCCEEDED" {
		t.Fatal(replay)
	}
	if _, err = s.Artifact(ctx, layer, a.ID); err != nil {
		t.Fatal("import consumed source artifact", err)
	}
	fileExport, err := admit("volume_file_export", "file-export", volumeClaim(volume.ID), VolumeIntent{VolumeID: volume.ID, FilePath: "/fixture"})
	must(err)
	must(w.SubmitVolumeFileExport(fileExport.ID, func(_ context.Context, dst io.WriteSeeker) (int64, error) {
		n, err := dst.Write(raw)
		return int64(n), err
	}))
	waitTransferTest(t, s, fileExport.ID, "SUCCEEDED")
	fa, err := s.Artifact(ctx, layer, fileExport.ID)
	must(err)
	if fa.Kind != "file" || fa.SourceVolumeID != volume.ID || fa.SourcePath != "/fixture" || fa.SHA256 != hashTransferBytes(raw) {
		t.Fatal(fa)
	}
	fin := VolumeIntent{VolumeID: imp.ID, FilePath: "/imported", ImportArtifactID: fa.ID}
	fileImport, err := admit("volume_file_import", "file-import", volumeClaim(imp.ID), fin, artifactClaim(fa.ID))
	must(err)
	if _, err = s.AdmitArtifact(ctx, base("busy-file-artifact-delete"), "artifact_delete", ArtifactIntent{ArtifactID: fa.ID}); err == nil {
		t.Fatal("file import did not hold artifact claim")
	}
	must(s.Claim(ctx, fileImport.ID))
	ff, meta, err := s.OpenVolumeFileArtifact(ctx, layer, fa.ID, fileImport.ID)
	must(err)
	got, err = io.ReadAll(ff)
	must(err)
	must(ff.Close())
	if !bytes.Equal(got, raw) || meta.SHA256 != fa.SHA256 {
		t.Fatal("wrong sealed file source")
	}
	must(s.RecordVolumeSyncAck(ctx, fileImport.ID))
	must(s.Unknown(ctx, fileImport.ID, "VERIFYING", "TEST_LOST_ACK"))
	fileTarget, err := s.ReadRecoveryTarget(ctx, layer, fileImport.ID)
	must(err)
	if !fileTarget.Volume.SyncAck || fileTarget.Volume.FileArtifactBytes != fa.Size || fileTarget.Volume.FileArtifactSHA256 != fa.SHA256 {
		t.Fatal(fileTarget.Volume)
	}
	fileReq := RecoveryRequest{Layer: layer, ActorID: tok.ID, TokenID: tok.ID, OriginalID: fileImport.ID, Key: "volume-file-portability-recovery"}
	fileProof := RecoveryProof{Kind: RecoverySettle, Reason: "VOLUME_TERMINAL_NO_REPLAY", Fingerprint: strings.Repeat("c", 64), Volume: fileTarget.Volume}
	_, err = s.CommitScopedRecovery(ctx, fileReq, fileTarget, fileProof)
	must(err)
	if replay, err := admit("volume_file_import", "file-import", volumeClaim(imp.ID), fin, artifactClaim(fa.ID)); err != nil || !replay.Duplicate || replay.State != "SUCCEEDED" {
		t.Fatal("file import replay mismatch", replay, err)
	}
}
