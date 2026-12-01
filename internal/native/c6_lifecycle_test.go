package native

import (
	"testing"

	"github.com/lxc/incus/v7/shared/api"
)

func TestC6RestartNativeEvidence(t *testing.T) {
	const id = "c3177bbd-f420-486e-a86b-0387af17a59d"
	cases := []struct {
		description, ref string
		status           api.StatusCode
		valid            bool
	}{
		{"Restarting instance", "/1.0/instances/my-box", api.Success, true},
		{"Restarting instance", "/1.0/instances/my-box?project=user-1001", api.Success, true},
		{"Restarting instance", "/1.0/instances/my-box?project=foreign", api.Success, false},
		{"Restarting instance", "/1.0/instances/my-box?project=user-1001&project=foreign", api.Success, false},
		{"Restarting instance", "/1.0/instances/other-box", api.Success, false},
		{"Restarting instance", "https://example.invalid/1.0/instances/my-box", api.Success, false},
		{"Restarting instance", "/1.0/instances/my-box", api.Failure, false},
		{"Starting instance", "/1.0/instances/my-box", api.Success, false},
	}
	for _, c := range cases {
		op := &api.Operation{ID: id, Class: api.OperationClassTask, Description: c.description, Resources: map[string][]string{"instances": {c.ref}}, StatusCode: c.status}
		if got := VerifiedRestartOperation(op, id, "user-1001", "my-box"); got != c.valid {
			t.Fatalf("wrong verification for %+v: %v", c, got)
		}
		if VerifiedRestartOperation(op, "other", "user-1001", "my-box") {
			t.Fatal("substituted operation accepted")
		}
	}
}

func TestC6VolumeAttachmentNativeDevice(t *testing.T) {
	identity := VolumeIdentity{Pool: "pool", ID: "abcdefghijklmn0123456789"}
	attachment := VolumeAttachment{Path: "/mnt/data"}
	before := volumeDisk(identity, attachment)
	if _, ok := before["readonly"]; ok {
		t.Fatal("legacy writable device changed")
	}
	attachment.ReadOnly = true
	after := volumeDisk(identity, attachment)
	if after["readonly"] != "true" || len(after) != len(before)+1 {
		t.Fatal(after)
	}
	for k, v := range before {
		if after[k] != v {
			t.Fatal(k, after)
		}
	}
}
