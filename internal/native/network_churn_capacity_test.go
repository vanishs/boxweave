package native

import (
	"context"
	"errors"
	"fmt"
	"net/netip"
	"testing"
	"time"

	"github.com/vanishs/boxweave/internal/networklimits"
)

// Model the actual allocator with synthetic durable holds, not physical
// guests. A deleted identity still holds all three members of its tuple.
func TestP2AllocatorRetainedChurnExhaustion(t *testing.T) {
	for _, tc := range []struct {
		prefix string
		count  int
	}{
		{"10.64.54.1/24", 253},
		{"10.64.56.1/21", 2045},
	} {
		t.Run(tc.prefix, func(t *testing.T) {
			start := time.Now()
			p4, p6 := netip.MustParsePrefix(tc.prefix), netip.MustParsePrefix("fd64:54::1/64")
			h := networklimits.NewAddressHolds()
			ctx := context.Background()
			calls := 0
			for n := 0; n < tc.count; n++ {
				i := createPeerInventory{p4: p4, holds: networklimits.NewAddressHolds()}
				if e := i.mergeHolds(ctx, "user-1001", func(context.Context, string, string) (networklimits.AddressHolds, error) { return h, nil }); e != nil {
					t.Fatal(e)
				}
				c := i.capacity()
				if c.NominalIPv4 != tc.count || c.RemainingIPv4UpperBound != tc.count-n || *c.DurableHeldIPv4 != n || *c.NativeOnlyBlockedIPv4 != 0 {
					t.Fatalf("at %d: %+v", n, c)
				}
				b, e := chooseCreatePeerBinding("incusbr-1001", "quarantine", fmt.Sprintf("p2-churn-%08d", n), p4, p6, i.holds.IPs, i.holds.MACs, func(v VerifiedStaticPeerBinding) (bool, error) {
					calls++
					if h.IPs[netip.MustParseAddr(v.IPv4)] || h.IPs[netip.MustParseAddr(v.IPv6)] || h.MACs[v.MAC] {
						t.Fatal("reused retained tuple member", v)
					}
					return true, nil
				})
				if e != nil {
					t.Fatal(n, e)
				}
				h.IPs[netip.MustParseAddr(b.IPv4)] = true
				h.IPs[netip.MustParseAddr(b.IPv6)] = true
				h.MACs[b.MAC] = true
			}
			i := createPeerInventory{p4: p4, holds: networklimits.NewAddressHolds()}
			if e := i.mergeHolds(ctx, "user-1001", func(context.Context, string, string) (networklimits.AddressHolds, error) { return h, nil }); e != nil {
				t.Fatal(e)
			}
			c := i.capacity()
			if c.RemainingIPv4UpperBound != 0 || c.Level != "EXHAUSTED" || *c.DurableHeldIPv4 != tc.count || len(h.MACs) != tc.count || len(h.IPs) != tc.count*2 {
				t.Fatal(c)
			}
			_, e := chooseCreatePeerBinding("incusbr-1001", "quarantine", "p2-after-exhaustion", p4, p6, i.holds.IPs, i.holds.MACs, func(VerifiedStaticPeerBinding) (bool, error) { calls++; return true, nil })
			if !errors.Is(e, ErrNetworkAddressCapacityExhausted) || calls != tc.count {
				t.Fatal(e, calls)
			}
			t.Logf("retained=%d ipv4=%d ipv6=%d mac=%d reserve_calls=%d exhaustion_refused_before_reservation elapsed=%s", tc.count, tc.count, tc.count, len(h.MACs), calls, time.Since(start))
		})
	}
}
