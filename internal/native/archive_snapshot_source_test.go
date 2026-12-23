package native

import (
	"testing"

	"github.com/lxc/incus/v7/shared/api"
)

func archiveSnapshotFixture(status string) *api.Instance {
	devices := api.DevicesMap{
		"root": {"type": "disk", "path": "/", "pool": "default"},
		"eth0": {
			"type": "nic", "network": "boxweave-bridge", "security.acls": "boxweave-owned",
			"security.acls.default.ingress.action": "reject",
			"security.ipv4_filtering":              "true", "security.ipv6_filtering": "true", "security.mac_filtering": "true",
		},
	}
	return &api.Instance{
		InstancePut:     api.InstancePut{Devices: devices},
		ExpandedDevices: devices,
		Status:          status,
		Type:            "container",
	}
}

func TestArchiveSnapshotCreateAllowsRunningRoot(t *testing.T) {
	running := archiveSnapshotFixture("Running")
	if !archiveRootShape(running) || archiveRootOnly(running) || !archiveSnapshotCreateSource(running) {
		t.Fatal("running box must allow crash-consistent snapshot create only")
	}
	stopped := archiveSnapshotFixture("Stopped")
	if !archiveRootOnly(stopped) || !archiveSnapshotCreateSource(stopped) {
		t.Fatal("stopped box must remain an archive root")
	}
	frozen := archiveSnapshotFixture("Frozen")
	if archiveSnapshotCreateSource(frozen) || archiveRootOnly(frozen) {
		t.Fatal("Frozen must refuse snapshot create and archive roots")
	}
}
