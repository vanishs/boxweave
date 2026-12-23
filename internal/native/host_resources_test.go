package native

import (
	"encoding/json"
	"strings"
	"testing"

	"github.com/lxc/incus/v7/shared/api"
)

func TestProjectHostResourcesRedactsIdentifiers(t *testing.T) {
	in := &api.Resources{
		CPU:    api.ResourcesCPU{Architecture: "x86_64", Total: 8, Sockets: []api.ResourcesCPUSocket{{Name: "Example CPU", Vendor: "GenuineIntel"}}},
		Memory: api.ResourcesMemory{Total: 1024, Used: 256, HugepagesTotal: 0, HugepagesUsed: 0, HugepagesSize: 2097152},
		Storage: api.ResourcesStorage{Disks: []api.ResourcesStorageDisk{{
			ID: "nvme0n1", Model: "Example SSD", Type: "nvme", Size: 256, WWN: "eui.secret", Serial: "DISKSERIAL", FirmwareVersion: "FW1",
		}}},
		Network: api.ResourcesNetwork{Cards: []api.ResourcesNetworkCard{{
			PCIAddress: "0000:00:1f.6", Vendor: "Intel", Product: "Ethernet", Driver: "e1000e", FirmwareVersion: "NICFW",
			Ports: []api.ResourcesNetworkCardPort{{ID: "eth0", Address: "00:11:22:33:44:55", Protocol: "ethernet", LinkDetected: true, LinkSpeed: 1000}},
		}}},
		System: api.ResourcesSystem{UUID: "system-uuid", Serial: "SYSSERIAL", Vendor: "Vendor"},
	}
	got := projectHostResources(in)
	if got.State != "OBSERVED" || got.CPU == nil || got.CPU.Total != 8 || got.Memory == nil || got.Memory.Total != 1024 {
		t.Fatalf("summary missing: %+v", got)
	}
	if len(got.Storage) != 1 || got.Storage[0].ID != "nvme0n1" || len(got.Network) != 1 || got.Network[0].Ports[0].ID != "eth0" {
		t.Fatalf("inventory incomplete: %+v", got)
	}
	raw, err := json.Marshal(got)
	if err != nil {
		t.Fatal(err)
	}
	for _, leak := range []string{"eui.secret", "DISKSERIAL", "FW1", "NICFW", "00:11:22:33:44:55", "system-uuid", "SYSSERIAL"} {
		if strings.Contains(string(raw), leak) {
			t.Fatalf("redacted identifier leaked %q in %s", leak, raw)
		}
	}
}
