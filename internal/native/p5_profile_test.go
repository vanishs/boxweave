package native

import (
	"archive/tar"
	"bytes"
	"compress/gzip"
	"context"
	"crypto/sha256"
	"io"
	"math/rand"
	"testing"
	"time"
)

// Bounded local profile of the actual validation and projection functions.
// Not an Incus or cold storage throughput benchmark.
func TestP5PortableRootStageProfile(t *testing.T) {
	ctx := context.Background()
	const size = 8 << 20
	for _, kind := range []string{"repeated", "random", "mixed"} {
		t.Run(kind, func(t *testing.T) {
			data := bytes.Repeat([]byte{0x7a}, size)
			if kind == "random" {
				_, _ = rand.New(rand.NewSource(216)).Read(data)
			} else if kind == "mixed" {
				_, _ = rand.New(rand.NewSource(216)).Read(data[:size/4])
				pattern := []byte("package configuration: deterministic repeated text and data\n")
				for i := size / 4; i < size; i++ {
					data[i] = pattern[i%len(pattern)]
				}
			}
			raw := backupTestTar(t, []backupTestEntry{
				{"metadata.yaml", "architecture: x86_64\n", "", tar.TypeReg},
				{"rootfs/", "", "", tar.TypeDir},
				{"rootfs/data", string(data), "", tar.TypeReg},
			})
			for _, level := range []int{gzip.DefaultCompression, gzip.BestSpeed, gzip.DefaultCompression, gzip.BestSpeed} {
				at := time.Now()
				scan, e := scanPortableRoot(ctx, bytes.NewReader(raw), nil, "", "image")
				if e != nil {
					t.Fatal(e)
				}
				validateTime := time.Since(at)
				var output bytes.Buffer
				at = time.Now()
				e = writePortableRootImageLevel(ctx, bytes.NewReader(raw), &output, scan, "0123456789abcdef0123456789abcdef", "image", level)
				if e != nil {
					t.Fatal(e)
				}
				projectionTime := time.Since(at)
				at = time.Now()
				if _, e = scanPortableRoot(ctx, bytes.NewReader(output.Bytes()), nil, "x86_64", "image"); e != nil {
					t.Fatal(e)
				}
				verifyTime := time.Since(at)
				t.Logf("level=%d input=%d expanded_fixture=%d output=%d validate=%s project_and_compress=%s output_validate=%s", level, len(raw), len(data), output.Len(), validateTime, projectionTime, verifyTime)
				// Validate projected root contents independently, not just output size.
				h := sha256.New()
				z, e := gzip.NewReader(bytes.NewReader(output.Bytes()))
				if e != nil {
					t.Fatal(e)
				}
				tr := tar.NewReader(z)
				found := false
				for {
					hdr, e := tr.Next()
					if e == io.EOF {
						break
					}
					if e != nil {
						t.Fatal(e)
					}
					if hdr.Name == "rootfs/data" {
						n, e := io.Copy(h, tr)
						if e != nil || n != size {
							t.Fatal(n, e)
						}
						found = true
					}
				}
				z.Close()
				want := sha256.Sum256(data)
				if !found || !bytes.Equal(h.Sum(nil), want[:]) {
					t.Fatal("projection data mismatch")
				}
			}
		})
	}
}
