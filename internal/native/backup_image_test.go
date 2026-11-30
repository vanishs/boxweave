package native

import (
	"archive/tar"
	"bytes"
	"compress/gzip"
	"context"
	"io"
	"strings"
	"testing"
)

type backupTestEntry struct {
	name, body, link string
	kind             byte
}

func backupTestTar(t *testing.T, entries []backupTestEntry) []byte {
	t.Helper()
	var b bytes.Buffer
	z := gzip.NewWriter(&b)
	tw := tar.NewWriter(z)
	for _, e := range entries {
		h := &tar.Header{Name: e.name, Mode: 0644, Typeflag: e.kind, Linkname: e.link, Size: int64(len(e.body))}
		if err := tw.WriteHeader(h); err != nil {
			t.Fatal(err)
		}
		if e.body != "" {
			if _, err := tw.Write([]byte(e.body)); err != nil {
				t.Fatal(err)
			}
		}
	}
	if err := tw.Close(); err != nil {
		t.Fatal(err)
	}
	if err := z.Close(); err != nil {
		t.Fatal(err)
	}
	return b.Bytes()
}
func TestBackupRootImageProjection(t *testing.T) {
	ctx := context.Background()
	base := []backupTestEntry{
		{"backup/index.yaml", "type: container\noptimized: false\nconfig:\n  container:\n    architecture: x86_64\n    config:\n      user.secret: never-forward-this-metadata\n", "", tar.TypeReg},
		{"backup/container/metadata.yaml", "properties:\n  user.secret: never-forward-this-metadata\n", "", tar.TypeReg},
		{"backup/container/devices/", "", "", tar.TypeDir},
		{"backup/container/state/", "", "", tar.TypeDir},
		{"backup/container/state/ignored", "never-forward-this-metadata", "", tar.TypeReg},
		{"backup/container/rootfs/", "", "", tar.TypeDir},
		{"backup/container/rootfs/root/", "", "", tar.TypeDir},
		{"backup/container/rootfs/root/marker", "root-data", "", tar.TypeReg},
		{"backup/container/rootfs/root/link", "", "backup/container/rootfs/root/marker", tar.TypeLink},
		{"backup/container/rootfs/root/symlink", "", "/root/marker", tar.TypeSymlink},
	}
	data := backupTestTar(t, base)
	scan, e := scanBackupRoot(ctx, bytes.NewReader(data), nil, "")
	if e != nil || scan.architecture != "x86_64" {
		t.Fatal(scan, e)
	}
	var out bytes.Buffer
	if e = writeBackupRootImage(ctx, bytes.NewReader(data), &out, scan.architecture, "0123456789abcdef0123456789abcdef"); e != nil {
		t.Fatal(e)
	}
	z, e := gzip.NewReader(&out)
	if e != nil {
		t.Fatal(e)
	}
	tr := tar.NewReader(z)
	seen := map[string]bool{}
	for {
		h, e := tr.Next()
		if e == io.EOF {
			break
		}
		if e != nil {
			t.Fatal(e)
		}
		raw, e := io.ReadAll(tr)
		if e != nil {
			t.Fatal(e)
		}
		seen[h.Name] = true
		if bytes.Contains(raw, []byte("never-forward-this-metadata")) || (h.Name != "metadata.yaml" && !strings.HasPrefix(h.Name, "rootfs")) {
			t.Fatal("source policy metadata forwarded")
		}
		if h.Name == "rootfs/root/marker" && string(raw) != "root-data" {
			t.Fatal("root data changed")
		}
		if h.Name == "rootfs/root/link" && h.Linkname != "rootfs/root/marker" {
			t.Fatal("hardlink target not projected")
		}
	}
	if !seen["metadata.yaml"] || !seen["rootfs/root/marker"] || !seen["rootfs/root/link"] {
		t.Fatal(seen)
	}
	for _, bad := range []backupTestEntry{
		{"backup/container/rootfs/../../outside", "x", "", tar.TypeReg},
		{"backup/snapshots/snap/rootfs/file", "x", "", tar.TypeReg},
		{"backup/independent-volume/volume/marker", "x", "", tar.TypeReg},
		{"backup/container/rootfs/root/escape", "", "../../outside", tar.TypeLink},
		{"backup/container/rootfs/root/symlink/child", "x", "", tar.TypeReg},
		{"backup/container/rootfs/root/marker", "duplicate", "", tar.TypeReg},
	} {
		altered := backupTestTar(t, append(append([]backupTestEntry{}, base...), bad))
		if _, e := scanBackupRoot(ctx, bytes.NewReader(altered), nil, ""); e == nil || ArchiveDenialClass(e) == "" {
			t.Fatalf("accepted malformed archive %s", bad.name)
		}
	}
	truncated := data[:len(data)-5]
	if _, e := scanBackupRoot(ctx, bytes.NewReader(truncated), nil, ""); e == nil {
		t.Fatal("truncated gzip accepted")
	}
}

func TestPortableImageArtifactProjection(t *testing.T) {
	ctx := context.Background()
	entries := []backupTestEntry{
		{"metadata.yaml", "architecture: x86_64\nproperties:\n  old-owner: never-forward-this-metadata\n", "", tar.TypeReg},
		{"rootfs/", "", "", tar.TypeDir},
		{"rootfs/root/", "", "", tar.TypeDir},
		{"rootfs/root/marker", "image-root", "", tar.TypeReg},
	}
	input := backupTestTar(t, entries)
	scan, e := scanPortableRoot(ctx, bytes.NewReader(input), nil, "", "image")
	if e != nil || scan.architecture != "x86_64" {
		t.Fatal(scan, e)
	}
	var out bytes.Buffer
	if e = writePortableRootImage(ctx, bytes.NewReader(input), &out, scan.architecture, "0123456789abcdef0123456789abcdef", "image"); e != nil {
		t.Fatal(e)
	}
	z, e := gzip.NewReader(&out)
	if e != nil {
		t.Fatal(e)
	}
	tr := tar.NewReader(z)
	h, e := tr.Next()
	if e != nil || h.Name != "metadata.yaml" {
		t.Fatal(h, e)
	}
	b, e := io.ReadAll(tr)
	if e != nil || bytes.Contains(b, []byte("never-forward-this-metadata")) {
		t.Fatal("original image metadata leaked", e)
	}
	bad := backupTestTar(t, append(entries, backupTestEntry{"templates/evil.tpl", "x", "", tar.TypeReg}))
	if _, e = scanPortableRoot(ctx, bytes.NewReader(bad), nil, "", "image"); e == nil {
		t.Fatal("template metadata accepted")
	}
}
