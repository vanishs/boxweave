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
	// Incus v7.7 gpuPhysical.validateConfig rejects pci together with
	// vendorid/productid/id. Assert the wire shape independently of device().
	dev := g.device()
	if len(dev) != 3 || dev["type"] != "gpu" || dev["gputype"] != "physical" || dev["pci"] != g.PCI {
		t.Fatalf("unexpected native selector: %v", dev)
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
	i.ExpandedDevices[gpuDeviceName]["vendorid"] = g.VendorID
	if _, ok := observedGPU(i); ok {
		t.Fatal("conflicting selector accepted")
	}
	i.ExpandedDevices[gpuDeviceName] = g.device()
	i.ExpandedConfig[gpuIntentKey] = "0000:00:03.0/8086/1912"
	if _, ok := observedGPU(i); ok {
		t.Fatal("expanded marker drift accepted")
	}
	i.ExpandedConfig[gpuIntentKey] = g.marker()
	i.Config[gpuIntentKey] = "0000:00:03.0/8086/1912"
	if _, ok := observedGPU(i); ok {
		t.Fatal("local marker drift accepted")
	}
	i.Config[gpuIntentKey] = g.marker()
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
