package state

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"testing"
)

func TestArtifactHostDeliveryOriginalAndReplay(t *testing.T) {
	for _, data := range [][]byte{nil, []byte("delivery synthetic bytes")} {
		t.Run(hashTransferBytes(data)[:8], func(t *testing.T) {
			ctx := context.Background()
			s, tok, b, review, _, dir := localExportFixture(t, data)
			in := ArtifactIntent{ArtifactID: review.ArtifactID, Size: review.Size, SHA256: review.SHA256, DeliveryFilename: "result.bin"}
			a := transferTestAdmission(b, tok, "host-delivery-original")
			wrong := in
			wrong.SHA256 = hashTransferBytes([]byte("wrong"))
			if _, e := s.AdmitArtifact(ctx, a, "artifact_export_local", wrong); e == nil {
				t.Fatal("wrong digest admitted")
			}
			r, e := s.AdmitArtifact(ctx, a, "artifact_export_local", in)
			if e != nil {
				t.Fatal(e)
			}
			dup, e := s.AdmitArtifact(ctx, a, "artifact_export_local", in)
			if e != nil || !dup.Duplicate || dup.ID != r.ID {
				t.Fatal(dup, e)
			}
			if _, e = s.AdmitArtifact(ctx, transferTestAdmission(b, tok, "host-delivery-delete"), "artifact_delete", ArtifactIntent{ArtifactID: review.ArtifactID}); !errors.Is(e, ErrResourceLocked) {
				t.Fatal("missing artifact claim", e)
			}
			if e = s.Claim(ctx, r.ID); e != nil {
				t.Fatal(e)
			}
			(Worker{Store: s}).deliverArtifact(ctx, r.ID, b.Project, in, dir, uint32(os.Geteuid()))
			waitTransferTest(t, s, r.ID, "SUCCEEDED")
			got, e := os.ReadFile(filepath.Join(dir, "result.bin"))
			if e != nil || string(got) != string(data) {
				t.Fatal("bad copy", e)
			}
			dup, e = s.AdmitArtifact(ctx, a, "artifact_export_local", in)
			if e != nil || dup.ArtifactDelivery == nil || dup.ArtifactDelivery.SHA256 != review.SHA256 || dup.ArtifactDelivery.Path != filepath.Join(LocalArtifactDeliveryDirectory, "result.bin") {
				t.Fatal(dup, e)
			}
			second, e := s.AdmitArtifact(ctx, transferTestAdmission(b, tok, "host-delivery-collision"), "artifact_export_local", in)
			if e != nil {
				t.Fatal(e)
			}
			if e = s.Claim(ctx, second.ID); e != nil {
				t.Fatal(e)
			}
			(Worker{Store: s}).deliverArtifact(ctx, second.ID, b.Project, in, dir, uint32(os.Geteuid()))
			waitTransferTest(t, s, second.ID, "FAILED")
			receipt, e := s.GetScopedOperation(ctx, b.Project, tok.ID, second.ID)
			if e != nil || receipt.ErrorClass != "ARTIFACT_DELIVERY_DESTINATION_EXISTS" || receipt.ArtifactDelivery != nil {
				t.Fatal(receipt, e)
			}
			// Artifact deletion does not remove a previously delivered copy.
			del, e := s.AdmitArtifact(ctx, transferTestAdmission(b, tok, "host-delivery-delete-after"), "artifact_delete", ArtifactIntent{ArtifactID: review.ArtifactID})
			if e != nil {
				t.Fatal(e)
			}
			if e = (Worker{Store: s}).SubmitArtifact(del.ID, nil); e != nil {
				t.Fatal(e)
			}
			waitTransferTest(t, s, del.ID, "SUCCEEDED")
			got, e = os.ReadFile(filepath.Join(dir, "result.bin"))
			if e != nil || string(got) != string(data) {
				t.Fatal("delivered bytes changed", e)
			}
		})
	}
}

func TestArtifactHostDeliveryRevocationAndUnconfirmedOriginal(t *testing.T) {
	for _, fault := range []string{"revoked", "settlement-fault"} {
		t.Run(fault, func(t *testing.T) {
			ctx := context.Background()
			s, tok, b, review, _, dir := localExportFixture(t, []byte("synthetic delivery"))
			in := ArtifactIntent{ArtifactID: review.ArtifactID, Size: review.Size, SHA256: review.SHA256}
			a := transferTestAdmission(b, tok, "host-delivery-"+fault)
			r, e := s.AdmitArtifact(ctx, a, "artifact_export_local", in)
			if e != nil {
				t.Fatal(e)
			}
			if e = s.Claim(ctx, r.ID); e != nil {
				t.Fatal(e)
			}
			if fault == "revoked" {
				if e = s.RevokeToken(ctx, tok.ID); e != nil {
					t.Fatal(e)
				}
			} else {
				_, e = s.db.Exec(`CREATE TRIGGER delivery_finish_fault BEFORE UPDATE ON operations
                WHEN NEW.action='artifact_export_local' AND NEW.state='SUCCEEDED'
                BEGIN SELECT RAISE(ABORT,'synthetic settlement fault'); END`)
				if e != nil {
					t.Fatal(e)
				}
			}
			(Worker{Store: s}).deliverArtifact(ctx, r.ID, b.Project, in, dir, uint32(os.Geteuid()))
			path := filepath.Join(dir, review.ArtifactID+".bin")
			if fault == "revoked" {
				waitTransferTest(t, s, r.ID, "FAILED")
				if _, e = os.Lstat(path); !os.IsNotExist(e) {
					t.Fatal("revoked output", e)
				}
			} else {
				waitTransferTest(t, s, r.ID, "UNKNOWN")
				got, e := os.ReadFile(path)
				if e != nil || string(got) != "synthetic delivery" {
					t.Fatal("lost uncertain output", e)
				}
				dup, e := s.AdmitArtifact(ctx, a, "artifact_export_local", in)
				if e != nil || !dup.Duplicate || dup.ID != r.ID || dup.State != "UNKNOWN" || dup.ArtifactDelivery != nil {
					t.Fatal(dup, e)
				}
			}
		})
	}
}
