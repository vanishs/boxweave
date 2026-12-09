package state

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"testing"
	"time"
)

// Abruptly exit only a test subprocess with a private ledger and stage.
// No native service, live controller, or unrelated process is touched.
func TestVolumeExportProcessExitPreservesOriginal(t *testing.T) {
	ctx := context.Background()
	if os.Getenv("BW_VOLUME_EXPORT_EXIT_CHILD") == "1" {
		s, err := Open(os.Getenv("BW_VOLUME_EXPORT_EXIT_DB"))
		if err != nil {
			t.Fatal(err)
		}
		id := os.Getenv("BW_VOLUME_EXPORT_EXIT_ID")
		r, err := s.Get(ctx, id)
		if err != nil || r.State != "ADMITTED" {
			t.Fatal(r, err)
		}
		effect := func(_ context.Context, dst io.WriteSeeker) (int64, error) {
			n, err := dst.Write([]byte("partial fixture"))
			if err != nil || n != len("partial fixture") {
				return int64(n), errors.New("partial stage write failed")
			}
			if err := dst.(*boundedArchiveWriter).f.Sync(); err != nil {
				return int64(n), err
			}
			// Leave the original DISPATCHING and the private partial stage.
			// The exit code is the witness that the worker reached this boundary.
			os.Exit(79)
			return 0, nil
		}
		w := Worker{Store: s}
		if r.Action == "volume_export" {
			err = w.SubmitVolumeExport(id, effect, func(context.Context, io.ReadSeeker) error { return nil })
		} else if r.Action == "volume_file_export" {
			err = w.SubmitVolumeFileExport(id, effect)
		} else {
			t.Fatal("unexpected action", r.Action)
		}
		if err != nil {
			t.Fatal(err)
		}
		time.Sleep(10 * time.Second)
		t.Fatal("worker did not reach process-exit boundary")
	}
	for _, action := range []string{"volume_export", "volume_file_export"} {
		t.Run(action, func(t *testing.T) {
			must := func(err error) {
				t.Helper()
				if err != nil {
					t.Fatal(err)
				}
			}
			dir := t.TempDir()
			must(os.Chmod(dir, 0700))
			db := filepath.Join(dir, "ledger.db")
			s, err := Open(db)
			must(err)
			_, tok, err := s.IssueToken(ctx, time.Hour)
			must(err)
			const layer = "user-1001"
			intent := func(action, key, resource string, in VolumeIntent) Admission {
				raw, err := json.Marshal(in)
				must(err)
				return Admission{Layer: layer, ActorID: tok.ID, TokenID: tok.ID, Key: "volume-process-exit-" + key, RequestID: key, Action: action, ResourceKey: resource, SafeIntent: raw}
			}
			v, err := s.AdmitScoped(ctx, intent("volume_create", "source", volumeNameClaim("source"), VolumeIntent{Name: "source", SizeGiB: 1}))
			must(err)
			must(s.Claim(ctx, v.ID))
			must(s.RecordVolumePreparation(ctx, v.ID, "default"))
			must(s.RecordVolumeSyncAck(ctx, v.ID))
			must(s.RecordVolumeIdentity(ctx, v.ID, "", VolumeIdentityEvidence{Pool: "default", CreatedAt: "2026-12-09T00:00:00Z"}))
			must(s.Verified(ctx, v.ID))
			in := VolumeIntent{VolumeID: v.ID}
			if action == "volume_file_export" {
				in.FilePath = "/fixture"
			}
			a := intent(action, "export", volumeClaim(v.ID), in)
			original, err := s.AdmitScoped(ctx, a)
			must(err)
			stage := filepath.Join(s.artifactDirectory(), original.ID)
			must(s.Close())
			childCtx, cancel := context.WithTimeout(ctx, 20*time.Second)
			defer cancel()
			cmd := exec.CommandContext(childCtx, os.Args[0], "-test.run=^TestVolumeExportProcessExitPreservesOriginal$")
			cmd.Env = append(os.Environ(), "BW_VOLUME_EXPORT_EXIT_CHILD=1", "BW_VOLUME_EXPORT_EXIT_DB="+db, "BW_VOLUME_EXPORT_EXIT_ID="+original.ID)
			output, err := cmd.CombinedOutput()
			var exit *exec.ExitError
			if !errors.As(err, &exit) || exit.ExitCode() != 79 {
				t.Fatalf("worker did not exit at the verified stage boundary: %v %s", err, output)
			}
			s, err = Open(db)
			must(err)
			defer s.Close()
			got, err := s.Get(ctx, original.ID)
			must(err)
			if got.State != "DISPATCHING" || got.NativeOperationID != "" {
				t.Fatal("lost pre-restart original", got)
			}
			n, err := s.Recover(ctx)
			must(err)
			if n != 1 {
				t.Fatal("unexpected recover count", n)
			}
			must(s.RecoverArtifactRanges(ctx))
			got, err = s.Get(ctx, original.ID)
			must(err)
			if got.State != "UNKNOWN" || got.ErrorClass != "PROCESS_RESTART_OR_LOST_ACK" {
				t.Fatal("uncertain original not retained", got)
			}
			replay, err := s.AdmitScoped(ctx, a)
			must(err)
			if !replay.Duplicate || replay.ID != original.ID || replay.State != "UNKNOWN" {
				t.Fatal("lost original replay", replay)
			}
			fresh := a
			fresh.Key += "-new"
			if _, err = s.AdmitScoped(ctx, fresh); err == nil {
				t.Fatal("fresh export admitted while UNKNOWN")
			}
			if _, end, err := s.BeginVolumeFileRead(ctx, layer, v.ID); err == nil {
				end()
				t.Fatal("read admitted while UNKNOWN")
			}
			if _, err := s.Artifact(ctx, layer, original.ID); !errors.Is(err, ErrNotFound) {
				t.Fatal("incomplete stage published", err)
			}
			raw, err := os.ReadFile(stage)
			must(err)
			if string(raw) != "partial fixture" {
				t.Fatal("partial stage changed")
			}
			count, reserved, err := readArtifactReservation(ctx, s.db, layer)
			must(err)
			want := int64(ArtifactMaxBytes)
			if action == "volume_file_export" {
				want = TransferMaxBytes
			}
			if count != 1 || reserved != want {
				t.Fatal("uncertain original lost its reservation", count, reserved)
			}
			w := Worker{Store: s}
			effect := func(context.Context, io.WriteSeeker) (int64, error) { t.Error("unexpected redispatch"); return 0, nil }
			if action == "volume_export" {
				err = w.SubmitVolumeExport(original.ID, effect, func(context.Context, io.ReadSeeker) error { return nil })
			} else {
				err = w.SubmitVolumeFileExport(original.ID, effect)
			}
			if !errors.Is(err, ErrState) {
				t.Fatal("worker accepted uncertain original", err)
			}
			if n, err = s.Recover(ctx); err != nil || n != 0 {
				t.Fatal("repeat startup changed original", n, err)
			}
		})
	}
}
