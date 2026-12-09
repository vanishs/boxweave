package state

import (
	"context"
	"errors"
	"strings"
	"testing"
	"time"
)

func TestUnifiedImageCompressionExportProvenance(t *testing.T) {
	fp := strings.Repeat("a", 64)
	other := strings.Repeat("b", 64)
	for _, tc := range []struct {
		format, digest string
		valid          bool
	}{
		{"incus_unified_gzip", fp, true},
		{"incus_unified_zstd", fp, true},
		{"incus_unified_gzip", other, false},
		{"incus_unified_zstd", other, false},
		{"incus_split_squashfs_v1", other, true},
		{"unrecognized", fp, false},
	} {
		if got := (ImageExportProvenance{Format: tc.format, SourceFingerprint: fp}).valid(tc.digest); got != tc.valid {
			t.Fatal(tc, got)
		}
	}
}

func TestImagePublicationCompressionAdmission(t *testing.T) {
	ctx := context.Background()
	for _, tc := range []struct {
		algorithm string
		valid     bool
	}{
		{"", true}, {"gzip", true}, {"zstd", true}, {"xz", false}, {"zstd -19", false},
	} {
		name := tc.algorithm
		if name == "" {
			name = "inherit"
		}
		t.Run(name, func(t *testing.T) {
			s := newStore(t)
			_, tok, err := s.IssueToken(ctx, time.Hour)
			if err != nil {
				t.Fatal(err)
			}
			const layer = "user-1001"
			if err = s.RegisterOwnedBox(ctx, rUUID, layer, "owned", rUUID); err != nil {
				t.Fatal(err)
			}
			intent := `{"source_box_id":"` + rUUID + `","compression_algorithm":"` + tc.algorithm + `"}`
			r, err := s.AdmitScoped(ctx, Admission{Layer: layer, ActorID: tok.ID, TokenID: tok.ID,
				Key: "image-compression-original", Action: "image_publish", RequestID: "image-compression",
				ResourceKey: "box:owned", BoxUUID: rUUID, Incarnation: rUUID, SafeIntent: []byte(intent)})
			if tc.valid {
				if err != nil || r.ID == "" {
					t.Fatal(r, err)
				}
			} else if !errors.Is(err, ErrInvalid) {
				t.Fatal("unsupported compression admitted", r, err)
			}
		})
	}
}
