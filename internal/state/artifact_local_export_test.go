package state

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"io"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func localExportFixture(t *testing.T, data []byte) (*Store, Token, OwnedBox, LocalArtifactReview, string, string) {
	t.Helper()
	ctx := context.Background()
	s, tok, b := s3OwnedFileFixture(t)
	raw, _ := json.Marshal(ArtifactIntent{SourceBoxID: b.UUID, SourcePath: "/tmp/local-export-synthetic"})
	a := transferTestAdmission(b, tok, "local-export-fixture")
	a.Action, a.SafeIntent, a.BoxUUID, a.Incarnation, a.ResourceKey = "artifact_from_file", raw, b.UUID, b.Incarnation, "box:"+b.Name
	r, err := s.AdmitScoped(ctx, a)
	if err != nil {
		t.Fatal(err)
	}
	w := Worker{Store: s}
	if err = w.SubmitFileArtifact(r.ID, func(_ context.Context, dst io.WriteSeeker) (int64, error) {
		n, e := dst.Write(data)
		return int64(n), e
	}); err != nil {
		t.Fatal(err)
	}
	waitTransferTest(t, s, r.ID, "SUCCEEDED")
	ledger := strings.TrimSuffix(s.execArchiveDir, ".exec-archive")
	dir := filepath.Join(t.TempDir(), "delivery")
	if err = os.Mkdir(dir, 0700); err != nil {
		t.Fatal(err)
	}
	return s, tok, b, LocalArtifactReview{Project: b.Project, ArtifactID: r.ID, Size: int64(len(data)), SHA256: hashTransferBytes(data)}, ledger, dir
}

func TestLocalArtifactExportVerifiedAndNoClobber(t *testing.T) {
	for _, data := range [][]byte{nil, bytes.Repeat([]byte("synthetic"), 65536)} {
		t.Run(hashTransferBytes(data)[:8], func(t *testing.T) {
			s, _, _, review, ledger, dir := localExportFixture(t, data)
			check := func() error { return nil }
			out, err := exportLocalArtifact(context.Background(), ledger, dir, uint32(os.Geteuid()), review, check)
			if err != nil || out.Status != "VERIFIED_COPY" || out.SHA256 != review.SHA256 {
				t.Fatal(out, err)
			}
			got, err := os.ReadFile(out.Path)
			info, se := os.Stat(out.Path)
			if err != nil || se != nil || !bytes.Equal(got, data) || info.Mode().Perm() != 0600 {
				t.Fatal("copy mismatch", err, se)
			}
			if _, err := exportLocalArtifact(context.Background(), ledger, dir, uint32(os.Geteuid()), review, check); err == nil {
				t.Fatal("overwrote existing copy")
			}
			after, err := os.ReadFile(out.Path)
			a, ae := s.Artifact(context.Background(), review.Project, review.ArtifactID)
			if err != nil || ae != nil || a.State != "SEALED" || !bytes.Equal(after, data) {
				t.Fatal("source or output changed", err, ae)
			}
			entries, err := os.ReadDir(dir)
			if err != nil || len(entries) != 1 {
				t.Fatal("unexpected local residue", err)
			}
		})
	}
}

func TestLocalArtifactExportRejectsAndPreserves(t *testing.T) {
	for _, fault := range []string{"wrong-project", "wrong-id", "wrong-size", "wrong-hash", "missing-ledger", "unsafe-directory", "symlink-directory", "symlink-target", "special-target", "tampered", "pending-delete", "cancel", "competing-target", "changed-directory"} {
		t.Run(fault, func(t *testing.T) {
			ctx, cancel := context.WithCancel(context.Background())
			defer cancel()
			s, tok, b, review, ledger, dir := localExportFixture(t, []byte("synthetic data"))
			checks := 0
			target := filepath.Join(dir, review.ArtifactID+".bin")
			check := func() error {
				checks++
				if checks != 2 {
					return nil
				}
				switch fault {
				case "cancel":
					cancel()
					return ctx.Err()
				case "pending-delete":
					_, err := s.AdmitArtifact(ctx, transferTestAdmission(b, tok, "local-export-delete"), "artifact_delete", ArtifactIntent{ArtifactID: review.ArtifactID})
					return err
				case "competing-target":
					return os.WriteFile(target, []byte("winner"), 0600)
				case "changed-directory":
					if err := os.Rename(dir, dir+".old"); err != nil {
						return err
					}
					return os.Mkdir(dir, 0700)
				}
				return nil
			}
			var err error
			switch fault {
			case "wrong-project":
				review.Project = "foreign"
			case "wrong-id":
				review.ArtifactID = strings.Repeat("a", 32)
			case "wrong-size":
				review.Size++
			case "wrong-hash":
				review.SHA256 = strings.Repeat("0", 64)
			case "missing-ledger":
				ledger += ".missing"
			case "unsafe-directory":
				err = os.Chmod(dir, 0755)
			case "symlink-directory":
				err = os.Symlink(dir, dir+".link")
				dir += ".link"
			case "symlink-target":
				err = os.Symlink("absent", target)
			case "special-target":
				err = os.Mkdir(target, 0700)
			case "tampered":
				err = os.WriteFile(ledger+".artifact-stage/"+review.ArtifactID, []byte("tampered data!"), 0600)
			}
			if err != nil {
				t.Fatal(err)
			}
			if _, err = exportLocalArtifact(ctx, ledger, dir, uint32(os.Geteuid()), review, check); err == nil || errors.Is(err, ErrLocalArtifactUnconfirmed) {
				t.Fatal("expected prepublication refusal", err)
			}
			entries, err := os.ReadDir(dir)
			if err != nil {
				t.Fatal(err)
			}
			expected := 0
			if fault == "competing-target" || fault == "symlink-target" || fault == "special-target" {
				expected = 1
			}
			if len(entries) != expected {
				t.Fatal("unexpected destination effects", entries)
			}
			if fault == "competing-target" {
				got, err := os.ReadFile(target)
				if err != nil || string(got) != "winner" {
					t.Fatal("competing output overwritten", err)
				}
			}
			if fault == "missing-ledger" {
				if _, err := os.Lstat(ledger); !os.IsNotExist(err) {
					t.Fatal("created missing ledger", err)
				}
			}
			if fault == "changed-directory" {
				old, err := os.ReadDir(dir + ".old")
				if err != nil || len(old) != 0 {
					t.Fatal("renamed directory retained unexpected output", err)
				}
			}
		})
	}
}
