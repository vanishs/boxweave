package native

import (
	"errors"
	"fmt"
	"github.com/lxc/incus/v7/shared/api"
	"golang.org/x/sys/unix"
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
	probe := func(*api.ResourcesGPUCardDRM) string { return "" }
	if matchGPU(cards, g, probe) != nil || matchGPU(append(cards, cards[0]), g, probe) == nil {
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

func TestGPURenderDeviceObservation(t *testing.T) {
	d := &api.ResourcesGPUCardDRM{RenderName: "renderD128", RenderDevice: "226:128"}
	for _, tc := range []struct {
		name, want string
		mode       uint32
		dev        uint64
		err        error
	}{
		{"actual char", "", unix.S_IFCHR | 0660, unix.Mkdev(226, 128), nil},
		{"missing in nested host", "RENDER_DEVICE_MISSING", 0, 0, unix.ENOENT},
		{"missing parent directory", "RENDER_DEVICE_MISSING", 0, 0, unix.ENOTDIR},
		{"permission", "RENDER_DEVICE_UNVERIFIED", 0, 0, unix.EACCES},
		{"wrong device", "RENDER_DEVICE_UNVERIFIED", unix.S_IFCHR | 0660, unix.Mkdev(226, 129), nil},
		{"regular file", "RENDER_DEVICE_UNVERIFIED", unix.S_IFREG | 0660, unix.Mkdev(226, 128), nil},
		{"symlink", "RENDER_DEVICE_UNVERIFIED", unix.S_IFLNK, unix.Mkdev(226, 128), nil},
	} {
		t.Run(tc.name, func(t *testing.T) {
			got := renderDeviceReason(d, func(path string, st *unix.Stat_t) error {
				if path != "/dev/dri/renderD128" {
					t.Fatalf("unexpected path %s", path)
				}
				st.Mode = tc.mode
				st.Rdev = tc.dev
				return tc.err
			})
			if got != tc.want {
				t.Fatalf("got %q want %q", got, tc.want)
			}
		})
	}
	for _, bad := range []*api.ResourcesGPUCardDRM{nil, {RenderName: "../renderD128", RenderDevice: "226:128"}, {RenderName: "card1", RenderDevice: "226:1"}, {RenderName: "renderD128"}} {
		if got := renderDeviceReason(bad, func(string, *unix.Stat_t) error { t.Fatal("invalid path stat"); return nil }); got != "DRM_RENDER_UNOBSERVED" {
			t.Fatal(got)
		}
	}
}

func TestGPUInventoryAndDispatchAgree(t *testing.T) {
	card := func(pci string) api.ResourcesGPUCard {
		return api.ResourcesGPUCard{PCIAddress: pci, VendorID: "8086", ProductID: "1912", Driver: "i915", DRM: &api.ResourcesGPUCardDRM{RenderName: "renderD128", RenderDevice: "226:128"}}
	}
	a, b, c := card("0000:00:02.0"), card("0000:00:03.0"), card("0000:00:04.0")
	b.DRM = &api.ResourcesGPUCardDRM{RenderName: "renderD129", RenderDevice: "226:129"}
	probe := func(d *api.ResourcesGPUCardDRM) string {
		if d.RenderName == "renderD129" {
			return "RENDER_DEVICE_MISSING"
		}
		return ""
	}
	cards := []api.ResourcesGPUCard{b, a, c, c}
	out := projectGPUInventory(cards, probe)
	if out.State != "OBSERVED" || out.ObservedCardCount != 4 || out.EligibleCardCount != 1 || len(out.Cards) != 1 || out.Cards[0].GPUSelection != cardSelection(a) || out.ExcludedCardCounts["RENDER_DEVICE_MISSING"] != 1 || out.ExcludedCardCounts["PCI_AMBIGUOUS"] != 2 {
		t.Fatalf("bad inventory %+v", out)
	}
	if matchGPU(cards, cardSelection(a), probe) != nil || !errors.Is(matchGPU(cards, cardSelection(b), probe), ErrGPUDeviceMissing) || matchGPU(cards, cardSelection(c), probe) == nil {
		t.Fatal("dispatch diverged from discovery")
	}
	if got := projectGPUInventory(nil, probe); got.State != "OBSERVED" || got.ObservedCardCount != 0 || got.EligibleCardCount != 0 || len(got.Cards) != 0 {
		t.Fatal(got)
	}
	many := []api.ResourcesGPUCard{}
	for i := 0; i < 33; i++ {
		many = append(many, card(fmt.Sprintf("0000:%02x:00.0", i)))
	}
	if got := projectGPUInventory(many, probe); got.State != "PARTIAL" || got.ObservedCardCount != 33 || got.EligibleCardCount != 33 || len(got.Cards) != 32 {
		t.Fatal(got)
	}
}

func TestGPUPostconditionAndDenial(t *testing.T) {
	none := []GPUSelection{}
	g := []GPUSelection{{PCI: "0000:00:02.0", VendorID: "8086", ProductID: "1912"}}
	if !gpuChangesMatch(&none, BoxState{GPUConfigState: "NONE"}) || gpuChangesMatch(&none, BoxState{}) || gpuChangesMatch(&none, BoxState{GPUConfigState: "UNVERIFIED"}) || gpuChangesMatch(&g, BoxState{GPUDevices: g}) || !gpuChangesMatch(&g, BoxState{GPUDevices: g, GPUConfigState: "CONFIGURED"}) {
		t.Fatal("missing exact postcondition")
	}
	for _, tc := range []struct {
		err   error
		class string
	}{
		{ErrGPUDeviceMissing, "GPU_RENDER_DEVICE_MISSING"}, {ErrGPUDeviceUnverified, "GPU_RENDER_DEVICE_UNVERIFIED"}, {ErrGPUUnavailable, "GPU_INVENTORY_UNVERIFIED"}, {ErrGPUDenied, "PROJECT_GPU_DENIED"}, {ErrGPUStopped, "GPU_REQUIRES_STOPPED"}, {ErrGPUDrift, "GPU_CONFIG_UNVERIFIED"}, {ErrGPUInvalid, "GPU_INVALID_SELECTION"}, {ErrNativeUnsupported, ""},
	} {
		if GPUDenialClass(tc.err) != tc.class {
			t.Fatal(tc)
		}
	}
}
