package native

import (
	"archive/tar"
	"bytes"
	"context"
	"crypto/sha256"
	"fmt"
	"os"
	"path/filepath"
	"testing"
)

func TestUnifiedImageCompressionProvenance(t *testing.T) {
	gz := backupTestTar(t, []backupTestEntry{
		{"metadata.yaml", "architecture: x86_64\n", "", tar.TypeReg},
		{"rootfs/", "", "", tar.TypeDir},
		{"rootfs/marker", "data", "", tar.TypeReg},
	})
	for _, tc := range []struct {
		format, other string
		data          []byte
	}{
		{ImageFormatUnified, ImageFormatUnifiedZstd, gz},
		{ImageFormatUnifiedZstd, ImageFormatUnified, zstdTestArchive(t, gz)},
	} {
		t.Run(tc.format, func(t *testing.T) {
			fp := fmt.Sprintf("%x", sha256.Sum256(tc.data))
			if err := VerifyImageExport(context.Background(), bytes.NewReader(tc.data), tc.format, fp); err != nil {
				t.Fatal(err)
			}
			if err := VerifyImageExport(context.Background(), bytes.NewReader(tc.data), tc.other, fp); err == nil {
				t.Fatal("accepted format mismatch")
			}
			if err := VerifyImageExport(context.Background(), bytes.NewReader(tc.data), tc.format, fmt.Sprintf("%064x", 0)); err == nil {
				t.Fatal("accepted fingerprint mismatch")
			}
		})
	}
}

func TestNativeUnifiedCompressionProvenance(t *testing.T) {
	root := os.Getenv("BW_PORTABLE_COMPRESSION_FIXTURES")
	if root == "" {
		t.Skip("no native fixtures supplied")
	}
	for alg, format := range map[string]string{"gzip": ImageFormatUnified, "zstd": ImageFormatUnifiedZstd} {
		t.Run(alg, func(t *testing.T) {
			matches, err := filepath.Glob(filepath.Join(root, "image-"+alg, "*.tar.*"))
			if err != nil || len(matches) != 1 {
				t.Fatal(matches, err)
			}
			f, err := os.Open(matches[0])
			if err != nil {
				t.Fatal(err)
			}
			defer f.Close()
			fp := filepath.Base(matches[0])[:64]
			if err := VerifyImageExport(context.Background(), f, format, fp); err != nil {
				t.Fatal(err)
			}
		})
	}
}

func TestManagedCompressionChoices(t *testing.T) {
	for _, tc := range []struct {
		value, backup string
		publish       bool
	}{
		{"", "gzip", true},
		{"gzip", "gzip", true},
		{"zstd", "zstd", true},
		{"xz", "gzip", false},
		{"zstd -19", "gzip", false},
		{"ZSTD", "gzip", false},
	} {
		if got := managedBackupCompression(map[string]string{"backups.compression_algorithm": tc.value}); got != tc.backup {
			t.Fatal(tc, got)
		}
		if got := (ImagePublicationOptions{CompressionAlgorithm: tc.value}).Valid(); got != tc.publish {
			t.Fatal(tc, got)
		}
	}
}
