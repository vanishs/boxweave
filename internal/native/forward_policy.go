package native

import (
	"errors"
	"fmt"
	"github.com/vanishs/boxweave/internal/hostlayout"
	"net"
	"os"
	"strconv"
	"strings"
)

// ParseExternalForwardAllow validates operator-managed startup policy.
// Entries: interface/protocol/IP:port; IPv6 addresses use brackets.
// The single literal all explicitly enables operator-delegated external binds.
const ExternalForwardAll = "all"

func ParseExternalForwardAllow(raw string) (map[string]string, error) {
	rules := map[string]string{}
	if raw == "" {
		return rules, nil
	}
	if raw == ExternalForwardAll {
		return map[string]string{ExternalForwardAll: ""}, nil
	}
	if len(raw) > 8192 {
		return nil, ErrNativeUnsupported
	}
	for _, entry := range strings.Split(raw, ",") {
		parts := strings.Split(entry, "/")
		if len(parts) != 3 || parts[0] == "" || len(parts[0]) > 15 || strings.ContainsAny(parts[0], " *?[]\t\r\n") {
			return nil, ErrNativeUnsupported
		}
		host, port, err := net.SplitHostPort(parts[2])
		if err != nil {
			return nil, ErrNativeUnsupported
		}
		p, err := strconv.Atoi(port)
		if err != nil || strconv.Itoa(p) != port {
			return nil, ErrNativeUnsupported
		}
		f := ForwardSpec{Device: "bwpf-0123456789abcdef", Protocol: parts[1], HostBind: host, HostPort: p, GuestPort: 1, ExternalAcknowledged: true}
		if f.Validate() != nil || net.ParseIP(host).IsLoopback() || net.ParseIP(host).IsUnspecified() || parts[2] != net.JoinHostPort(host, port) {
			return nil, ErrNativeUnsupported
		}
		key := parts[1] + "/" + parts[2]
		if _, exists := rules[key]; exists {
			return nil, ErrNativeUnsupported
		}
		rules[key] = parts[0]
	}
	return rules, nil
}

// AuthorizeForwardCreate checks trusted startup policy and the current unique
// local interface address. This is NOT an ingress ACL or public reachability proof.
// Existing exact-owned forwards remain observable/deletable after policy removal.
func (r Reader) AuthorizeForwardCreate(f ForwardSpec) error {
	p, err := f.endpointPair()
	if err != nil {
		return err
	}
	l := p.Listen
	// Unix publication is independent of operator IP exposure policy.
	if l.Type == "unix" {
		_, err := authorizeUnixForwardCreate(f)
		return err
	}
	ip := net.ParseIP(l.Address)
	if ip.IsLoopback() {
		return nil
	}
	rules, err := ParseExternalForwardAllow(r.ExternalForwardAllow)
	if err != nil {
		return ErrForwardPolicyDenied
	}
	_, all := rules[ExternalForwardAll]
	if ip.IsUnspecified() {
		if all {
			return nil
		}
		return ErrForwardPolicyDenied
	}
	iface, allowed := rules[string(l.Type)+"/"+net.JoinHostPort(l.Address, strconv.Itoa(l.Port))]
	if !all && !allowed {
		return ErrForwardPolicyDenied
	}
	interfaces, err := net.Interfaces()
	if err != nil {
		return ErrForwardAddressUnverified
	}
	matches := 0
	for _, dev := range interfaces {
		addresses, err := dev.Addrs()
		if err != nil {
			return ErrForwardAddressUnverified
		}
		for _, a := range addresses {
			address, _, err := net.ParseCIDR(a.String())
			if err == nil && address.Equal(ip) {
				if (!all && dev.Name != iface) || dev.Flags&net.FlagUp == 0 || dev.Flags&net.FlagLoopback != 0 {
					return ErrForwardAddressUnverified
				}
				matches++
			}
		}
	}
	if matches != 1 {
		return ErrForwardAddressUnverified
	}
	return nil
}

// No mutation or unlink is performed by authorization.
var (
	ErrEndpointPathUnverified   = fmt.Errorf("FORWARD_ENDPOINT_PATH_UNVERIFIED: %w", ErrNativeUnsupported)
	ErrEndpointPathOccupied     = fmt.Errorf("FORWARD_ENDPOINT_PATH_OCCUPIED: %w", ErrNativeDependents)
	ErrEndpointEvidenceRequired = fmt.Errorf("FORWARD_ENDPOINT_ORIGINAL_EVIDENCE_REQUIRED: %w", ErrNativeUnsupported)
)

func authorizeUnixForwardCreate(f ForwardSpec) (hostlayout.EndpointObservation, error) {
	if os.Geteuid() != int(f.unixOwner.UID) {
		return hostlayout.EndpointObservation{}, ErrEndpointPathUnverified
	}
	o, err := hostlayout.InspectEndpointListener(f.unixOwner, f.ForwardID)
	if err != nil {
		if errors.Is(err, hostlayout.ErrEndpointOccupied) || errors.Is(err, hostlayout.ErrEndpointSocket) {
			return o, ErrEndpointPathOccupied
		}
		return o, ErrEndpointPathUnverified
	}
	if err = o.RequireAbsent(); err != nil {
		return o, ErrEndpointPathOccupied
	}
	return o, nil
}
