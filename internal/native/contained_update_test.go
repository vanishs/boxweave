package native

import (
	"errors"
	"net/http"
	"testing"

	incus "github.com/lxc/incus/v7/client"
	"github.com/lxc/incus/v7/shared/api"
)

type containedUpdateFake struct {
	incus.InstanceServer
	a, b           *api.Instance
	op             *api.Operation
	opErr, listErr error
	ops            []api.Operation
	reads          int
	driftTag       bool
}

func (f *containedUpdateFake) GetOperation(string) (*api.Operation, string, error) {
	return f.op, "", f.opErr
}
func (f *containedUpdateFake) GetOperations() ([]api.Operation, error) { return f.ops, f.listErr }
func (f *containedUpdateFake) GetInstance(string) (*api.Instance, string, error) {
	f.reads++
	if f.reads == 2 {
		if f.driftTag {
			return f.b, "different", nil
		}
		return f.b, "tag", nil
	}
	return f.a, "tag", nil
}

func TestContainedUpdateNativeProof(t *testing.T) {
	for _, fault := range []string{"exact", "live-receipt", "active", "unavailable", "list-error", "too-many", "uuid-drift", "etag-drift", "config-drift", "running", "gpu-configured", "marker-drift", "nic-drift"} {
		t.Run(fault, func(t *testing.T) {
			fixture, boxes := peerACLFixture()
			b := boxes[0]
			inst := fixture.instances[b.Name]
			inst.Status = "Stopped"
			inst.Type = "container"
			again := *inst
			f := &containedUpdateFake{a: inst, b: &again, opErr: api.StatusErrorf(http.StatusNotFound, "expired")}
			switch fault {
			case "live-receipt":
				f.opErr = nil
				f.op = &api.Operation{StatusCode: api.Success}
			case "active", "missing-ack-active":
				f.ops = []api.Operation{{StatusCode: api.Running}}
			case "unavailable":
				f.opErr = errors.New("unavailable")
			case "list-error":
				f.listErr = errors.New("unavailable")
			case "too-many":
				f.ops = make([]api.Operation, 8193)
			case "uuid-drift":
				again.Config = api.ConfigMap{"volatile.uuid": "other"}
			case "etag-drift":
				f.driftTag = true
			case "config-drift":
				again.Description = "changed"
			case "running":
				inst.Status = "Running"
			case "gpu-configured":
				g := GPUSelection{PCI: "0000:00:02.0", VendorID: "8086", ProductID: "1912"}
				inst.Config[gpuIntentKey] = g.marker()
				inst.ExpandedConfig = api.ConfigMap{gpuIntentKey: g.marker()}
				inst.Devices[gpuDeviceName] = g.device()
				inst.ExpandedDevices[gpuDeviceName] = g.device()
			case "marker-drift":
				inst.Config[gpuIntentKey] = "unexpected"
			case "nic-drift":
				inst.ExpandedDevices["eth0"]["ipv4.address"] = "10.42.83.99"
			}
			got, e := observeContainedUpdate(t.Context(), f, "user-1001", b.Name, b.UUID, "old-native", "bwbr0", "bw-s4b2-native", b.MAC, b.IPv4, b.IPv6)
			if fault == "exact" {
				if e != nil || len(got) != 64 || f.reads != 2 {
					t.Fatal(got, e, f.reads)
				}
			} else if e == nil || got != "" {
				t.Fatal("unproved containment accepted", got, e)
			}
		})
	}
}

func TestContainedStoppedLocalInstance(t *testing.T) {
	for _, fault := range []string{"exact", "gpu-configured", "marker-drift", "running", "uuid-drift", "nic-drift"} {
		t.Run(fault, func(t *testing.T) {
			fixture, boxes := peerACLFixture()
			b := boxes[0]
			inst := fixture.instances[b.Name]
			inst.Status = "Stopped"
			inst.Type = "container"
			switch fault {
			case "gpu-configured":
				g := GPUSelection{PCI: "0000:00:02.0", VendorID: "8086", ProductID: "1912"}
				inst.Config[gpuIntentKey] = g.marker()
				inst.ExpandedConfig = api.ConfigMap{gpuIntentKey: g.marker()}
				inst.Devices[gpuDeviceName] = g.device()
				inst.ExpandedDevices[gpuDeviceName] = g.device()
			case "marker-drift":
				inst.Config[gpuIntentKey] = "unexpected"
			case "running":
				inst.Status = "Running"
			case "uuid-drift":
				inst.Config["volatile.uuid"] = "other"
			case "nic-drift":
				inst.ExpandedDevices["eth0"]["ipv4.address"] = "10.42.83.99"
			}
			got := ContainedStoppedLocalInstance(inst, "user-1001", b.Name, b.UUID, "bwbr0", "bw-s4b2-native", b.MAC, b.IPv4, b.IPv6)
			if got != (fault == "exact" || fault == "gpu-configured") {
				t.Fatal(fault, got)
			}
		})
	}
}

type containedLocalFake struct {
	*containedUpdateFake
	state    *api.InstanceState
	stateErr error
}

func (f *containedLocalFake) GetInstanceState(string) (*api.InstanceState, string, error) {
	return f.state, "", f.stateErr
}
func TestP33ContainedLocalNativeWitness(t *testing.T) {
	for _, fault := range []string{"exact", "gpu", "missing-ack", "missing-ack-active", "missing-ack-running", "active", "live-receipt", "state-error", "pid", "running", "etag", "drift"} {
		t.Run(fault, func(t *testing.T) {
			fixture, boxes := peerACLFixture()
			b := boxes[0]
			inst := fixture.instances[b.Name]
			inst.Status = "Stopped"
			inst.Type = "container"
			if fault == "gpu" {
				g := GPUSelection{PCI: "0000:00:02.0", VendorID: "8086", ProductID: "1912"}
				inst.Config[gpuIntentKey] = g.marker()
				inst.ExpandedConfig = api.ConfigMap{gpuIntentKey: g.marker()}
				inst.Devices[gpuDeviceName] = g.device()
				inst.ExpandedDevices[gpuDeviceName] = g.device()
			}
			again := *inst
			f := &containedLocalFake{containedUpdateFake: &containedUpdateFake{a: inst, b: &again, opErr: api.StatusErrorf(http.StatusNotFound, "expired")}, state: &api.InstanceState{Status: "Stopped"}}
			switch fault {
			case "active", "missing-ack-active":
				f.ops = []api.Operation{{StatusCode: api.Running}}
			case "live-receipt":
				f.opErr = nil
			case "state-error":
				f.stateErr = errors.New("unknown")
			case "pid":
				f.state.Pid = 123
			case "running", "missing-ack-running":
				f.state.Status = "Running"
			case "etag":
				f.driftTag = true
			case "drift":
				again.Description = "changed"
			}
			id := "old-native"
			if fault == "missing-ack" || fault == "missing-ack-active" || fault == "missing-ack-running" {
				id = ""
			}
			got, e := ObserveContainedLocalClient(t.Context(), f, "user-1001", b.Name, b.UUID, id, "bwbr0", "bw-s4b2-native", b.MAC, b.IPv4, b.IPv6)
			if fault == "exact" || fault == "gpu" || fault == "missing-ack" {
				if e != nil || len(got) != 64 || f.reads != 2 {
					t.Fatal(got, e)
				}
			} else if e == nil || got != "" {
				t.Fatal("unproved sibling accepted", got, e)
			}
		})
	}
}
