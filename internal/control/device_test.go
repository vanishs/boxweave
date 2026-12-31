package control

import (
	"errors"
	"github.com/vanishs/boxweave/internal/native"
	"testing"
)

func TestDeviceQuerySelection(t *testing.T) {
	ds := map[string]map[string]string{"a": {"type": "unix-char", "source": "/dev/ttyUSB0"}, "b": {"type": "unix-hotplug"}}
	for _, tc := range []struct {
		q            deviceQuery
		count, props int
	}{
		{deviceQuery{}, 2, 2}, {deviceQuery{Name: "a"}, 1, 2}, {deviceQuery{Name: "a", Key: "type"}, 1, 1},
		{deviceQuery{Key: "type"}, 0, 0}, {deviceQuery{Name: "missing"}, 0, 0}, {deviceQuery{Name: "a", Key: "missing"}, 0, 0},
	} {
		got, e := tc.q.selectDevices(ds)
		if (e == nil) != (tc.count > 0) || len(got) != tc.count || len(got["a"]) != tc.props {
			t.Fatal(tc, got, e)
		}
		if e != nil && newToolFailure("box_device_get", e).Code != "INVALID_INPUT" {
			t.Fatal(e)
		}
	}
	if _, e := (deviceQuery{}).selectDevices(nil); !errors.Is(e, native.ErrUnverified) {
		t.Fatal(e)
	}
}
