package install

import (
	"context"
	"errors"
	"net"
	"net/netip"
	"strings"
)

type NativeLANReview struct {
	NativePeerFreshGuardReview
	LAN nativeLANRecord
}

func NativeLANFreshReview(ctx context.Context, uplink, protected string) (NativeLANReview, error) {
	var zero NativeLANReview
	if !nativeLANNFTIfName.MatchString(uplink) {
		return zero, errors.New("specify one reviewed LAN exit with --lan-uplink")
	}
	n, err := NativeScopedFreshReview(ctx)
	if err != nil {
		return zero, err
	}
	return reviewLANBoundary(ctx, n, uplink, protected)
}

func reviewLANBoundary(ctx context.Context, n NativePeerFreshGuardReview, uplink, protected string) (NativeLANReview, error) {
	var zero NativeLANReview
	if !nativeLANNFTIfName.MatchString(uplink) {
		return zero, errors.New("specify one reviewed LAN exit with --lan-uplink")
	}
	br, err := net.InterfaceByName(n.Bridge)
	if err != nil {
		return zero, err
	}
	up, err := net.InterfaceByName(uplink)
	if err != nil {
		return zero, err
	}
	for _, l := range []*net.Interface{br, up} {
		if g, e := nativeLANGroup(l.Name); e != nil || g != 0 {
			return zero, errors.New("fresh LAN requires unassigned interface groups")
		}
	}
	b := nativeLANBoundary{Project: n.Project, Owner: nativeLANLink{br.Name, br.Index, 31415}, Uplinks: []nativeLANLink{{up.Name, up.Index, 31416}}}
	b.Gateway4, err = netip.ParsePrefix(n.IPv4CIDR)
	if err != nil {
		return zero, err
	}
	b.Gateway6, err = netip.ParsePrefix(n.IPv6CIDR)
	if err != nil {
		return zero, err
	}
	if protected != "" {
		for _, s := range strings.Split(protected, ",") {
			p, e := netip.ParsePrefix(s)
			if e != nil || p.Masked().String() != s {
				return zero, errors.New("expected comma-separated canonical LAN protected prefixes")
			}
			b.Protected = append(b.Protected, p)
		}
	}
	r := nativeLANRecord{Boundary: b, HostSHA256: n.HostSHA256, UplinkMAC: up.HardwareAddr.String(), NativeReview: n.ReviewSHA256}
	r.Digest = r.digest()
	if err = r.validate(n.HostSHA256, n.Project, n.Bridge); err != nil {
		return zero, err
	}
	if _, err = r.live(true); err != nil {
		return zero, err
	}
	if err = nativeLANPorts(ctx, n.Bridge, nil); err != nil {
		return zero, err
	}
	plan, err := b.bootFence()
	if err != nil {
		return zero, err
	}
	if h, e := nativeLANHandle(ctx, plan.Table); e != nil || h != 0 {
		return zero, errors.New("LAN table absence not verified")
	}
	n.ReviewSHA256 = r.Digest
	return NativeLANReview{n, r}, nil
}
