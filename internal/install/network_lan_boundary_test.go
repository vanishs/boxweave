package install

import (
	"context"
	"errors"
	"net"
	"net/netip"
	"os"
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
	fence, err := b.bootFence()
	if err != nil {
		t.Fatal(err)
	}
	guard, err := b.compileGuard(false)
	if err != nil {
		t.Fatal(err)
	}
	for _, mode := range []string{"fresh", "foreign", "wrong-fence", "write-error", "canceled", "uncertain", "missing", "wrong-table", "same-plan"} {
		t.Run(mode, func(t *testing.T) {
			ctx, cancel := context.WithCancel(context.Background())
			defer cancel()
			writes, reads := 0, 0
			witness := func(_ context.Context, p nativeLANRouteGuardPlan, create bool) (uint64, error) {
				reads++
				if create {
					if writes != 1 || p.DigestSHA256 != guard.DigestSHA256 {
						t.Fatal("incorrect poststate")
					}
					if mode == "uncertain" {
						return 0, errors.New("readback failed")
					}
					if mode == "missing" {
						return 0, nil
					}
					return 43, nil
				}
				if writes != 0 || p.DigestSHA256 != fence.DigestSHA256 {
					t.Fatal("incorrect preimage")
				}
				switch mode {
				case "foreign":
					return 99, nil
				case "wrong-fence":
					return 0, errors.New("unexpected table")
				case "canceled":
					cancel()
				}
				return 42, nil
			}
			write := func(_ context.Context, batch string) error {
				writes++
				if batch != "delete table inet handle 42\ncreate table inet "+guard.Table+"\n"+guard.Ruleset {
					t.Fatal("non-atomic replacement")
				}
				if mode == "write-error" {
					return errors.New("write failed")
				}
				return nil
			}
			next := guard
			if mode == "wrong-table" {
				next.Table = "other"
			} else if mode == "same-plan" {
				next = fence
			}
			err := replaceLANFence(ctx, fence, next, 42, witness, write)
			expected := map[string]int{"fresh": 1, "uncertain": 1, "missing": 1, "write-error": 1}
			wantReads := 1 + expected[mode]
			if mode == "write-error" || mode == "wrong-table" || mode == "same-plan" {
				wantReads--
			}
			if writes != expected[mode] || reads != wantReads || (err == nil) != (mode == "fresh") {
				t.Fatalf("reads=%d writes=%d err=%v", reads, writes, err)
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
