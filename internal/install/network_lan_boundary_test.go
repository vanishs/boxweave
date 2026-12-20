package install

import (
	"context"
	"errors"
	"net"
	"net/netip"
	"os"
	"strings"
	"testing"
)

func lanTestBoundary() nativeLANBoundary {
	return nativeLANBoundary{
		Project: "user-1001", Owner: nativeLANLink{"incusbr-1001", 5, 31415}, Uplinks: []nativeLANLink{{"eth0", 2, 31416}},
		Gateway4: netip.MustParsePrefix("10.83.0.1/24"), Gateway6: netip.MustParsePrefix("fd83::1/64"),
		Protected: []netip.Prefix{netip.MustParsePrefix("11.22.33.0/24"), netip.MustParsePrefix("2001:4860:1::/64"), netip.MustParsePrefix("192.168.9.232/32"), netip.MustParsePrefix("fd99::231/128")},
		Host:      []netip.Addr{netip.MustParseAddr("192.168.9.2"), netip.MustParseAddr("fd99::2")},
	}
}

func TestLANBoundaryACL(t *testing.T) {
	b := lanTestBoundary()
	b.Gateway4 = netip.MustParsePrefix("10.55.8.1/24")
	b.Gateway6 = netip.MustParsePrefix("fd55:8::1/64")
	target := NativePrepareTarget{Project: b.Project, Network: b.Owner.Name, ACL: "bw-test"}
	nw := s4b2UnitBridge()
	nw.Name, nw.Project = target.Network, "default"
	pair := s4b2TestPair()
	acl, err := b.acl(target, nw, []nativePeerBinding{pair}, nil)
	if err != nil {
		t.Fatal(err)
	}
	for _, tc := range []struct {
		addr string
		deny bool
	}{
		{"192.168.9.230", false}, {"192.168.9.232", true}, {"192.168.9.2", true}, {"fd99::230", false}, {"fd99::231", true},
		{"10.55.8.1", false}, {"fd55:8::1", false}, {"fd55:8::99", true}, {"10.55.8.99", true}, {"169.254.169.254", true}, {"11.22.33.7", true}, {"2001:4860:1::7", true}, {pair.TargetIPv4.String(), false}, {pair.TargetIPv6.String(), false},
	} {
		a := netip.MustParseAddr(tc.addr)
		index := 0
		if a.Is6() {
			index = 1
		}
		if s4b2CIDRMatches(acl.Egress[index].Destination, a) != tc.deny {
			t.Errorf("wrong reject for %s", a)
		}
	}
	revoked, err := b.acl(target, nw, nil, []nativePeerBinding{pair})
	if err != nil || len(revoked.Ingress) != 4 {
		t.Fatalf("revocation: %v %#v", err, revoked)
	}
	for _, r := range revoked.Ingress {
		if r.Action != "drop" {
			t.Fatal("missing revoked drop")
		}
	}
	nw.Config["ipv4.address"] = "10.55.8.3/24"
	if _, err = b.acl(target, nw, nil, nil); err == nil {
		t.Fatal("gateway drift accepted")
	}
}

func TestLANBoundaryTransition(t *testing.T) {
	b := lanTestBoundary()
	for _, mode := range []string{"fresh", "foreign", "wrong-fence", "write-error", "already-installed", "uncertain"} {
		t.Run(mode, func(t *testing.T) {
			writes := 0
			probe := func(context.Context, string) (uint64, bool, error) {
				if mode == "uncertain" {
					return 0, false, errors.New("unknown")
				}
				if mode == "foreign" {
					return 99, false, nil
				}
				if mode == "already-installed" || writes > 0 {
					return 42, true, nil
				}
				return 0, false, nil
			}
			witness := func(_ context.Context, p nativeLANRouteGuardPlan) error {
				if mode == "wrong-fence" {
					return errors.New("unexpected table")
				}
				if strings.Contains(p.Ruleset, "ct direction original") != (writes == 2 || mode == "already-installed") {
					t.Fatal("incorrect phase")
				}
				return nil
			}
			write := func(_ context.Context, batch string) error {
				writes++
				if writes == 1 && (!strings.HasPrefix(batch, "create table inet ") || strings.Contains(batch, "ct direction original")) {
					t.Fatal("bad initial fence")
				}
				if writes == 2 && !strings.HasPrefix(batch, "delete table inet handle 42\ncreate table inet ") {
					t.Fatal("non-atomic replacement")
				}
				if mode == "write-error" {
					return errors.New("write failed")
				}
				return nil
			}
			err := b.install(context.Background(), probe, witness, write)
			expected := map[string]int{"fresh": 2, "wrong-fence": 1, "write-error": 1}
			if writes != expected[mode] || (err == nil) != (mode == "fresh" || mode == "already-installed") {
				t.Fatalf("writes=%d err=%v", writes, err)
			}
		})
	}
}
func TestLANBoundaryInvalidBinding(t *testing.T) {
	b := lanTestBoundary()
	b.Gateway4 = netip.MustParsePrefix("10.83.0.255/24")
	if _, err := b.inventory(); err == nil {
		t.Fatal("accepted directed broadcast gateway")
	}
	for _, bad := range []nativeLANLink{{"incusbr-1001", 2, 3}, {"eth0", 5, 3}, {"eth0", 2, 31415}, {"eth0", 2, 0}, {"x\ny", 2, 3}} {
		b := lanTestBoundary()
		b.Uplinks[0] = bad
		if _, err := b.compileGuard(false); err == nil {
			t.Fatalf("accepted %v", bad)
		}
	}
}

func TestNativeLANRouteGuardExportNamespace(t *testing.T) {
	path := os.Getenv("BOXWEAVE_TEST_LAN_NAMESPACE_PLAN")
	if path == "" {
		t.Skip("dedicated network namespace fixture only")
	}
	b := lanTestBoundary()
	for _, l := range []*nativeLANLink{&b.Owner, &b.Uplinks[0]} {
		iface, err := net.InterfaceByName(l.Name)
		if err != nil {
			t.Fatal(err)
		}
		l.Index = iface.Index
	}
	plan, err := b.compileGuard(false)
	if err != nil {
		t.Fatal(err)
	}
	if os.Getenv("BOXWEAVE_TEST_LAN_READBACK") == "1" {
		if err = nativeLANRouteGuardKernelReadback(context.Background(), plan); err != nil {
			t.Fatal(err)
		}
		return
	}
	if err = os.WriteFile(path, []byte(plan.Ruleset), 0600); err != nil {
		t.Fatal(err)
	}
}
