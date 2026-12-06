// Package resourcepolicy defines the current, versioned product input bounds.
// These are not physical capacity, native Project quotas or a promise that
// every valid request can be admitted. Keep historical receipt validation
// stable; a future configurable policy must not reinterpret old originals.
package resourcepolicy

import "fmt"

const (
	MinCPU           = 1
	MaxCPU           = 64
	DefaultCPU       = 1
	MinMemoryMiB     = 128
	MaxMemoryMiB     = 262144
	DefaultMemoryMiB = 1024
	MinRootGiB       = 2
	MaxRootGiB       = 2048
	DefaultRootGiB   = 10
	MinVolumeGiB     = 1
	MaxVolumeGiB     = 2048
	DefaultVolumeGiB = 1
	GiB              = int64(1 << 30)
)

func ValidCPU(n int) bool      { return n >= MinCPU && n <= MaxCPU }
func ValidMemory(n int64) bool { return n >= MinMemoryMiB && n <= MaxMemoryMiB }
func ValidRoot(n int64) bool   { return n >= MinRootGiB && n <= MaxRootGiB }
func ValidVolume(n int64) bool { return n >= MinVolumeGiB && n <= MaxVolumeGiB }

func ValidBox(cpu int, memory, disk int64) bool {
	return ValidCPU(cpu) && ValidMemory(memory) && ValidRoot(disk)
}

// BoxInputIssue validates only supplied, normalized values. Zero in Create
// is normalized to the existing default before calling this helper.
func BoxInputIssue(cpu *int, memory, disk *int64) (field, reason string) {
	if cpu != nil && !ValidCPU(*cpu) {
		return "cpu", fmt.Sprintf("CPU count must be %d..%d.", MinCPU, MaxCPU)
	}
	if memory != nil && !ValidMemory(*memory) {
		return "memory_mib", fmt.Sprintf("Memory must be %d..%d MiB.", MinMemoryMiB, MaxMemoryMiB)
	}
	if disk != nil && !ValidRoot(*disk) {
		return "disk_gib", fmt.Sprintf("Root disk must be %d..%d GiB; update only grows.", MinRootGiB, MaxRootGiB)
	}
	return "", ""
}

// Exact conversion rejects overflow even for historical observations that
// do not use the current public resource-specific input ceiling.
func BytesForGiB(gib int64) (int64, bool) {
	if gib <= 0 || gib > int64(^uint64(0)>>1)/GiB {
		return 0, false
	}
	return gib * GiB, true
}

// Caller must first validate the requested resource-specific range.
// Unknown, equal and smaller sizes are never growth.
func Grows(currentBytes, requestedGiB int64) bool {
	requested, ok := BytesForGiB(requestedGiB)
	return ok && currentBytes > 0 && requested > currentBytes
}
