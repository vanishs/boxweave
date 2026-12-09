package native

import (
	"errors"
	"testing"

	"github.com/lxc/incus/v7/shared/api"
)

func TestProjectInterceptionExplicitOptIn(t *testing.T) {
	for _, tc := range []struct {
		key     string
		options func(*bool) InstanceOptions
	}{
		{"security.syscalls.intercept.mknod", func(v *bool) InstanceOptions { return InstanceOptions{InterceptMknod: v} }},
		{"security.syscalls.intercept.setxattr", func(v *bool) InstanceOptions { return InstanceOptions{InterceptSetxattr: v} }},
		{"security.syscalls.intercept.bpf", func(v *bool) InstanceOptions { return InstanceOptions{InterceptBPF: v} }},
		{"security.syscalls.intercept.bpf.devices", func(v *bool) InstanceOptions { return InstanceOptions{InterceptBPFDevices: v} }},
	} {
		t.Run(tc.key, func(t *testing.T) {
			for _, permission := range []string{"", "block", "full", "allow"} {
				project := map[string]string{"restricted": "true"}
				if permission != "" {
					project["restricted.containers.interception"] = permission
				}
				cfg := api.ConfigMap{}
				if tc.key == "security.syscalls.intercept.bpf.devices" {
					cfg["security.syscalls.intercept.bpf"] = "true"
				}
				request := tc.options(boolPtr(true))
				if !request.RequiresStop() {
					t.Fatal("explicit interception change must require stop")
				}
				err := request.Apply(cfg, project)
				if permission == "allow" {
					if err != nil || cfg[tc.key] != "true" {
						t.Fatalf("approved option rejected: %v", err)
					}
				} else if !errors.Is(err, ErrProjectInterceptionDenied) || cfg[tc.key] != "" {
					t.Fatalf("permission %q did not refuse enabling: %v", permission, err)
				}
				off := tc.options(boolPtr(false))
				if !off.RequiresStop() {
					t.Fatal("explicit disable must also require stop")
				}
				if err := off.Apply(cfg, project); err != nil || cfg[tc.key] != "false" {
					t.Fatalf("explicit disable lost: %v", err)
				}
			}
			cfg := api.ConfigMap{}
			if err := (InstanceOptions{}).ForCreate().Apply(cfg, map[string]string{"restricted.containers.interception": "allow"}); err != nil {
				t.Fatal(err)
			}
			if _, ok := cfg[tc.key]; ok {
				t.Fatal("Project allow must not implicitly enable interception")
			}
		})
	}
}

func TestProjectInterceptionDoesNotGrantOtherOptions(t *testing.T) {
	project := map[string]string{"restricted": "true", "restricted.containers.interception": "allow"}
	for _, request := range []InstanceOptions{
		{Privileged: boolPtr(true)},
		{AppArmorProfile: strPtr("unconfined")},
		{AppArmorProfile: strPtr("generated")},
		{InterceptBPFDevices: boolPtr(true)},
	} {
		if err := request.Apply(api.ConfigMap{}, project); err == nil {
			t.Fatalf("interception alone authorized unrelated or dependent option: %+v", request)
		}
	}
}
