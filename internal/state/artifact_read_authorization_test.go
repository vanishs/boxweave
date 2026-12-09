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

func TestArtifactReadAuthorizationAtSeal(t *testing.T) {
	for _, action := range []string{"artifact_from_file", "volume_file_export", "volume_export"} {
		t.Run(action, func(t *testing.T) {
			ctx := context.Background()
			s, tok, box := s3OwnedFileFixture(t)
			must := func(err error) {
				t.Helper()
				if err != nil {
					t.Fatal(err)
				}
			}
			admission := transferTestAdmission(box, tok, "seal-revocation-"+action)
			admission.Action = action
			if action == "artifact_from_file" {
				admission.BoxUUID, admission.Incarnation = box.UUID, box.Incarnation
				admission.ResourceKey = "box:" + box.Name
				raw, err := json.Marshal(ArtifactIntent{SourceBoxID: box.UUID, SourcePath: "/tmp/fixture"})
				must(err)
				admission.SafeIntent = raw
			} else {
				// Only the original verified fixture Volume is used. No native
				// dispatch or installed controller is involved in this test.
				create := transferTestAdmission(box, tok, "seal-revocation-create")
				create.Action, create.ResourceKey = "volume_create", volumeNameClaim("fixture")
				raw, err := json.Marshal(VolumeIntent{Name: "fixture", SizeGiB: 1})
				must(err)
				create.SafeIntent = raw
				v, err := s.AdmitScoped(ctx, create)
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
				raw, err = json.Marshal(in)
				must(err)
				admission.SafeIntent, admission.ResourceKey = raw, volumeClaim(v.ID)
			}
			original, err := s.AdmitScoped(ctx, admission)
			must(err)
			revoked := make(chan error, 1)
			effect := func(ctx context.Context, dst io.WriteSeeker) (int64, error) {
				n, err := dst.Write([]byte("complete private test fixture"))
				if err != nil {
					return int64(n), err
				}
				if action != "volume_export" {
					err = s.RevokeToken(ctx, tok.ID)
					revoked <- err
				}
				return int64(n), err
			}
			// For archives, revoke only after streaming and digest verification,
			// during the final archive validation. A post-stream guard alone
			// cannot protect this publication boundary.
			validate := func(ctx context.Context, _ io.ReadSeeker) error {
				err := s.RevokeToken(ctx, tok.ID)
				revoked <- err
				return err
			}
			w := Worker{Store: s, Budget: 20 * time.Second}
			switch action {
			case "artifact_from_file":
				err = w.SubmitFileArtifact(original.ID, effect)
			case "volume_file_export":
				err = w.SubmitVolumeFileExport(original.ID, effect)
			case "volume_export":
				err = w.SubmitVolumeExport(original.ID, effect, validate)
			}
			must(err)
			select {
			case err = <-revoked:
				must(err)
			case <-time.After(10 * time.Second):
				t.Fatal("did not reach revocation boundary")
			}
			want := "FAILED"
			if action == "artifact_from_file" {
				want = "UNKNOWN"
			}
			r := waitTransferTest(t, s, original.ID, want)
			if r.State != want {
				t.Fatal(r)
			}
			if _, err = s.Artifact(ctx, box.Project, original.ID); !errors.Is(err, ErrNotFound) {
				t.Fatal("revoked export published", err)
			}
			count, reserved, err := readArtifactReservation(ctx, s.db, box.Project)
			must(err)
			if action != "artifact_from_file" {
				root, err := s.openArtifactDirectory(false)
				must(err)
				_, err = root.Lstat(original.ID)
				must(root.Close())
				if !errors.Is(err, os.ErrNotExist) || count != 0 || reserved != 0 {
					t.Fatal("revoked Volume stage not discarded", err, count, reserved)
				}
			} else if count != 1 || reserved != TransferMaxBytes {
				t.Fatal("existing uncertain Box file export reservation not preserved", count, reserved)
			}
		})
	}
}
