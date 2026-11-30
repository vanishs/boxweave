package state

import (
	"bytes"
	"context"
	"errors"
	"io"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestSharedPrivateStageArtifactSizedRanges(t *testing.T) {
	ctx := context.Background()
	dir := filepath.Join(t.TempDir(), "artifact-stage")
	root, err := openPrivateStageDirectory(dir, true)
	if err != nil {
		t.Fatal(err)
	}
	defer root.Close()
	id := strings.Repeat("b", 32)
	identity, err := createPrivateStage(root, id)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = createPrivateStage(root, id); !errors.Is(err, os.ErrExist) {
		t.Fatal("nonexclusive create", err)
	}
	const chunk = 1 << 20
	const capBytes = 3 << 20
	first := bytes.Repeat([]byte("v"), chunk)
	last := []byte("tail")
	if err = writePrivateStageRange(ctx, root, id, identity, 0, first, hashTransferBytes(first), capBytes, chunk); err != nil {
		t.Fatal(err)
	}
	if err = writePrivateStageRange(ctx, root, id, identity, 0, first, hashTransferBytes(first), capBytes, chunk); err == nil {
		t.Fatal("overlap accepted")
	}
	if err = writePrivateStageRange(ctx, root, id, identity, chunk+1, last, hashTransferBytes(last), capBytes, chunk); err == nil {
		t.Fatal("gap accepted")
	}
	if err = writePrivateStageRange(ctx, root, id, identity, chunk, last, hashTransferBytes(last), capBytes, chunk); err != nil {
		t.Fatal(err)
	}
	all := append(first, last...)
	total := int64(len(all))
	f, err := verifyPrivateStage(ctx, root, id, identity, total, hashTransferBytes(all), capBytes)
	if err != nil {
		t.Fatal(err)
	}
	got, err := io.ReadAll(f)
	f.Close()
	if err != nil || !bytes.Equal(got, all) {
		t.Fatal("full verification mismatch", err)
	}
	page, err := readPrivateStageRange(ctx, root, id, identity, total, chunk-1, chunk, chunk)
	if err != nil || !bytes.Equal(page, all[chunk-1:]) {
		t.Fatal("last page mismatch", err)
	}
	page, err = readPrivateStageRange(ctx, root, id, identity, total, total, chunk, chunk)
	if err != nil || len(page) != 0 {
		t.Fatal("EOF mismatch", err)
	}
	if _, err = readPrivateStageRange(ctx, root, id, identity, total, 0, chunk+1, chunk); !errors.Is(err, ErrInvalid) {
		t.Fatal("oversized page accepted", err)
	}
	if _, err = verifyPrivateStage(ctx, root, id, identity, total, hashTransferBytes(first), capBytes); err == nil {
		t.Fatal("wrong digest accepted")
	}
	cancelled, cancel := context.WithCancel(ctx)
	cancel()
	if _, err = verifyPrivateStage(cancelled, root, id, identity, total, hashTransferBytes(all), capBytes); !errors.Is(err, context.Canceled) {
		t.Fatal("cancellation ignored", err)
	}
	if err = os.Link(filepath.Join(dir, id), filepath.Join(dir, "alias")); err != nil {
		t.Fatal(err)
	}
	if _, err = readPrivateStageRange(ctx, root, id, identity, total, 0, chunk, chunk); err == nil {
		t.Fatal("hardlink accepted")
	}
}
