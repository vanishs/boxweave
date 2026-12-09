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

	"golang.org/x/sys/unix"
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
			if _, err := exportLocalArtifact(context.Background(), ledger, dir, uint32(os.Geteuid()), review, check); err == nil || LocalArtifactFailureClass(err) != "LOCAL_ARTIFACT_DESTINATION_EXISTS" {
				t.Fatal("overwrote or misclassified existing copy", err)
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
	for _, fault := range []string{"wrong-project", "wrong-id", "wrong-size", "wrong-hash", "missing-ledger", "unsafe-directory", "symlink-directory", "symlink-target", "special-target", "tampered", "source-replaced", "stage-replaced", "pending-delete", "unknown-delete", "removed", "cancel", "competing-target", "changed-directory"} {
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
				case "pending-delete", "unknown-delete", "removed":
					r, err := s.AdmitArtifact(ctx, transferTestAdmission(b, tok, "local-export-delete"), "artifact_delete", ArtifactIntent{ArtifactID: review.ArtifactID})
					if err != nil {
						t.Fatal(err)
					}
					switch fault {
					case "unknown-delete":
						if err := s.Claim(ctx, r.ID); err != nil {
							t.Fatal(err)
						}
						if err := s.Unknown(ctx, r.ID, "DISPATCHING", "TEST_UNCERTAIN"); err != nil {
							t.Fatal(err)
						}
					case "removed":
						if err := (Worker{Store: s}).SubmitArtifact(r.ID, nil); err != nil {
							t.Fatal(err)
						}
						waitTransferTest(t, s, r.ID, "SUCCEEDED")
					}
				case "competing-target":
					if err := os.WriteFile(target, []byte("winner"), 0600); err != nil {
						t.Fatal(err)
					}
				case "source-replaced":
					p := ledger + ".artifact-stage/" + review.ArtifactID
					if err := os.Rename(p, p+".old"); err != nil {
						t.Fatal(err)
					}
					if err := os.WriteFile(p, []byte("synthetic data"), 0600); err != nil {
						t.Fatal(err)
					}
				case "stage-replaced":
					entries, err := filepath.Glob(filepath.Join(dir, "*.partial"))
					if err != nil || len(entries) != 1 {
						t.Fatal("stage not observed", err)
					}
					if err := os.Rename(entries[0], entries[0]+".old"); err != nil {
						t.Fatal(err)
					}
					if err := os.WriteFile(entries[0], []byte("replacement"), 0600); err != nil {
						t.Fatal(err)
					}
				case "changed-directory":
					if err := os.Rename(dir, dir+".old"); err != nil {
						t.Fatal(err)
					}
					if err := os.Mkdir(dir, 0700); err != nil {
						t.Fatal(err)
					}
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
			wantClass := map[string]string{
				"wrong-project":     "LOCAL_ARTIFACT_METADATA_UNVERIFIED",
				"wrong-id":          "LOCAL_ARTIFACT_METADATA_UNVERIFIED",
				"wrong-size":        "LOCAL_ARTIFACT_METADATA_UNVERIFIED",
				"wrong-hash":        "LOCAL_ARTIFACT_METADATA_UNVERIFIED",
				"missing-ledger":    "LOCAL_ARTIFACT_LEDGER_UNVERIFIED",
				"unsafe-directory":  "LOCAL_ARTIFACT_DESTINATION_UNVERIFIED",
				"symlink-directory": "LOCAL_ARTIFACT_DESTINATION_UNVERIFIED",
				"symlink-target":    "LOCAL_ARTIFACT_DESTINATION_EXISTS",
				"special-target":    "LOCAL_ARTIFACT_DESTINATION_EXISTS",
				"competing-target":  "LOCAL_ARTIFACT_DESTINATION_EXISTS",
				"cancel":            "LOCAL_ARTIFACT_INTERRUPTED",
			}[fault]
			if wantClass != "" && LocalArtifactFailureClass(err) != wantClass {
				t.Fatalf("wrong local diagnostic: %s, want %s", LocalArtifactFailureClass(err), wantClass)
			}
			entries, err := os.ReadDir(dir)
			if err != nil {
				t.Fatal(err)
			}
			expected := 0
			if fault == "competing-target" || fault == "symlink-target" || fault == "special-target" {
				expected = 1
			}
			if fault == "stage-replaced" {
				expected = 2 // both the moved original and the replacement are preserved
				for _, entry := range entries {
					if strings.HasSuffix(entry.Name(), ".partial") {
						got, err := os.ReadFile(filepath.Join(dir, entry.Name()))
						if err != nil || string(got) != "replacement" {
							t.Fatal("unrelated stage replacement changed", err)
						}
					}
				}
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

func TestLocalArtifactDiagnosticRedactsIdentityFailure(t *testing.T) {
	_, _, _, review, ledger, dir := localExportFixture(t, []byte("synthetic"))
	_, err := exportLocalArtifact(context.Background(), ledger, dir, uint32(os.Geteuid()), review, func() error {
		return errors.New("private-test-canary")
	})
	if err == nil || LocalArtifactFailureClass(err) != "LOCAL_ARTIFACT_INSTALLED_IDENTITY_UNVERIFIED" ||
		strings.Contains(err.Error(), "private-test-canary") {
		t.Fatal("unredacted or ambiguous identity diagnostic", err)
	}
}

type localArtifactFailWriter struct{}

func (localArtifactFailWriter) Write([]byte) (int, error) { return 0, unix.ENOSPC }

func TestLocalArtifactByteFailures(t *testing.T) {
	data := []byte("synthetic")
	review := LocalArtifactReview{Size: int64(len(data)), SHA256: hashTransferBytes(data)}
	if err := copyLocalArtifactBytes(context.Background(), localArtifactFailWriter{}, bytes.NewReader(data), review); !errors.Is(err, unix.ENOSPC) {
		t.Fatal("disk-full failure lost", err)
	}
	for _, bad := range [][]byte{data[:len(data)-1], append(append([]byte(nil), data...), 0), []byte("corrupted")} {
		if err := copyLocalArtifactBytes(context.Background(), io.Discard, bytes.NewReader(bad), review); err == nil {
			t.Fatal("accepted incomplete or altered bytes")
		}
	}
}

func TestLocalArtifactPublicationUnconfirmedPreservesCopy(t *testing.T) {
	dirPath := filepath.Join(t.TempDir(), "delivery")
	if err := os.Mkdir(dirPath, 0700); err != nil {
		t.Fatal(err)
	}
	dir, err := openLocalDeliveryDirectory(dirPath, uint32(os.Geteuid()), false)
	if err != nil {
		t.Fatal(err)
	}
	defer dir.Close()
	f, err := os.OpenFile(filepath.Join(dirPath, ".partial"), os.O_CREATE|os.O_EXCL|os.O_RDWR, 0600)
	if err != nil {
		t.Fatal(err)
	}
	defer f.Close()
	if _, err := f.WriteString("synthetic"); err != nil {
		t.Fatal(err)
	}
	if err := f.Sync(); err != nil {
		t.Fatal(err)
	}
	var st unix.Stat_t
	if err := unix.Fstat(int(f.Fd()), &st); err != nil {
		t.Fatal(err)
	}
	published, err := publishLocalArtifact(dir, ".partial", "file.bin", st, func() error { return ErrState })
	if !published || !errors.Is(err, ErrLocalArtifactUnconfirmed) {
		t.Fatal("postpublication failure mislabeled", published, err)
	}
	got, err := os.ReadFile(filepath.Join(dirPath, "file.bin"))
	if err != nil || string(got) != "synthetic" {
		t.Fatal("published copy changed", err)
	}
}

func TestLocalArtifactReadOnlyConnection(t *testing.T) {
	_, _, _, review, ledger, _ := localExportFixture(t, []byte("synthetic"))
	ctx := context.Background()
	s, err := openProtectedReadOnly(ledger)
	if err != nil {
		t.Fatal(err)
	}
	defer s.Close()
	for i := 0; i < 2; i++ {
		if _, err := localArtifactMetadata(ctx, s, review); err != nil {
			t.Fatal(err)
		}
	}
	if _, err := s.db.ExecContext(ctx, "UPDATE schema_version SET version=version"); err == nil {
		t.Fatal("write accepted through read-only connection")
	}
	if _, err := s.openArtifactDirectory(false); err == nil {
		t.Fatal("audit store gained direct stage access")
	}
}

func TestLocalArtifactExportRejectsArchiveAndOpen(t *testing.T) {
	ctx := context.Background()
	s, tok, b := s3OwnedFileFixture(t)
	data := []byte("synthetic")
	w := Worker{Store: s}
	apply := func(key, action string, in ArtifactIntent, content []byte) Receipt {
		t.Helper()
		r, err := s.AdmitArtifact(ctx, transferTestAdmission(b, tok, key), action, in)
		if err != nil {
			t.Fatal(err)
		}
		if err := w.SubmitArtifact(r.ID, content); err != nil {
			t.Fatal(err)
		}
		return waitTransferTest(t, s, r.ID, "SUCCEEDED")
	}
	digest := hashTransferBytes(data)
	r := apply("archive-begin", "artifact_begin", ArtifactIntent{Kind: "image", Size: int64(len(data)), SHA256: digest}, nil)
	review := LocalArtifactReview{Project: b.Project, ArtifactID: r.ID, Size: int64(len(data)), SHA256: digest}
	dir := filepath.Join(t.TempDir(), "delivery")
	if err := os.Mkdir(dir, 0700); err != nil {
		t.Fatal(err)
	}
	ledger := strings.TrimSuffix(s.execArchiveDir, ".exec-archive")
	try := func() {
		t.Helper()
		if _, err := exportLocalArtifact(ctx, ledger, dir, uint32(os.Geteuid()), review, func() error { return nil }); err == nil {
			t.Fatal("non-file or unsealed object accepted")
		}
		entries, err := os.ReadDir(dir)
		if err != nil || len(entries) != 0 {
			t.Fatal("unexpected output", err)
		}
	}
	try()
	apply("archive-chunk", "artifact_chunk", ArtifactIntent{ArtifactID: r.ID, Size: int64(len(data)), SHA256: digest}, data)
	apply("archive-seal", "artifact_commit", ArtifactIntent{ArtifactID: r.ID}, nil)
	try()
}
