package native

import (
	"archive/tar"
	"bytes"
	"compress/gzip"
	"context"
	"io"
	"os"
	"path/filepath"
	"testing"

	"github.com/klauspost/compress/zstd"
)

func zstdTestArchive(t *testing.T, gz []byte) []byte {
	t.Helper()
	r, err := gzip.NewReader(bytes.NewReader(gz))
	if err != nil {
		t.Fatal(err)
	}
	raw, err := io.ReadAll(r)
	if err != nil {
		t.Fatal(err)
	}
	_ = r.Close()
	var out bytes.Buffer
	w, err := zstd.NewWriter(&out, zstd.WithEncoderConcurrency(1), zstd.WithEncoderCRC(true))
	if err != nil {
		t.Fatal(err)
	}
	if _, err = w.Write(raw); err != nil {
		t.Fatal(err)
	}
	if err = w.Close(); err != nil {
		t.Fatal(err)
	}
	return out.Bytes()
}

func TestPortableZstdStrictArchive(t *testing.T) {
	ctx := context.Background()
	entries := []backupTestEntry{
		{"metadata.yaml", "architecture: x86_64\n", "", tar.TypeReg},
		{"rootfs/", "", "", tar.TypeDir},
		{"rootfs/marker", "portable-content", "", tar.TypeReg},
	}
	gz := backupTestTar(t, entries)
	data := zstdTestArchive(t, gz)
	scan, err := scanPortableRoot(ctx, bytes.NewReader(data), nil, "", "image")
	if err != nil || scan.compression != "zstd" || scan.architecture != "x86_64" {
		t.Fatal(scan, err)
	}
	var projected bytes.Buffer
	if err = writePortableRootImage(ctx, bytes.NewReader(data), &projected, "", "0123456789abcdef0123456789abcdef", "image"); err != nil {
		t.Fatal(err)
	}
	if scan, err = scanPortableRoot(ctx, bytes.NewReader(projected.Bytes()), nil, "", "image"); err != nil || scan.compression != "gzip" {
		t.Fatal(scan, err)
	}
	appendData := func(a, b []byte) []byte { return append(append([]byte(nil), a...), b...) }
	corrupt := append([]byte(nil), data...)
	corrupt[len(corrupt)-1] ^= 1
	for name, bad := range map[string][]byte{
		"truncated":         data[:len(data)-1],
		"checksum":          corrupt,
		"trailing":          appendData(data, []byte{0}),
		"concatenated":      appendData(data, data),
		"skippable":         appendData(data, []byte{0x50, 0x2a, 0x4d, 0x18, 0, 0, 0, 0}),
		"leading-skippable": appendData([]byte{0x50, 0x2a, 0x4d, 0x18, 0, 0, 0, 0}, data),
		"large-window":      {0x28, 0xb5, 0x2f, 0xfd, 0x00, 0xff, 1, 0, 0},
		"dictionary":        {0x28, 0xb5, 0x2f, 0xfd, 0x01, 0x00, 1, 1, 0, 0},
		"unsafe-path":       zstdTestArchive(t, backupTestTar(t, append(entries, backupTestEntry{"rootfs/../escape", "bad", "", tar.TypeReg}))),
		"gzip-concatenated": appendData(gz, gz),
	} {
		t.Run(name, func(t *testing.T) {
			if _, err := scanPortableRoot(ctx, bytes.NewReader(bad), nil, "", "image"); err == nil {
				t.Fatal("invalid archive accepted")
			}
		})
	}
	canceled, cancel := context.WithCancel(ctx)
	cancel()
	if _, err := scanPortableRoot(canceled, bytes.NewReader(data), nil, "", "image"); err != context.Canceled {
		t.Fatal("cancellation not preserved", err)
	}
}

func TestPortableZstdBackupProjection(t *testing.T) {
	entries := []backupTestEntry{
		{"backup/index.yaml", "type: container\noptimized: false\nconfig:\n  container:\n    architecture: x86_64\n", "", tar.TypeReg},
		{"backup/container/rootfs/", "", "", tar.TypeDir},
		{"backup/container/rootfs/marker", "root-data", "", tar.TypeReg},
	}
	data := zstdTestArchive(t, backupTestTar(t, entries))
	var out bytes.Buffer
	if err := writeBackupRootImage(context.Background(), bytes.NewReader(data), &out, "x86_64", "0123456789abcdef0123456789abcdef"); err != nil {
		t.Fatal(err)
	}
	if _, err := scanPortableRoot(context.Background(), bytes.NewReader(out.Bytes()), nil, "x86_64", "image"); err != nil {
		t.Fatal(err)
	}
}

// Optional real Incus artifacts are supplied by the isolated native benchmark,
// not required by ordinary unit test runs.
func TestPortableCompressionNativeFixtures(t *testing.T) {
	root := os.Getenv("BW_PORTABLE_COMPRESSION_FIXTURES")
	if root == "" {
		t.Skip("no native fixtures supplied")
	}
	for _, alg := range []string{"gzip", "zstd"} {
		for _, kind := range []string{"instance_backup", "image"} {
			t.Run(alg+"/"+kind, func(t *testing.T) {
				name := filepath.Join(root, "backup-1-"+alg+".tar")
				if kind == "image" {
					matches, err := filepath.Glob(filepath.Join(root, "image-"+alg, "*.tar.*"))
					if err != nil || len(matches) != 1 {
						t.Fatal(matches, err)
					}
					name = matches[0]
				}
				f, err := os.Open(name)
				if err != nil {
					t.Fatal(err)
				}
				defer f.Close()
				scan, err := scanPortableRoot(context.Background(), f, nil, "", kind)
				if err != nil || scan.architecture != "x86_64" || scan.compression != alg {
					t.Fatal(scan, err)
				}
			})
		}
	}
}
