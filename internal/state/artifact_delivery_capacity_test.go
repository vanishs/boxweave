package state

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestDeliveryTargetValidation(t *testing.T) {
	for _, x := range [][2]string{{"", ""}, {"build/linux", "output.bin"}, {"a-b_c", "report.txt"}} {
		if !validDeliveryTarget(x[0], x[1]) {
			t.Fatal(x)
		}
	}
	for _, x := range [][2]string{{"/tmp", "x"}, {"a/../b", "x"}, {"a//b", "x"}, {"a/", "x"}, {"a/b/c/d/e", "x"}, {"a", ".partial"}, {"a", "../x"}, {"a", "a/b"}, {"a", "a\\b"}, {"a", strings.Repeat("a", 97)}} {
		if validDeliveryTarget(x[0], x[1]) {
			t.Fatal("unsafe target", x)
		}
	}
}

func TestDeliverySharedCapacityAndNestedCopy(t *testing.T) {
	ctx := context.Background()
	s, _, _, review, ledger, dir := localExportFixture(t, []byte("synthetic"))
	nested := filepath.Join(dir, "build", "linux")
	if err := os.MkdirAll(nested, 0700); err != nil {
		t.Fatal(err)
	}
	metadata := func() (Artifact, error) { return s.Artifact(ctx, review.Project, review.ArtifactID) }
	check := func() error { return nil }
	run := func(name string) (LocalArtifactCopy, error) {
		return exportReviewedArtifact(ctx, ledger+".artifact-stage", filepath.Dir(ledger), dir, uint32(os.Geteuid()), review, "build/linux", name, false, metadata, check)
	}
	// One sparse pre-existing file consumes the logical delivery budget;
	// only one of two concurrent names can fit. CLI uses the same lock.
	f, err := os.OpenFile(filepath.Join(dir, "retained.bin"), os.O_CREATE|os.O_EXCL|os.O_RDWR, 0600)
	if err != nil {
		t.Fatal(err)
	}
	if err = f.Truncate(DeliveryMaxBytes - review.Size); err != nil {
		t.Fatal(err)
	}
	if err = f.Close(); err != nil {
		t.Fatal(err)
	}
	type result struct {
		out LocalArtifactCopy
		err error
	}
	ch := make(chan result, 2)
	go func() { out, e := run("one.bin"); ch <- result{out, e} }()
	go func() {
		out, e := exportLocalArtifact(ctx, ledger, dir, uint32(os.Geteuid()), review, check)
		ch <- result{out, e}
	}()
	winners := 0
	for range 2 {
		r := <-ch
		if r.err == nil {
			winners++
			got, e := os.ReadFile(r.out.Path)
			if e != nil || string(got) != "synthetic" {
				t.Fatal(r.out, e)
			}
		} else if !errors.Is(r.err, ErrStageReservationCapacity) {
			t.Fatal(r.err)
		}
	}
	if winners != 1 {
		t.Fatal("shared budget winners", winners)
	}
	if err = os.Remove(filepath.Join(dir, "retained.bin")); err != nil {
		t.Fatal(err)
	}
	out, err := run("nested.bin")
	if err != nil || out.Path != filepath.Join(nested, "nested.bin") {
		t.Fatal(out, err)
	}
	if _, err = run("nested.bin"); LocalArtifactFailureClass(err) != "LOCAL_ARTIFACT_DESTINATION_EXISTS" {
		t.Fatal(err)
	}
}

func TestDeliveryRefusesUnsafeTreeAndCountsCrashPartial(t *testing.T) {
	_, _, _, review, ledger, dir := localExportFixture(t, []byte("synthetic"))
	ctx := context.Background()
	check := func() error { return nil }
	partial := filepath.Join(dir, ".crash.partial")
	f, err := os.OpenFile(partial, os.O_CREATE|os.O_EXCL|os.O_RDWR, 0600)
	if err != nil {
		t.Fatal(err)
	}
	if err = f.Truncate(DeliveryMaxBytes); err != nil {
		t.Fatal(err)
	}
	f.Close()
	if _, err = exportLocalArtifact(ctx, ledger, dir, uint32(os.Geteuid()), review, check); !errors.Is(err, ErrStageReservationCapacity) {
		t.Fatal(err)
	}
	if err = os.Remove(partial); err != nil {
		t.Fatal(err)
	}
	if err = os.Symlink("/tmp", filepath.Join(dir, "alias")); err != nil {
		t.Fatal(err)
	}
	if _, err = exportLocalArtifact(ctx, ledger, dir, uint32(os.Geteuid()), review, check); err == nil {
		t.Fatal("accepted symlink in delivery tree")
	}
}
