package native

import (
	"archive/tar"
	"bytes"
	"compress/gzip"
	"context"
	"io"
	"testing"
	"time"

	"github.com/klauspost/compress/zstd"
	"go.yaml.in/yaml/v4"
)

const volumeIndexFixture = "name: example\ntype: custom\noptimized: false\nconfig:\n  volume:\n    name: example\n    type: custom\n    content_type: filesystem\n"

func volumeArchiveFixture(t *testing.T, metadata string, extra *tar.Header, compressed bool) []byte {
	t.Helper()
	var buf bytes.Buffer
	var out io.Writer = &buf
	var z *gzip.Writer
	if compressed {
		z = gzip.NewWriter(&buf)
		out = z
	}
	w := tar.NewWriter(out)
	for _, h := range []*tar.Header{
		{Name: "backup/index.yaml", Mode: 0600, Size: int64(len(metadata)), Typeflag: tar.TypeReg},
		{Name: "backup/volume", Mode: 0755, Typeflag: tar.TypeDir},
		{Name: "backup/volume/fixture", Mode: 0640, Uid: 1234, Gid: 1234, Size: 4, Typeflag: tar.TypeReg},
	} {
		if err := w.WriteHeader(h); err != nil {
			t.Fatal(err)
		}
		switch h.Name {
		case "backup/index.yaml":
			if _, err := w.Write([]byte(metadata)); err != nil {
				t.Fatal(err)
			}
		case "backup/volume/fixture":
			if _, err := w.Write([]byte("data")); err != nil {
				t.Fatal(err)
			}
		}
	}
	if extra != nil {
		if err := w.WriteHeader(extra); err != nil {
			t.Fatal(err)
		}
	}
	if err := w.Close(); err != nil {
		t.Fatal(err)
	}
	if z != nil {
		if err := z.Close(); err != nil {
			t.Fatal(err)
		}
	}
	return buf.Bytes()
}

func TestVolumePortableArchive(t *testing.T) {
	ctx := context.Background()
	for _, compressed := range []bool{false, true} {
		raw := volumeArchiveFixture(t, volumeIndexFixture, nil, compressed)
		if err := ValidateVolumeBackup(ctx, bytes.NewReader(raw), "example"); err != nil {
			t.Fatal(err)
		}
		if err := ValidateVolumeBackup(ctx, bytes.NewReader(raw), "wrong"); err == nil {
			t.Fatal("wrong parent accepted")
		}
		if err := ValidateVolumeBackup(ctx, bytes.NewReader(raw[:len(raw)-16]), ""); err == nil {
			t.Fatal("truncated archive accepted")
		}
	}
	for _, h := range []*tar.Header{
		{Name: "backup/volume/../outside", Typeflag: tar.TypeReg, Mode: 0600},
		{Name: "backup/snapshots/s", Typeflag: tar.TypeDir, Mode: 0755},
		{Name: "backup/volume/fixture", Typeflag: tar.TypeReg, Mode: 0600},
		{Name: "backup/volume/bad", Typeflag: tar.TypeSymlink, Linkname: "/outside", Mode: 0777},
		{Name: "backup/volume/bad", Typeflag: tar.TypeLink, Linkname: "backup/index.yaml", Mode: 0600},
		{Name: "backup/volume/bad", Typeflag: tar.TypeReg, Mode: 04755},
	} {
		raw := volumeArchiveFixture(t, volumeIndexFixture, h, true)
		if err := ValidateVolumeBackup(ctx, bytes.NewReader(raw), ""); err == nil {
			t.Fatalf("accepted unsafe fixture %+v", h)
		}
	}
}

func TestVolumeZstdAndNormalizedMetadata(t *testing.T) {
	ctx := context.Background()
	metadata := volumeIndexFixture + "    config:\n      user.boxweave.volume: old-owner\n      size: 500GiB\n      migration.follow_instance: true\n"
	raw := volumeArchiveFixture(t, metadata, nil, false)
	var compressed bytes.Buffer
	z, err := zstd.NewWriter(&compressed)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = z.Write(raw); err != nil {
		t.Fatal(err)
	}
	if err = z.Close(); err != nil {
		t.Fatal(err)
	}
	if err = ValidateVolumeBackup(ctx, bytes.NewReader(compressed.Bytes()), "example"); err != nil {
		t.Fatal(err)
	}
	if err = ValidateVolumeBackup(ctx, bytes.NewReader(compressed.Bytes()[:compressed.Len()-4]), "example"); err == nil {
		t.Fatal("truncated zstd accepted")
	}
	target := VolumeIdentity{ID: "0123456789abcdef0123456789abcdef", Pool: "default"}
	now := time.Date(2026, 12, 9, 12, 0, 0, 0, time.UTC)
	index, err := newVolumeImportIndex(target, "user-1001", "dir", 2, nil, now)
	if err != nil {
		t.Fatal(err)
	}
	var projected bytes.Buffer
	tw := tar.NewWriter(&projected)
	if _, err = scanVolumeBackup(ctx, bytes.NewReader(raw), "", tw, index); err != nil {
		t.Fatal(err)
	}
	if err = tw.Close(); err != nil {
		t.Fatal(err)
	}
	tr := tar.NewReader(&projected)
	h, err := tr.Next()
	if err != nil || h.Name != "backup/index.yaml" {
		t.Fatal(h, err)
	}
	got, err := io.ReadAll(tr)
	if err != nil {
		t.Fatal(err)
	}
	var out volumeImportIndex
	if err = yaml.Unmarshal(got, &out); err != nil {
		t.Fatal(err)
	}
	v := out.Config.Volume
	if out.Name != volumeNativeName(target.ID) || v.Config[managedVolumeKey] != target.ID || v.Config["size"] != "2GiB" || len(v.Config) != 2 || !v.CreatedAt.Equal(now) || v.Project != "user-1001" || v.Type != "custom" || v.ContentType != "filesystem" {
		t.Fatalf("source metadata survived normalization: %+v", out)
	}
}
