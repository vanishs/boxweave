package state

import (
	"encoding/json"
	"testing"
)

func TestForwardRetainableUpdateIntent(t *testing.T) {
	const id = "11111111-1111-4111-8111-111111111111"
	for _, c := range []struct {
		changes string
		want bool
	}{
		{`{"GPUDevices":[{"pci":"0000:00:02.0","vendor_id":"8086","product_id":"1912"}],"CPU":null,"MemoryMiB":null,"DiskGiB":null,"Nesting":null,"Internet":null,"Options":{"boot.autostart":false}}`, true},
		{`{"Description":"owned","Options":{}}`, true},
		{`{"GPUDevices":[],"Options":{}}`, true},
		{`{"Options":{"boot.autostart":false}}`, true},
		{`{"Options":{}}`, false},
		{`{"GPUDevices":null}`, false},
		{`{"GPUDevices":[{"pci":"0000:00:02.0","vendor_id":"8086","product_id":"1912","id":"1"}]}`, false},
		{`{"GPUDevices":[{"pci":"","vendor_id":"8086","product_id":"1912"}]}`, false},
		{`{"DiskGiB":10,"GPUDevices":[]}`, false},
		{`{"Internet":false,"GPUDevices":[]}`, false},
		{`{"Options":{"security.privileged":true}}`, false},
		{`{"Description":"owned","Options":{"boot.autostart":null}}`, false},
		{`{"raw.lxc":"invalid","GPUDevices":[]}`, false},
	} {
		raw, err := json.Marshal(map[string]any{"box_id":id,"changes":json.RawMessage(c.changes)})
		if err != nil {
			t.Fatal(err)
		}
		if got := forwardRetainableUpdateIntent(raw, id); got != c.want {
			t.Errorf("%s: got %v want %v", c.changes, got, c.want)
		}
		if forwardRetainableUpdateIntent(raw, "other") {
			t.Fatal("foreign intent accepted")
		}
	}
}
