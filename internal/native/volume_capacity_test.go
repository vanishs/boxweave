package native

import (
	"encoding/json"
	"errors"
	"strings"
	"testing"

	incus "github.com/lxc/incus/v7/client"
	"github.com/lxc/incus/v7/shared/api"
)

type capacityTestClient struct {
	incus.InstanceServer
	extensions bool
	denied     bool
	calls      []string
}

func (c *capacityTestClient) HasExtension(string) bool { return c.extensions }

func (c *capacityTestClient) GetStoragePoolVolumeState(pool, typ, name string) (*api.StorageVolumeState, error) {
	c.calls = append(c.calls, "volume:"+pool+":"+typ+":"+name)
	if c.denied {
		return nil, errors.New("denied")
	}
	return &api.StorageVolumeState{Usage: &api.StorageVolumeStateUsage{Total: 1 << 30}}, nil
}

func (c *capacityTestClient) GetStoragePoolResources(pool string) (*api.ResourcesStoragePool, error) {
	c.calls = append(c.calls, "pool:"+pool)
	if c.denied {
		return nil, errors.New("denied")
	}
	return &api.ResourcesStoragePool{Space: api.ResourcesStoragePoolSpace{Total: 1 << 40, Used: 1 << 39}}, nil
}

func (c *capacityTestClient) GetProjectState(project string) (*api.ProjectState, error) {
	c.calls = append(c.calls, "project:"+project)
	if c.denied {
		return nil, errors.New("denied")
	}
	return &api.ProjectState{Resources: map[string]api.ProjectStateResource{
		"disk":         {Usage: 2 << 30, Limit: -1},
		"disk.default": {Usage: 0, Limit: 3 << 30},
		"disk.other":   {Usage: 999, Limit: 999},
		"cpu":          {Usage: 99, Limit: 99},
	}}, nil
}

func TestVolumeCapacityObservations(t *testing.T) {
	id := VolumeIdentity{ID: "0123456789abcdef0123456789abcdef", Pool: "default"}
	c := &capacityTestClient{extensions: true}
	u, status, out := readVolumeCapacity(c, "user-1001", id)
	if status != "native_reported" || u == nil || u.Used != nil || u.Total == nil || *u.Total != 1<<30 {
		t.Fatal(u, status)
	}
	if out.PoolSpace.Status != "native_reported" || out.PoolSpace.Scope != "shared_native_pool" ||
		out.PoolSpace.TotalBytes == nil || *out.PoolSpace.TotalBytes != 1<<40 ||
		out.PoolSpace.UsedBytes == nil || *out.PoolSpace.UsedBytes != 1<<39 ||
		out.QuotaEnforcement != "unverified" || out.FilesystemAvailableStatus != "unavailable" || out.ConsistentSnapshot {
		t.Fatal(out)
	}
	if out.ProjectDisk.AllocatedBytes == nil || *out.ProjectDisk.AllocatedBytes != 2<<30 || out.ProjectDisk.LimitStatus != "not_configured" || out.ProjectDisk.LimitBytes != nil ||
		out.ProjectPoolDisk.AllocatedBytes == nil || *out.ProjectPoolDisk.AllocatedBytes != 0 || out.ProjectPoolDisk.LimitBytes == nil || *out.ProjectPoolDisk.LimitBytes != 3<<30 {
		t.Fatal(out)
	}
	if got := strings.Join(c.calls, ","); got != "volume:default:custom:bw-vol-"+id.ID+",pool:default,project:user-1001" {
		t.Fatal(got)
	}
	raw, err := json.Marshal(u)
	if err != nil || string(raw) != `{"total":1073741824}` {
		t.Fatal(string(raw), err)
	}
	raw, err = json.Marshal(out)
	if err != nil || strings.Contains(string(raw), "999") || strings.Contains(string(raw), "cpu") {
		t.Fatal(string(raw), err)
	}
}

func TestVolumeCapacityMissingAndDenied(t *testing.T) {
	for _, c := range []*capacityTestClient{{}, {extensions: true, denied: true}} {
		u, status, out := readVolumeCapacity(c, "user-1001", VolumeIdentity{Pool: "default"})
		if u != nil || status != "unavailable" || out.PoolSpace.TotalBytes != nil || out.ProjectDisk.AllocatedBytes != nil || out.ProjectPoolDisk.LimitBytes != nil || out.QuotaEnforcement != "unverified" {
			t.Fatal(u, status, out)
		}
		if !c.extensions && len(c.calls) != 0 {
			t.Fatal("unsupported native request dispatched", c.calls)
		}
	}
	for _, sample := range []*api.StorageVolumeState{nil, {}, {Usage: &api.StorageVolumeStateUsage{}}, {Usage: &api.StorageVolumeStateUsage{Total: -1}}} {
		if got, status := volumeUsageCounters(sample); got != nil || status != "unavailable" {
			t.Fatal(got, status)
		}
	}
	if got := volumePoolSpace(&api.ResourcesStoragePool{}); got.Status != "unavailable" || got.UsedBytes != nil || got.TotalBytes != nil {
		t.Fatal(got)
	}
	if got := volumeDiskAllocation(&api.ProjectState{}, "disk"); got.Status != "not_reported" || got.AllocatedBytes != nil {
		t.Fatal(got)
	}
	if got := volumeDiskAllocation(&api.ProjectState{Resources: map[string]api.ProjectStateResource{"disk": {Usage: -1, Limit: -2}}}, "disk"); got.Status != "unavailable" || got.AllocatedBytes != nil {
		t.Fatal(got)
	}
}
