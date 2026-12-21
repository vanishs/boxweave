package install

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"net/netip"
	"os/exec"
	"strconv"
	"strings"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/native"
	"github.com/vanishs/boxweave/internal/state"
)

const lanDisableFlows = "lan_disable_flows"

var errLANFlows = errors.New("LAN disable flow evidence unavailable")

// Only the original operation ID crosses the privilege boundary.
func NativeLANDisableFlows(ctx context.Context, original string) error {
	reply, err := nativeScopedRootCall(ctx, NativePeerRootRequest{OperationID: original, ReviewMode: lanDisableFlows})
	if err != nil || reply != (NativePeerRootResponse{Status: "LAN_FLOWS_ABSENT"}) {
		return errLANFlows
	}
	return nil
}

func lanDisableOriginal(t state.RecoveryTarget) bool {
	var in struct {
		BoxID   string                 `json:"box_id"`
		Changes native.InstanceChanges `json:"changes"`
	}
	return t.Action == "box_update" && t.State == "VERIFYING" && t.NativeID != "" &&
		t.OwnedState == "OWNED" && t.UUID != "" && t.UUID == t.Incarnation && !t.Released &&
		t.Name != "" && t.Resource == "box:"+t.Name && json.Unmarshal([]byte(t.SafeIntent), &in) == nil &&
		in.BoxID == t.UUID && in.Changes.Internet != nil && !*in.Changes.Internet
}

func disableLANFlows(ctx context.Context, db *state.Store, id, project, bridge string) error {
	t, err := db.ReadRecoveryTarget(ctx, project, id)
	if err != nil || !lanDisableOriginal(t) {
		return errLANFlows
	}
	box, err := db.OwnedBox(ctx, project, t.UUID)
	if err != nil || box.Name != t.Name || box.Incarnation != t.Incarnation {
		return errLANFlows
	}
	pin, err := db.LifecyclePinnedNIC(ctx, id, box)
	if err != nil || pin == nil || pin.Bridge != bridge {
		return errLANFlows
	}
	record, err := nativeLANLoad(project, bridge)
	if err != nil {
		return err
	}
	b := record.Boundary
	root, err := prepareClient(ctx)
	if err != nil {
		return err
	}
	defer root.Disconnect()
	peer := native.PeerACLBox{Name: t.Name, UUID: t.UUID, IPv4: pin.IPv4, IPv6: pin.IPv6, MAC: pin.MAC}
	scope := NativePeerBridgeAuditTarget{Project: project, Bridge: bridge, ACL: pin.ACL, Boxes: []native.PeerACLBox{peer}}
	verify := func() error {
		current, e := db.ReadRecoveryTarget(ctx, project, id)
		if e != nil || !lanDisableOriginal(current) || current.NativeID != t.NativeID || current.UUID != t.UUID || current.Name != t.Name {
			return errLANFlows
		}
		now, e := db.LifecyclePinnedNIC(ctx, id, box)
		if e != nil || now == nil || *now != *pin {
			return errLANFlows
		}
		inst, _, e := root.UseProject(project).GetInstance(t.Name)
		if e != nil || inst == nil || inst.Config["volatile.uuid"] != t.UUID ||
			native.ValidatePeerACLBox(inst, project, bridge, pin.ACL, peer, false) != nil {
			return errLANFlows
		}
		for _, devices := range []api.DevicesMap{inst.Devices, inst.ExpandedDevices} {
			if devices["eth0"]["security.acls.default.egress.action"] != "reject" {
				return errLANFlows
			}
		}
		return ctx.Err()
	}
	exclusive := func() error {
		if err := b.observeOwned(ctx); err != nil {
			return err
		}
		networks, e := root.GetNetworksAllProjects()
		if e != nil {
			return e
		}
		instances, e := root.GetInstancesAllProjects(api.InstanceTypeAny)
		if e != nil {
			return e
		}
		if _, e = nativeNetworkScopeFromInventory(scope, networks, instances, 1); e != nil {
			return e
		}
		var routes [2][]nativePeerHostRoute
		for i, af := range []string{"-4", "-6"} {
			out, e := nativePeerHostIPOS(ctx, "-j", af, "route", "show", "table", "all")
			if e != nil {
				return e
			}
			routes[i], e = nativePeerHostRoutesParse(out)
			if e != nil {
				return e
			}
		}
		_, e = nativeHostRouteScopeFromRows(scope, routes[0], routes[1], 1)
		return e
	}
	return b.drainLANFlows(ctx, peer, lanConntrackOS, verify, exclusive)
}

