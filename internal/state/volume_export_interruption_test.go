package state

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"os"
	"testing"
	"time"
)

// Hold a real worker after writing a partial private stage. Unlike an
// admission-only test this observes the claim while the effect is in flight.
func TestVolumeExportInterruptedWorkerClaims(t *testing.T) {
	for _, action := range []string{"volume_export", "volume_file_export"} {
		t.Run(action, func(t *testing.T) {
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
			admit := func(action, key, resource string, in VolumeIntent) (Receipt, error) {
				raw, err := json.Marshal(in)
				must(err)
				return s.AdmitScoped(ctx, Admission{Layer: layer, ActorID: tok.ID, TokenID: tok.ID,
					Key: "volume-worker-interruption-" + key, RequestID: key, Action: action,
					ResourceKey: resource, SafeIntent: raw})
			}
			volume, err := admit("volume_create", "source", volumeNameClaim("source"), VolumeIntent{Name: "source", SizeGiB: 1})
			must(err)
			must(s.Claim(ctx, volume.ID))
			must(s.RecordVolumePreparation(ctx, volume.ID, "default"))
			must(s.RecordVolumeSyncAck(ctx, volume.ID))
			must(s.RecordVolumeIdentity(ctx, volume.ID, "", VolumeIdentityEvidence{Pool: "default", CreatedAt: "2026-12-09T00:00:00Z"}))
			must(s.Verified(ctx, volume.ID))

			intent := VolumeIntent{VolumeID: volume.ID}
			if action == "volume_file_export" {
				intent.FilePath = "/fixture"
			}
			original, err := admit(action, "interrupted", volumeClaim(volume.ID), intent)
			must(err)
			started, release := make(chan struct{}), make(chan struct{}, 1)
			defer close(release)
			effect := func(ctx context.Context, dst io.WriteSeeker) (int64, error) {
				n, err := dst.Write([]byte("partial fixture"))
				if err != nil {
					return int64(n), err
				}
				close(started)
				select {
				case <-release:
				case <-ctx.Done():
				}
				return int64(n), io.ErrUnexpectedEOF
			}
			w := Worker{Store: s, Budget: 30 * time.Second}
			submit := func(id string, effect BackupExportEffect) error {
				if action == "volume_file_export" {
					return w.SubmitVolumeFileExport(id, effect)
				}
				return w.SubmitVolumeExport(id, effect, func(context.Context, io.ReadSeeker) error { return nil })
			}
			must(submit(original.ID, effect))
			select {
			case <-started:
			case <-time.After(10 * time.Second):
				t.Fatal("worker did not reach partial write")
			}
			live, err := s.Get(ctx, original.ID)
			must(err)
			if live.State != "DISPATCHING" {
				t.Fatal("effect is not in flight", live)
			}
			if _, err := admit("volume_delete", "busy-delete", volumeClaim(volume.ID), VolumeIntent{VolumeID: volume.ID}); err == nil {
				t.Fatal("delete admitted during partial export")
			}
			if _, end, err := s.BeginVolumeFileRead(ctx, layer, volume.ID); err == nil {
				end()
				t.Fatal("read admitted during partial export")
			}
			replay, err := admit(action, "interrupted", volumeClaim(volume.ID), intent)
			must(err)
			if !replay.Duplicate || replay.ID != original.ID || replay.State != "DISPATCHING" {
				t.Fatal("in-flight replay lost original identity", replay)
			}
			// Release the fault injection without closing twice.
			release <- struct{}{}
			waitTransferTest(t, s, original.ID, "FAILED")
			if _, err := s.Artifact(ctx, layer, original.ID); !errors.Is(err, ErrNotFound) {
				t.Fatal("partial stage was published", err)
			}
			root, err := s.openArtifactDirectory(false)
			must(err)
			_, err = root.Lstat(original.ID)
			must(root.Close())
			if !errors.Is(err, os.ErrNotExist) {
				t.Fatal("partial private stage remained", err)
			}
			count, reserved, err := readArtifactReservation(ctx, s.db, layer)
			must(err)
			if count != 0 || reserved != 0 {
				t.Fatal("discarded stage retained reservation", count, reserved)
			}
			replay, err = admit(action, "interrupted", volumeClaim(volume.ID), intent)
			must(err)
			if !replay.Duplicate || replay.ID != original.ID || replay.State != "FAILED" {
				t.Fatal("terminal replay changed original", replay)
			}
			_, end, err := s.BeginVolumeFileRead(ctx, layer, volume.ID)
			must(err)
			end()
			fresh, err := admit(action, "fresh", volumeClaim(volume.ID), intent)
			must(err)
			must(submit(fresh.ID, func(_ context.Context, dst io.WriteSeeker) (int64, error) {
				n, err := dst.Write([]byte("complete fixture"))
				return int64(n), err
			}))
			waitTransferTest(t, s, fresh.ID, "SUCCEEDED")
			artifact, err := s.Artifact(ctx, layer, fresh.ID)
			must(err)
			if artifact.State != "SEALED" || artifact.SHA256 != hashTransferBytes([]byte("complete fixture")) {
				t.Fatal("fresh export not verified", artifact)
			}
		})
	}
}
