package native

import (
	incus "github.com/lxc/incus/v7/client"
	"github.com/lxc/incus/v7/shared/api"
)

// Incus omits zero used bytes and maps an unavailable total to zero. Do
// not manufacture an observed zero from those lossy SDK scalar fields.
// Keep the existing usage.used/total wire names for positive observations.
type VolumeUsageCounters struct {
	Used  *uint64 `json:"used,omitempty"`
	Total *int64  `json:"total,omitempty"`
}

type VolumePoolSpace struct {
	Status     string  `json:"status"`
	Scope      string  `json:"scope"`
	TotalBytes *uint64 `json:"total_bytes,omitempty"`
	UsedBytes  *uint64 `json:"used_bytes,omitempty"`
}

type VolumeDiskAllocation struct {
	Status         string `json:"status"`
	AllocatedBytes *int64 `json:"allocated_bytes,omitempty"`
	LimitStatus    string `json:"limit_status"`
	LimitBytes     *int64 `json:"limit_bytes,omitempty"`
}

type VolumeCapacityObservation struct {
	PoolSpace                 VolumePoolSpace      `json:"pool_space"`
	ProjectDisk               VolumeDiskAllocation `json:"project_disk"`
	ProjectPoolDisk           VolumeDiskAllocation `json:"project_pool_disk"`
	QuotaEnforcement          string               `json:"quota_enforcement"`
	FilesystemAvailableStatus string               `json:"filesystem_available_status"`
	ConsistentSnapshot        bool                 `json:"consistent_snapshot"`
}

func volumeUsageCounters(s *api.StorageVolumeState) (*VolumeUsageCounters, string) {
	if s == nil || s.Usage == nil {
		return nil, "unavailable"
	}
	var out VolumeUsageCounters
	if s.Usage.Used > 0 {
		n := s.Usage.Used
		out.Used = &n
	}
	if s.Usage.Total > 0 {
		n := s.Usage.Total
		out.Total = &n
	}
	if out.Used == nil && out.Total == nil {
		return nil, "unavailable"
	}
	return &out, "native_reported"
}

func volumePoolSpace(s *api.ResourcesStoragePool) VolumePoolSpace {
	out := VolumePoolSpace{Status: "unavailable", Scope: "shared_native_pool"}
	if s == nil {
		return out
	}
	if s.Space.Total > 0 {
		n := s.Space.Total
		out.TotalBytes = &n
	}
	if s.Space.Used > 0 {
		n := s.Space.Used
		out.UsedBytes = &n
	}
	if out.TotalBytes != nil || out.UsedBytes != nil {
		out.Status = "native_reported"
	}
	return out
}

func volumeDiskAllocation(s *api.ProjectState, key string) VolumeDiskAllocation {
	out := VolumeDiskAllocation{Status: "unavailable", LimitStatus: "unavailable"}
	if s == nil {
		return out
	}
	v, ok := s.Resources[key]
	if !ok {
		out.Status = "not_reported"
		return out
	}
	if v.Usage < 0 || v.Limit < -1 {
		return out
	}
	out.Status = "native_reported"
	n := v.Usage
	out.AllocatedBytes = &n
	if v.Limit == -1 {
		out.LimitStatus = "not_configured"
	} else {
		n := v.Limit
		out.LimitStatus, out.LimitBytes = "configured", &n
	}
	return out
}

// Called only after independently verifying an owned Volume and its
// attachment, using the same confined client and exact derived pool.
// These separate read-only samples do not reserve bytes or prove quota,
// actual filesystem availability, or the outer host's limits.
func readVolumeCapacity(c incus.InstanceServer, project string, identity VolumeIdentity) (*VolumeUsageCounters, string, *VolumeCapacityObservation) {
	out := &VolumeCapacityObservation{
		PoolSpace:                 volumePoolSpace(nil),
		ProjectDisk:               volumeDiskAllocation(nil, "disk"),
		ProjectPoolDisk:           volumeDiskAllocation(nil, "disk."+identity.Pool),
		QuotaEnforcement:          "unverified",
		FilesystemAvailableStatus: "unavailable",
	}
	var usage *VolumeUsageCounters
	status := "unavailable"
	if c.HasExtension("storage_volume_state") {
		if s, err := c.GetStoragePoolVolumeState(identity.Pool, "custom", volumeNativeName(identity.ID)); err == nil {
			usage, status = volumeUsageCounters(s)
		}
	}
	if c.HasExtension("resources") {
		if s, err := c.GetStoragePoolResources(identity.Pool); err == nil {
			out.PoolSpace = volumePoolSpace(s)
		}
	}
	if c.HasExtension("project_usage") {
		if s, err := c.GetProjectState(project); err == nil {
			out.ProjectDisk = volumeDiskAllocation(s, "disk")
			out.ProjectPoolDisk = volumeDiskAllocation(s, "disk."+identity.Pool)
		}
	}
	return usage, status, out
}