// conntrack writes rows to stdout and the count to stderr. CombinedOutput
// can splice the summary into a partially flushed row on busy machines.
func lanConntrackOS(ctx context.Context, args ...string) ([]byte, error) {
	cmd := exec.CommandContext(ctx, "/usr/sbin/conntrack", args...)
	cmd.Env = []string{"LC_ALL=C", "PATH=/usr/sbin:/usr/bin:/sbin:/bin"}
	var summary bytes.Buffer
	cmd.Stderr = &summary
	rows, err := cmd.Output()
	return append(append(rows, '\n'), summary.Bytes()...), err
}

type lanFlow struct{ family, src, dst string }

// Read original tuples only. Never infer scope from the NAT reply tuple.
// The bridge includes the gateway and all possible Peer destinations.
func (b nativeLANBoundary) externalFlows(ctx context.Context, peer native.PeerACLBox, run nativePeerConntrackRun) ([]lanFlow, error) {
	var flows []lanFlow
	seen := map[lanFlow]bool{}
	for _, f := range []struct {
		family, src string
		bridge      netip.Prefix
	}{{"ipv4", peer.IPv4, b.Gateway4}, {"ipv6", peer.IPv6, b.Gateway6}} {
		src, err := nativePeerConntrackAddr(f.src, f.family == "ipv6")
		if err != nil || !f.bridge.Contains(src) || src == f.bridge.Addr() || src.String() != f.src {
			return nil, errLANFlows
		}
		data, err := run(ctx, "-L", "-f", f.family, "-s", f.src)
		if ctx.Err() != nil || len(data) > 8<<20 {
			return nil, errLANFlows
		}
		count, total := 0, -1
		for _, line := range strings.Split(strings.TrimSpace(string(data)), "\n") {
			fields := strings.Fields(line)
			if len(fields) == 0 {
				continue
			}
			if strings.HasPrefix(fields[0], "conntrack") {
				if total != -1 {
					return nil, errLANFlows
				}
				_, tail, ok := strings.Cut(line, ": ")
				parts := strings.Fields(tail)
				if !ok || len(parts) < 4 || parts[1] != "flow" || parts[2] != "entries" ||
					(strings.Join(parts[3:], " ") != "have been shown." && strings.Join(parts[3:], " ") != "shown.") {
					return nil, errLANFlows
				}
				var e error
				total, e = strconv.Atoi(parts[0])
				if e != nil || total < 0 {
					return nil, errLANFlows
				}
				continue
			}
			var source, target string
			for _, field := range fields {
				if strings.HasPrefix(field, "src=") && source == "" {
					source = strings.TrimPrefix(field, "src=")
				}
				if strings.HasPrefix(field, "dst=") && target == "" {
					target = strings.TrimPrefix(field, "dst=")
				}
			}
			dst, e := netip.ParseAddr(target)
			if e != nil || source != f.src || dst.Is4In6() || dst.Zone() != "" || dst.Is4() != src.Is4() {
				return nil, errLANFlows
			}
			count++
			if f.bridge.Contains(dst) || !dst.IsGlobalUnicast() {
				continue
			}
			key := lanFlow{f.family, f.src, dst.String()}
			if !seen[key] {
				seen[key] = true
				flows = append(flows, key)
			}
			if len(flows) > 512 {
				return nil, errLANFlows
			}
		}
		if count != total || err != nil {
			return nil, errLANFlows
		}
	}
	return flows, nil
}

func (b nativeLANBoundary) drainLANFlows(ctx context.Context, peer native.PeerACLBox, run nativePeerConntrackRun, verify, exclusive func() error) error {
	if err := verify(); err != nil {
		return err
	}
	flows, err := b.externalFlows(ctx, peer, run)
	if err != nil {
		return err
	}
	if len(flows) > 0 {
		if err := exclusive(); err != nil {
			return err
		}
		for _, f := range flows {
			if err := verify(); err != nil {
				return err
			}
			// A tuple may expire between reads. Never retry a delete.
			if _, err := run(ctx, "-D", "-f", f.family, "-s", f.src, "-d", f.dst); err != nil {
				return errLANFlows
			}
		}
	}
	left, err := b.externalFlows(ctx, peer, run)
	if err != nil || len(left) != 0 {
		return errLANFlows
	}
	return verify()
}
