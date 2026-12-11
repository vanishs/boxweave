package control

import (
	"testing"

	"github.com/vanishs/boxweave/internal/native"
)

func TestCreateNativeResourceShapeMustMatchOriginalIntent(t *testing.T) {
	in := createBoxInput{
		Name: "real-native", CPU: 2, MemoryMiB: 768, DiskGiB: 4, Nesting: false,
	}
	base := native.BoxState{GPUConfigState: "NONE", CPU: "2", Memory: "768MiB", RootDiskSize: "4GiB", Nesting: false}
	if !exactCreateNativeShape(base, in) {
		t.Fatal("exact post-read incorrectly refused")
	}
	tests := []struct {
		name  string
		shape native.BoxState
	}{
		{"cpu", native.BoxState{GPUConfigState: "NONE", CPU: "1", Memory: base.Memory, RootDiskSize: base.RootDiskSize}},
		{"memory", native.BoxState{GPUConfigState: "NONE", CPU: base.CPU, Memory: "512MiB", RootDiskSize: base.RootDiskSize}},
		{"disk", native.BoxState{GPUConfigState: "NONE", CPU: base.CPU, Memory: base.Memory, RootDiskSize: "2GiB"}},
		{"nesting", native.BoxState{GPUConfigState: "NONE", CPU: base.CPU, Memory: base.Memory, RootDiskSize: base.RootDiskSize, Nesting: true}},
	}
	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			if exactCreateNativeShape(tc.shape, in) {
				t.Fatal("wrong native guest configuration was accepted")
			}
		})
	}
}

func TestPR178CreateShapeRequiresPersistedAutostartDefault(t *testing.T) {
	in := createBoxInput{Name: "autostart-default", CPU: 2, MemoryMiB: 768, DiskGiB: 4}
	in.InstanceOptions = in.InstanceOptions.ForCreate()
	observed := native.BoxState{GPUConfigState: "NONE", CPU: "2", Memory: "768MiB", RootDiskSize: "4GiB",
		NativeOptions: map[string]string{"boot.autostart": "true"}}
	if !exactCreateNativeShape(observed, in) {
		t.Fatal("valid native default rejected")
	}
	observed.NativeOptions["boot.autostart"] = "false"
	if exactCreateNativeShape(observed, in) {
		t.Fatal("native false accepted for default true")
	}
	delete(observed.NativeOptions, "boot.autostart")
	if exactCreateNativeShape(observed, in) {
		t.Fatal("native unset accepted for default true")
	}
}

func TestP4CreateDoesNotInheritGPU(t *testing.T) {
	in := createBoxInput{CPU: 2, MemoryMiB: 768, DiskGiB: 4}
	got := native.BoxState{CPU: "2", Memory: "768MiB", RootDiskSize: "4GiB", GPUConfigState: "NONE"}
	if !exactCreateNativeShape(got, in) {
		t.Fatal("GPU-free create refused")
	}
	for _, state := range []string{"", "CONFIGURED", "UNVERIFIED"} {
		got.GPUConfigState = state
		if exactCreateNativeShape(got, in) {
			t.Fatalf("accepted GPU state %q", state)
		}
	}
	got.GPUConfigState = "NONE"
	got.GPUDevices = []native.GPUSelection{{PCI: "0000:00:02.0", VendorID: "8086", ProductID: "1912"}}
	if exactCreateNativeShape(got, in) {
		t.Fatal("contradictory GPU assignment accepted")
	}
}

func TestCreateNativeUserMetadataMatchOriginal(t *testing.T) {
	in := createBoxInput{CPU: 1, MemoryMiB: 256, DiskGiB: 2, UserMetadata: map[string]string{"topic": "ci.v1"}}
	b := native.BoxState{CPU: "1", Memory: "256MiB", RootDiskSize: "2GiB", GPUConfigState: "NONE", UserMetadata: &map[string]string{"topic": "ci.v1"}}
	if !exactCreateNativeShape(b, in) {
		t.Fatal("matching metadata refused")
	}
	b.MetadataMap()["extra"] = "unexpected"
	if exactCreateNativeShape(b, in) {
		t.Fatal("unexpected label inherited")
	}
	delete(b.MetadataMap(), "extra")
	b.UserMetadataCoverage = "UNVERIFIED"
	if exactCreateNativeShape(b, in) {
		t.Fatal("unverified metadata accepted")
	}
}
