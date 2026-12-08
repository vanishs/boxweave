package native

import (
	"errors"
	"testing"

	incus "github.com/lxc/incus/v7/client"
	"github.com/lxc/incus/v7/shared/api"
)

func TestP4GPUFreeLifecycleGate(t *testing.T) {
	card := GPUSelection{PCI: "0000:00:02.0", VendorID: "8086", ProductID: "1912"}
	fixture := func() *api.Instance {
		return &api.Instance{
			InstancePut:    api.InstancePut{Config: api.ConfigMap{}, Devices: api.DevicesMap{}},
			ExpandedConfig: api.ConfigMap{}, ExpandedDevices: api.DevicesMap{},
		}
	}
	tests := []struct {
		name   string
		change func(*api.Instance)
		want   error
	}{
		{"cpu-only", func(i *api.Instance) {}, nil},
		{"exact-managed", func(i *api.Instance) {
			i.Config[gpuIntentKey] = card.marker()
			i.ExpandedConfig[gpuIntentKey] = card.marker()
			i.Devices[gpuDeviceName] = card.device()
			i.ExpandedDevices[gpuDeviceName] = card.device()
		}, ErrGPUDetachRequired},
		{"inherited-device", func(i *api.Instance) { i.ExpandedDevices[gpuDeviceName] = card.device() }, ErrGPUDrift},
		{"inherited-marker", func(i *api.Instance) { i.ExpandedConfig[gpuIntentKey] = card.marker() }, ErrGPUDrift},
		{"orphan-local-marker", func(i *api.Instance) { i.Config[gpuIntentKey] = card.marker() }, ErrGPUDrift},
		{"local-only", func(i *api.Instance) { i.Devices[gpuDeviceName] = card.device() }, ErrGPUDrift},
		{"unmanaged", func(i *api.Instance) { i.Devices["other"] = card.device(); i.ExpandedDevices["other"] = card.device() }, ErrGPUDrift},
		{"reserved-name-other-type", func(i *api.Instance) {
			i.Devices[gpuDeviceName] = map[string]string{"type": "none"}
			i.ExpandedDevices[gpuDeviceName] = i.Devices[gpuDeviceName]
		}, ErrGPUDrift},
	}
	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			inst := fixture()
			tc.change(inst)
			if err := CheckGPUFree(inst); !errors.Is(err, tc.want) {
				t.Fatalf("got %v want %v", err, tc.want)
			}
			_, verified := observedGPU(inst)
			if verified != (tc.want != ErrGPUDrift) {
				t.Fatal("incorrect archive/publication eligibility")
			}
		})
	}
	if !errors.Is(CheckGPUFree(nil), ErrGPUDrift) {
		t.Fatal("missing instance accepted")
	}
	if GPUDenialClass(ErrGPUDetachRequired) != "GPU_DETACH_REQUIRED" {
		t.Fatal("detach reason lost")
	}
}

func TestP4GPURebuildDigestRetainsLocalAndEffectivePolicy(t *testing.T) {
	card := GPUSelection{PCI: "0000:00:02.0", VendorID: "8086", ProductID: "1912"}
	inst := &api.Instance{InstancePut: api.InstancePut{Config: api.ConfigMap{}, Devices: api.DevicesMap{}}, ExpandedConfig: api.ConfigMap{}, ExpandedDevices: api.DevicesMap{}}
	base := rebuildPolicyDigest(inst)
	inst.Config[gpuIntentKey] = card.marker()
	if rebuildPolicyDigest(inst) == base {
		t.Fatal("local marker ignored")
	}
	inst.ExpandedConfig[gpuIntentKey] = card.marker()
	inst.Devices[gpuDeviceName] = card.device()
	inst.ExpandedDevices[gpuDeviceName] = card.device()
	attached := rebuildPolicyDigest(inst)
	if attached == base {
		t.Fatal("attachment ignored")
	}
	delete(inst.ExpandedDevices, gpuDeviceName)
	if rebuildPolicyDigest(inst) == attached {
		t.Fatal("effective attachment drift ignored")
	}
}

type p4GPUUnavailableClient struct {
	incus.InstanceServer
	allow bool
}

func (c p4GPUUnavailableClient) GetProject(name string) (*api.Project, string, error) {
	permission := "block"
	if c.allow {
		permission = "allow"
	}
	return &api.Project{Name: name, ProjectPut: api.ProjectPut{Config: api.ConfigMap{"restricted": "true", "restricted.devices.gpu": permission}}}, "project", nil
}
func (c p4GPUUnavailableClient) GetServerResources() (*api.Resources, error) {
	return &api.Resources{}, nil
}
func TestP4GPUStartAndRestartPreconditions(t *testing.T) {
	inst := &api.Instance{InstancePut: api.InstancePut{Config: api.ConfigMap{}, Devices: api.DevicesMap{}}, ExpandedConfig: api.ConfigMap{}, ExpandedDevices: api.DevicesMap{}}
	if err := checkGPUStart(nil, "user-1001", inst); err != nil {
		t.Fatal("CPU-only start depends on inventory", err)
	}
	card := GPUSelection{PCI: "0000:00:02.0", VendorID: "8086", ProductID: "1912"}
	inst.Config[gpuIntentKey] = card.marker()
	if err := checkGPUStart(nil, "user-1001", inst); !errors.Is(err, ErrGPUDrift) {
		t.Fatal("drift not rejected", err)
	}
	inst.ExpandedConfig[gpuIntentKey] = card.marker()
	inst.Devices[gpuDeviceName] = card.device()
	inst.ExpandedDevices[gpuDeviceName] = card.device()
	if err := checkGPUStart(p4GPUUnavailableClient{}, "user-1001", inst); !errors.Is(err, ErrGPUDenied) {
		t.Fatal("project denial lost", err)
	}
	if err := checkGPUStart(p4GPUUnavailableClient{allow: true}, "user-1001", inst); !errors.Is(err, ErrGPUUnavailable) {
		t.Fatal("missing GPU accepted", err)
	}
}
