package resourcepolicy

import (
	"math"
	"testing"
)

func TestP7ResourcePolicyBoundaries(t *testing.T) {
	for _, tc := range []struct {
		n      int64
		lo, hi int64
		valid  func(int64) bool
	}{
		{0, MinCPU, MaxCPU, func(v int64) bool { return ValidCPU(int(v)) }},
		{0, MinMemoryMiB, MaxMemoryMiB, ValidMemory},
		{0, MinRootGiB, MaxRootGiB, ValidRoot},
		{0, MinVolumeGiB, MaxVolumeGiB, ValidVolume},
	} {
		for _, v := range []int64{-1, 0, tc.lo - 1, tc.lo, tc.hi, tc.hi + 1} {
			if tc.valid(v) != (v >= tc.lo && v <= tc.hi) {
				t.Fatal(v, tc.lo, tc.hi)
			}
		}
	}
	if !ValidBox(DefaultCPU, DefaultMemoryMiB, DefaultRootGiB) || !ValidVolume(DefaultVolumeGiB) {
		t.Fatal("default out of range")
	}
	for _, tc := range []struct {
		old, request int64
		want         bool
	}{
		{0, 1, false}, {-1, 1, false}, {GiB, 0, false}, {GiB, 1, false}, {GiB + 1, 1, false},
		{GiB - 1, 1, true}, {GiB + 1, 2, true}, {2 * GiB, 1, false},
		{math.MaxInt64, math.MaxInt64, false}, {GiB, math.MaxInt64/GiB + 1, false},
	} {
		if Grows(tc.old, tc.request) != tc.want {
			t.Fatal(tc)
		}
	}
	if b, ok := BytesForGiB(MaxRootGiB); !ok || b != 2<<40 {
		t.Fatal(b, ok)
	}
	if b, ok := BytesForGiB(math.MaxInt64/GiB + 1); ok || b != 0 {
		t.Fatal("overflow", b, ok)
	}
}
