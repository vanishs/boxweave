package native

import (
	"github.com/lxc/incus/v7/shared/api"
	"testing"
)

func TestGPUSelectionAndReadback(t *testing.T) {
	g := GPUSelection{PCI: "0000:00:02.0", VendorID: "8086", ProductID: "1912"}
	v := []GPUSelection{g}
	if ValidateGPUSelection(&v) != nil {
		t.Fatal("valid GPU refused")
	}
	bad := []GPUSelection{{PCI: "", VendorID: "8086", ProductID: "1912"}}
	if ValidateGPUSelection(&bad) == nil {
		t.Fatal("wildcard accepted")
	}
	cards := []api.ResourcesGPUCard{{PCIAddress: g.PCI, VendorID: g.VendorID, ProductID: g.ProductID, Driver: "i915", DRM: &api.ResourcesGPUCardDRM{RenderName: "renderD128", RenderDevice: "226:128"}}}
	if !matchGPU(cards, g) || matchGPU(append(cards, cards[0]), g) {
		t.Fatal("GPU uniqueness not enforced")
	}
	i := &api.Instance{}
	i.Config = api.ConfigMap{gpuIntentKey: g.marker()}
	i.ExpandedConfig = api.ConfigMap{gpuIntentKey: g.marker()}
	i.Devices = api.DevicesMap{gpuDeviceName: g.device()}
	i.ExpandedDevices = api.DevicesMap{gpuDeviceName: g.device()}
	got, ok := observedGPU(i)
	if !ok || len(got) != 1 || got[0] != g {
		t.Fatal("exact attachment not observed")
	}
	i.Devices = nil
	if _, ok := observedGPU(i); ok {
		t.Fatal("inherited GPU accepted")
	}
	i.ExpandedDevices = nil
	if _, ok := observedGPU(i); ok {
		t.Fatal("orphan marker accepted")
	}
	i.Config = nil
	i.ExpandedConfig = nil
	if got, ok := observedGPU(i); !ok || len(got) != 0 {
		t.Fatal("GPU-free Box refused")
	}
}
