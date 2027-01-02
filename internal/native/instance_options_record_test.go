package native

import (
	"bytes"
	"encoding/json"
	"testing"
)

func TestEvolutionBaselineRecordedInstanceOptionsV1(t *testing.T) {
	// Exact canonical bytes from the v1 baseline vocabulary. These are
	// deliberately codec fixtures, not authorization of native settings.
	const golden = `{"limits.cpu.allowance_percent":42,"limits.cpu.priority":5,"limits.processes":512,"limits.memory.enforce":"hard","limits.memory.swap":false,"boot.autostart.delay":3,"boot.stop.priority":4,"boot.host_shutdown_timeout":60,"boot.autostart.priority":2,"lxc.apparmor.profile":"generated","security.privileged":false,"security.idmap.isolated":false,"security.idmap.size":65536,"security.idmap.base":65536,"security.protection.delete":false,"boot.autostart":false,"security.guestapi":true,"lxc.apparmor.allow_nesting":false,"security.syscalls.intercept.mknod":true,"security.syscalls.intercept.setxattr":false,"security.syscalls.intercept.bpf":false,"security.syscalls.intercept.bpf.devices":false}`
	o, err := DecodeRecordedInstanceOptionsV1([]byte(golden))
	if err != nil || o.BootAutostart == nil || *o.BootAutostart || o.ForCreate().BootAutostart != o.BootAutostart {
		t.Fatal("explicit false lost", err)
	}
	raw, err := json.Marshal(o)
	if err != nil || !bytes.Equal(raw, []byte(golden)) {
		t.Fatal("baseline option wire changed", err)
	}
	o, err = DecodeRecordedInstanceOptionsV1([]byte("{}"))
	if err != nil || o.BootAutostart != nil || !*o.ForCreate().BootAutostart {
		t.Fatal("omission/default changed", err)
	}
	for _, bad := range []string{`{"future.option":true}`, `{"boot.autostart":false,"boot.autostart":true}`, `{"boot.autostart":null}`, `{"boot.autostart":1}`, `{"boot.autostart": true}`, `{"limits.cpu.priority":11}`, `{"BOOT.AUTOSTART":true}`, `null`, `[]`, `{"boot.autostart":true,"future.option":false}`} {
		if _, err = DecodeRecordedInstanceOptionsV1([]byte(bad)); err == nil {
			t.Fatalf("unsupported original accepted: %s", bad)
		}
	}
}

func TestAutoRestartRequiresExtensionAndPreservesFalse(t *testing.T) {
	o, err := DecodeRecordedInstanceOptionsV1([]byte(`{"boot.autorestart":false}`))
	if err != nil || o.IsZero() || !o.RequiresStop() || o.checkServerTuning(Status{}) == nil {
		t.Fatal("explicit false must require extension support")
	}
	status := Status{OptionalAPIExtensions: map[string]bool{"instance_auto_restart": true}}
	if o.checkServerTuning(status) != nil || !o.Matches(map[string]string{"boot.autorestart": "false"}) ||
		o.Matches(map[string]string{"boot.autorestart": "true"}) || (InstanceOptions{}).ForCreate().BootAutorestart != nil {
		t.Fatal("unexpected autorestart default or observation")
	}
}
