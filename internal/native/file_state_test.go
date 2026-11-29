package native

import (
	"context"
	"errors"
	"testing"
	"time"

	"github.com/lxc/incus/v7/shared/api"
)

func TestP1GuestFileSessionState(t *testing.T) {
	newInstance := func() *api.Instance {
		return &api.Instance{
			Status: "Stopped", StatusCode: api.Stopped, Type: "container",
			ExpandedDevices: api.DevicesMap{
				"root": {"type": "disk", "path": "/", "pool": "default"},
				"eth0": {"type": "nic", "network": "lab"},
			},
			ExpandedConfig: api.ConfigMap{},
		}
	}
	initial, err := selectGuestFileSessionState(newInstance(), true)
	if err != nil || initial.power != "Stopped" || initial.pool != "default" {
		t.Fatalf("candidate state: %+v %v", initial, err)
	}
	if _, err := observeGuestFileSessionState(context.Background(), nil, newInstance()); !errors.Is(err, ErrNativeUnsupported) {
		t.Fatalf("uncertified product gate not closed: %v", err)
	}
	for _, tc := range []struct {
		name   string
		mutate func(*api.Instance)
	}{
		{"wrong-code", func(i *api.Instance) { i.StatusCode = api.Starting }},
		{"starting", func(i *api.Instance) { i.Status = "Starting" }},
		{"stopping", func(i *api.Instance) { i.Status = "Stopping" }},
		{"frozen", func(i *api.Instance) { i.Status = "Frozen" }},
		{"saved-state", func(i *api.Instance) { i.Stateful = true }},
		{"ephemeral", func(i *api.Instance) { i.Ephemeral = true }},
		{"vm", func(i *api.Instance) { i.Type = "virtual-machine" }},
		{"extra-mount", func(i *api.Instance) {
			i.ExpandedDevices["data"] = map[string]string{"type": "disk", "path": "/data", "pool": "default"}
		}},
		{"custom-config", func(i *api.Instance) { i.ExpandedConfig["raw.lxc"] = "fixture" }},
		{"privileged", func(i *api.Instance) { i.ExpandedConfig["security.privileged"] = "true" }},
		{"missing-pool", func(i *api.Instance) { delete(i.ExpandedDevices["root"], "pool") }},
		{"missing-root", func(i *api.Instance) { delete(i.ExpandedDevices, "root") }},
		{"extra-device", func(i *api.Instance) { i.ExpandedDevices["extra"] = map[string]string{"type": "unix-char"} }},
	} {
		t.Run(tc.name, func(t *testing.T) {
			i := newInstance()
			tc.mutate(i)
			if _, err := selectGuestFileSessionState(i, true); !errors.Is(err, ErrNativeUnsupported) {
				t.Fatalf("unsupported fixture admitted: %v", err)
			}
		})
	}
	for _, state := range []string{"Running", "Ready"} {
		i := newInstance()
		i.Status = state
		s, err := selectGuestFileSessionState(i, false)
		if err != nil || s.power != "Running" || initial.matches(s) {
			t.Fatalf("running normalization or state transition: %+v %v", s, err)
		}
	}
	next := initial
	next.start = time.Unix(100, 0)
	if initial.matches(next) {
		t.Fatal("new start epoch accepted")
	}
	next = initial
	next.pool = "other"
	if initial.matches(next) || !initial.matches(initial) {
		t.Fatal("pool identity mismatch")
	}
}

func TestP1StoppedGuestFilePoolEvidence(t *testing.T) {
	p := &api.StoragePool{Name: "default", Driver: "dir", Status: "Created"}
	if !stoppedGuestFilePoolSupported("7.7", "default", p) {
		t.Fatal("tested scope not recognized")
	}
	for _, version := range []string{"", "7.6", "7.7.1", "7.8"} {
		if stoppedGuestFilePoolSupported(version, "default", p) {
			t.Fatalf("unverified version %s", version)
		}
	}
	if stoppedGuestFilePoolSupported("7.7", "other", p) || stoppedGuestFilePoolSupported("7.7", "default", nil) {
		t.Fatal("pool identity not checked")
	}
	p.Driver = "btrfs"
	if stoppedGuestFilePoolSupported("7.7", "default", p) {
		t.Fatal("unverified storage accepted")
	}
	p.Driver, p.Status = "dir", "Pending"
	if stoppedGuestFilePoolSupported("7.7", "default", p) {
		t.Fatal("unready storage accepted")
	}
}
