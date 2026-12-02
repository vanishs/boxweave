package install

import (
	"testing"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/state"
)

func TestPR211DiscardLeaseExactUnbootedEUI64(t *testing.T) {
	b := state.VerifiedCreateBinding{MAC: "02:16:3e:11:22:33", IPv4: "10.42.85.12", IPv6: "fd42:4c5e:23f8:e443:16:3eff:fe11:2233"}
	for _, tc := range []struct {
		label         string
		lease         api.NetworkLease
		present, want bool
	}{
		{"static v4", api.NetworkLease{Hostname: "pending", Hwaddr: b.MAC, Address: b.IPv4, Type: "static"}, true, true},
		{"static v6", api.NetworkLease{Hostname: "pending", Hwaddr: b.MAC, Address: b.IPv6, Type: "static"}, true, true},
		{"Incus synthetic EUI64", api.NetworkLease{Hostname: "pending", Hwaddr: b.MAC, Address: b.IPv6, Type: "dynamic"}, true, true},
		{"dynamic v4", api.NetworkLease{Hostname: "pending", Hwaddr: b.MAC, Address: b.IPv4, Type: "dynamic"}, true, false},
		{"foreign hostname", api.NetworkLease{Hostname: "foreign", Hwaddr: b.MAC, Address: b.IPv6, Type: "dynamic"}, true, false},
		{"foreign MAC", api.NetworkLease{Hostname: "pending", Hwaddr: "02:16:3e:11:22:44", Address: b.IPv6, Type: "dynamic"}, true, false},
		{"missing MAC", api.NetworkLease{Hostname: "pending", Address: b.IPv6, Type: "dynamic"}, true, false},
		{"foreign address", api.NetworkLease{Hostname: "pending", Hwaddr: b.MAC, Address: "fd42:4c5e:23f8:e443::99", Type: "dynamic"}, true, false},
		{"absent static", api.NetworkLease{Hostname: "pending", Hwaddr: b.MAC, Address: b.IPv4, Type: "static"}, false, false},
		{"absent dynamic", api.NetworkLease{Hostname: "pending", Hwaddr: b.MAC, Address: b.IPv6, Type: "dynamic"}, false, false},
		{"unexpected type", api.NetworkLease{Hostname: "pending", Hwaddr: b.MAC, Address: b.IPv6, Type: "gateway"}, true, false},
	} {
		t.Run(tc.label, func(t *testing.T) {
			if got := discardLeaseOwned(tc.lease, "pending", b, tc.present); got != tc.want {
				t.Fatalf("got %t want %t", got, tc.want)
			}
		})
	}
	b.IPv6 = "fd42:4c5e:23f8:e443::99"
	if discardLeaseOwned(api.NetworkLease{Hostname: "pending", Hwaddr: b.MAC, Address: b.IPv6, Type: "dynamic"}, "pending", b, true) {
		t.Fatal("non-EUI64 dynamic address accepted")
	}
}
