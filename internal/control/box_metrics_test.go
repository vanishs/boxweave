package control

import (
	"encoding/json"
	"strings"
	"testing"

	"github.com/lxc/incus/v7/shared/api"
)

func TestBoxMetricsStoppedAndRunning(t *testing.T) {
	f := &api.InstanceFull{State: &api.InstanceState{
		Status: "Stopped",
		Disk:   map[string]api.InstanceStateDisk{"root": {Usage: 42, Total: 100}},
	}}
	stopped := boxMetrics(f)
	if stopped["coverage"] != "PARTIAL" || stopped["cpu"] != nil || stopped["memory"] != nil || stopped["processes"] != nil || stopped["disks"] == nil {
		t.Fatalf("stopped state misrepresented: %+v", stopped)
	}
	f.State.Status = "Running"
	f.State.CPU.Usage = 1234
	f.State.Memory.Usage = 100
	f.State.Processes = 4
	f.State.Pid = 123
	f.State.Network = map[string]api.InstanceStateNetwork{"eth0": {HostName: "host-private", Counters: api.InstanceStateNetworkCounters{BytesReceived: 12}}}
	got := boxMetrics(f)
	raw, err := json.Marshal(got)
	if err != nil || !strings.Contains(string(raw), "usage_nanoseconds") || !strings.Contains(string(raw), "bytes_received") || strings.Contains(string(raw), "host-private") || strings.Contains(string(raw), "pid") {
		t.Fatalf("invalid projection: %s %v", raw, err)
	}
	if boxMetrics(&api.InstanceFull{})["coverage"] != "UNAVAILABLE" {
		t.Fatal("nil state must remain unavailable")
	}
}

func TestRuntimeDeviceProjection(t *testing.T) {
	full := &api.InstanceFull{State: &api.InstanceState{Status: "Running"}}
	full.ExpandedDevices = api.DevicesMap{
		"wan": {"type": "nic", "name": "eth1", "nictype": "physical", "parent": "PRIVATE"},
		"lan": {"type": "nic", "name": "eth2"},
		"gpu": {"type": "gpu", "pci": "PRIVATE"},
	}
	full.State.Network = map[string]api.InstanceStateNetwork{"eth1": {HostName: "PRIVATE", State: "down"}}
	raw, err := json.Marshal(new(metricHistory).box("test", full))
	if err != nil || strings.Contains(string(raw), "PRIVATE") || !strings.Contains(string(raw), "CONFIGURED_ONLY") ||
		!strings.Contains(string(raw), "NOT_OBSERVED") || !strings.Contains(string(raw), `"status":"OBSERVED"`) {
		t.Fatalf("bad device observation: %s", raw)
	}
}
