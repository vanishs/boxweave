package native

import (
	"context"
	"net"
	"strconv"
	"strings"

	"github.com/lxc/incus/v7/shared/api"
	"github.com/vanishs/boxweave/internal/endpoint"
	"github.com/vanishs/boxweave/internal/hostlayout"
)

// ForwardSpec is an instance-owned non-NAT endpoint proxy. Its direction is
// always Host listen to Box connect; it has no raw native options.
// Protocol/HostBind/HostPort/GuestPort are a temporary same-network adapter
// for the unchanged Port Forward admission path, not a second native model.
type ForwardSpec struct {
	unixOwner            hostlayout.EndpointOwner
	ForwardID            string
	Endpoints            endpoint.Pair
	Device               string
	Protocol             string
	HostBind             string
	HostPort             int
	GuestPort            int
	ExternalAcknowledged bool
}

// NewEndpointForwardSpec binds the canonical ledger identity and pair.
func NewEndpointForwardSpec(id, device string, pair endpoint.Pair, acknowledged bool) ForwardSpec {
	f := ForwardSpec{ForwardID: id, Device: device, Endpoints: pair, ExternalAcknowledged: acknowledged}
	if pair.Listen.Type == endpoint.Unix {
		f.unixOwner, _ = hostlayout.EndpointServiceOwner()
	}
	return f
}

// endpointPair is the single structural and caller-intent validation path.
// Old flat callers are converted once; ambiguous mixed representations fail.
func (f ForwardSpec) endpointPair() (endpoint.Pair, error) {
	if !strings.HasPrefix(f.Device, "bwpf-") || len(f.Device) != 21 ||
		strings.Trim(f.Device[5:], "0123456789abcdef") != "" {
		return endpoint.Pair{}, ErrNativeUnsupported
	}
	p := f.Endpoints
	if f.ForwardID != "" || p != (endpoint.Pair{}) {
		if len(f.ForwardID) != 32 || strings.Trim(f.ForwardID, "0123456789abcdef") != "" ||
			f.Device != "bwpf-"+f.ForwardID[:16] ||
			f.Protocol != "" || f.HostBind != "" || f.HostPort != 0 || f.GuestPort != 0 {
			return endpoint.Pair{}, ErrNativeUnsupported
		}
	} else {
		p = endpoint.NetworkPair(f.Protocol, f.HostBind, f.HostPort, f.GuestPort)
	}
	if p.Validate(f.ForwardID) != nil || (p.Listen.Type == endpoint.Unix && !f.unixOwner.Valid()) {
		return endpoint.Pair{}, ErrNativeUnsupported
	}
	// Host exposure is defined exclusively by the listen endpoint.
	// AuthorizeForwardCreate separately checks trusted operator policy.
	if p.Listen.Type != endpoint.Unix && !net.ParseIP(p.Listen.Address).IsLoopback() && !f.ExternalAcknowledged {
		return endpoint.Pair{}, ErrNativeUnsupported
	}
	return p, nil
}

func (f ForwardSpec) Validate() error {
	_, err := f.endpointPair()
	return err
}

func nativeEndpoint(e endpoint.Endpoint) string {
	if e.Type == endpoint.Unix {
		return "unix:" + e.Path
	}
	return string(e.Type) + ":" + net.JoinHostPort(e.Address, strconv.Itoa(e.Port))
}

func (f ForwardSpec) nativeDevice() map[string]string {
	p, err := f.endpointPair()
	if err != nil {
		return nil
	}
	// An omitted nat key is Incus non-NAT, preserving exact TCP/UDP
	// device configuration. No arbitrary native options are accepted.
	d := map[string]string{
		"type":    "proxy",
		"bind":    "host",
		"listen":  nativeEndpoint(p.Listen),
		"connect": nativeEndpoint(p.Connect),
	}
	if p.Listen.Type == endpoint.Unix {
		d["uid"] = strconv.FormatUint(uint64(f.unixOwner.UID), 10)
		d["gid"] = strconv.FormatUint(uint64(f.unixOwner.GID), 10)
		d["mode"] = "0660"
	}
	return d
}

func exactForwardDevice(d map[string]string, f ForwardSpec) bool {
	expected := f.nativeDevice()
	if expected == nil || len(d) != len(expected) {
		return false
	}
	for k, v := range expected {
		if d[k] != v {
			return false
		}
	}
	return true
}

// MatchesDevice proves only the exact device configuration, not listener reachability.
func (f ForwardSpec) MatchesDevice(device map[string]string) bool {
	return f.Validate() == nil && exactForwardDevice(device, f)
}
func copyInstanceDevices(in api.DevicesMap) api.DevicesMap {
	result := api.DevicesMap{}
	for k, v := range in {
		out := map[string]string{}
		for key, value := range v {
			out[key] = value
		}
		result[k] = out
	}
	return result
}

func forwardDeviceChange(original api.DevicesMap, f ForwardSpec, create bool) (api.DevicesMap, error) {
	if err := f.Validate(); err != nil {
		return nil, err
	}
	result := copyInstanceDevices(original)
	prior, exists := result[f.Device]
	if create {
		if exists {
			return nil, ErrNativeDependents
		}
		// Only a uniquely named, self-owned local instance proxy is modified.
		result[f.Device] = f.nativeDevice()
	} else {
		if !exists || !exactForwardDevice(prior, f) {
			return nil, ErrNativeDependents
		}
		delete(result, f.Device)
	}
	return result, nil
}

// Check both the local and expanded maps from the same ETag observation.
// Never overwrite an inherited device or delete a drifted effective proxy.
func forwardInstanceDeviceChange(local, expanded api.DevicesMap, f ForwardSpec, create bool) (api.DevicesMap, error) {
	if err := f.Validate(); err != nil {
		return nil, err
	}
	effective, exists := expanded[f.Device]
	if create {
		if exists {
			return nil, ErrNativeDependents
		}
	} else if !exists || !exactForwardDevice(effective, f) {
		return nil, ErrNativeDependents
	}
	return forwardDeviceChange(local, f, create)
}

// The scoped inventory includes stopped instances and inherited devices:
// lack of an active filesystem listener is not proof of no competing config.
func rejectCompetingUnixListener(instances []api.Instance, listen string) error {
	for _, inst := range instances {
		for _, devices := range []api.DevicesMap{inst.Devices, inst.ExpandedDevices} {
			for _, d := range devices {
				if d["type"] == "proxy" && d["bind"] != "instance" && d["listen"] == listen {
					return ErrEndpointPathOccupied
				}
			}
		}
	}
	return nil
}

// UpdateOwnedForward uses only the confined instance SDK handle. Conditional
// ETag update and an independent caller-side native terminal + postread are
// mandatory; any ambiguous Incus error remains UNKNOWN at the Worker boundary.
func (r Reader) UpdateOwnedForward(ctx context.Context, name, uuid string, f ForwardSpec, create bool) (string, error) {
	return r.updateOwnedForward(ctx, name, uuid, f, create, nil)
}

// UpdateOwnedEndpointForward is used only after the controller has bound
// the pre-dispatch observation to the original durable Operation. This
// method does not accept a pathname or remove a residual socket.
func (r Reader) UpdateOwnedEndpointForward(ctx context.Context, name, uuid string, f ForwardSpec, create bool, recorded hostlayout.EndpointObservation) (string, error) {
	return r.updateOwnedForward(ctx, name, uuid, f, create, &recorded)
}

func compareEndpointDispatch(recorded, current hostlayout.EndpointObservation, create bool) error {
	if !recorded.SameDirectory(current) || recorded.Present == create || current.Present == create {
		return ErrEndpointPathUnverified
	}
	if create {
		if recorded.RequireAbsent() != nil || current.RequireAbsent() != nil ||
			recorded.Socket != (hostlayout.EndpointIdentity{}) || current.Socket != (hostlayout.EndpointIdentity{}) {
			return ErrEndpointPathUnverified
		}
	} else if recorded.Socket.Inode == 0 || !recorded.Socket.SameSocket(current.Socket) {
		return ErrEndpointPathUnverified
	}
	return nil
}

func (r Reader) updateOwnedForward(ctx context.Context, name, uuid string, f ForwardSpec, create bool, recorded *hostlayout.EndpointObservation) (string, error) {
	p, err := f.endpointPair()
	if err != nil {
		return "", err
	}
	if p.Listen.Type == endpoint.Unix {
		if recorded == nil {
			return "", ErrEndpointEvidenceRequired
		}
		initial, e := f.ObserveEndpointSocket()
		if e != nil {
			return "", ErrEndpointPathUnverified
		}
		if e = compareEndpointDispatch(*recorded, initial, create); e != nil {
			return "", e
		}
	} else if recorded != nil {
		return "", ErrNativeUnsupported
	}
	if create {
		if err := r.AuthorizeForwardCreate(f); err != nil {
			return "", err
		}
	}
	c, _, _, err := r.confinedExactBox(ctx, name, uuid)
	if err != nil {
		return "", err
	}
	project, _, err := c.GetProject(r.Project)
	if err != nil {
		return "", err
	}
	if project == nil {
		return "", ErrNativeUnsupported
	}
	if err := requireProjectProxy(project.Config); err != nil {
		return "", err
	}
	inst, etag, err := c.GetInstance(name)
	if err != nil {
		return "", err
	}
	if inst.Config["volatile.uuid"] != uuid || (inst.Project != "" && inst.Project != r.Project) || !nicPrivate(inst.ExpandedDevices) {
		return "", ErrNotOwned
	}
	if inst.Status != "Running" && inst.Status != "Ready" && (create || inst.Status != "Stopped") {
		return "", ErrNativeUnsupported
	}
	if create && !PhysicalGrantsMatch(inst, project.Config, inst.ExpandedDevices["eth0"]["network"]) {
		return "", ErrUnsafeNetwork
	}
	devices, err := forwardInstanceDeviceChange(inst.Devices, inst.ExpandedDevices, f, create)
	if err != nil {
		return "", err
	}
	// Recheck after all SDK reads, immediately before dispatch. The
	// directory parent is root-owned and no untrusted client can write it.
	if p.Listen.Type == endpoint.Unix {
		all, e := c.GetInstances(api.InstanceTypeAny)
		if e != nil {
			return "", ErrEndpointPathUnverified
		}
		if create {
			if e = rejectCompetingUnixListener(all, nativeEndpoint(p.Listen)); e != nil {
				return "", e
			}
		} else {
			// Ignore only the exact owned local and expanded device being
			// removed, not other devices on the same or a foreign Box.
			for _, instance := range all {
				for _, devices := range []api.DevicesMap{instance.Devices, instance.ExpandedDevices} {
					for key, d := range devices {
						if instance.Name == name && instance.Config["volatile.uuid"] == uuid && key == f.Device && exactForwardDevice(d, f) {
							continue
						}
						if d["type"] == "proxy" && d["bind"] != "instance" && d["listen"] == nativeEndpoint(p.Listen) {
							return "", ErrEndpointPathOccupied
						}
					}
				}
			}
		}
		latest, e := f.ObserveEndpointSocket()
		if e != nil {
			return "", ErrEndpointPathUnverified
		}
		if e = compareEndpointDispatch(*recorded, latest, create); e != nil {
			return "", e
		}
	}
	put := inst.InstancePut
	put.Devices = devices
	op, err := c.UpdateInstance(name, put, etag)
	if err != nil {
		return "", err
	}
	if op == nil || op.Get().ID == "" {
		return "", ErrUnverified
	}
	return op.Get().ID, nil
}

// ObserveEndpointSocket returns exact filesystem identity without asserting
// original ownership, native terminal, or service reachability. P4 binds
// this evidence to the original operation; no pathname cleanup is done here.
func (f ForwardSpec) ObserveEndpointSocket() (hostlayout.EndpointObservation, error) {
	p, err := f.endpointPair()
	if err != nil || p.Listen.Type != endpoint.Unix {
		return hostlayout.EndpointObservation{}, ErrNativeUnsupported
	}
	return hostlayout.InspectEndpointListener(f.unixOwner, f.ForwardID)
}

// CleanupDeletedEndpoint is a local continuation of an already recorded
// successful original native delete, not another native mutation.
func (r Reader) CleanupDeletedEndpoint(ctx context.Context, name, uuid string, f ForwardSpec, nativeID string, original hostlayout.EndpointObservation) (hostlayout.EndpointObservation, error) {
	zero := hostlayout.EndpointObservation{}
	p, e := f.endpointPair()
	if e != nil || p.Listen.Type != endpoint.Unix || nativeID == "" || !original.Present {
		return zero, ErrEndpointEvidenceRequired
	}
	op, e := r.NativeOperation(ctx, nativeID)
	if e != nil || op == nil || op.ID != nativeID || op.StatusCode != api.Success {
		return zero, ErrUnverified
	}
	if e = r.ObserveOwnedForward(ctx, name, uuid, f, false); e != nil {
		return zero, e
	}
	c, _, _, e := r.confinedExactBox(ctx, name, uuid)
	if e != nil {
		return zero, e
	}
	all, e := c.GetInstances(api.InstanceTypeAny)
	if e != nil {
		return zero, e
	}
	if e = rejectCompetingUnixListener(all, nativeEndpoint(p.Listen)); e != nil {
		return zero, e
	}
	if e = r.ObserveOwnedForward(ctx, name, uuid, f, false); e != nil {
		return zero, e
	}
	if e = ctx.Err(); e != nil {
		return zero, e
	}
	return hostlayout.RemoveStaleEndpointListener(f.unixOwner, f.ForwardID, original)
}

// ObserveForwardSocket is the read-only recovery observer seam.
func (r Reader) ObserveForwardSocket(f ForwardSpec) (hostlayout.EndpointObservation, error) {
	return f.ObserveEndpointSocket()
}

// ObserveOwnedForward is a read-only postcondition, not proof of listener
// reachability. Positive packet/connection witness is a separate B4 gate.
func (r Reader) ObserveOwnedForward(ctx context.Context, name, uuid string, f ForwardSpec, present bool) error {
	if err := f.Validate(); err != nil {
		return err
	}
	c, inst, _, err := r.confinedExactBox(ctx, name, uuid)
	if err != nil {
		return err
	}
	fresh, _, err := c.GetInstance(name)
	if err != nil {
		return err
	}
	if fresh.Config["volatile.uuid"] != uuid || (fresh.Project != "" && fresh.Project != r.Project) || !nicPrivate(fresh.ExpandedDevices) {
		return ErrNotOwned
	}
	actual, exists := fresh.Devices[f.Device]
	expanded, expandedExists := fresh.ExpandedDevices[f.Device]
	if present {
		if !forwardListenerRuntimeObserved(f, fresh.Status) {
			return ErrUnverified
		}
		if !exists || !expandedExists || !exactForwardDevice(expanded, f) || !exactForwardDevice(actual, f) {
			return ErrUnverified
		}
	} else if exists || expandedExists {
		return ErrUnverified
	}
	if _, occupied := inst.ExpandedDevices[f.Device]; occupied && !present {
		if _, local := inst.Devices[f.Device]; !local {
			return ErrNativeDependents
		}
	}
	return nil
}

// PreflightDependentDelete refuses a foreign or drifted native proxy before
// any dependent cleanup. Only a matching exact local and expanded device
// can be removed by a linked child operation.
func (r Reader) PreflightDependentDelete(ctx context.Context, name, uuid string, forwards []ForwardSpec) error {
	_, inst, _, err := r.confinedExactBox(ctx, name, uuid)
	if err != nil {
		return err
	}
	if !nicPrivate(inst.ExpandedDevices) {
		return ErrUnsafeNetwork
	}
	if inst.Status != "Running" && inst.Status != "Ready" && inst.Status != "Stopped" && inst.Status != "Frozen" {
		return ErrNativeDependents
	}
	if inst.ExpandedConfig["security.protection.delete"] == "true" || inst.Config["security.protection.delete"] == "true" {
		return ErrNativeDependents
	}
	return exactProxyInventory(inst, forwards)
}

func exactProxyInventory(inst *api.Instance, forwards []ForwardSpec) error {
	expected := map[string]ForwardSpec{}
	for _, f := range forwards {
		if f.Validate() != nil {
			return ErrNativeDependents
		}
		if _, exists := expected[f.Device]; exists {
			return ErrNativeDependents
		}
		expected[f.Device] = f
	}
	for n, dev := range inst.Devices {
		if dev["type"] == "proxy" {
			if _, owned := expected[n]; !owned {
				return ErrNativeDependents
			}
		}
	}
	for n, dev := range inst.ExpandedDevices {
		if dev["type"] != "proxy" {
			continue
		}
		f, owned := expected[n]
		if !owned || !exactForwardDevice(dev, f) || !exactForwardDevice(inst.Devices[n], f) {
			return ErrNativeDependents
		}
	}
	for n, f := range expected {
		if !exactForwardDevice(inst.ExpandedDevices[n], f) || !exactForwardDevice(inst.Devices[n], f) {
			return ErrNativeDependents
		}
	}
	return nil
}

// VerifyPinnedDeleteNIC makes the ledger pin an independently observed exact
// native device witness, not an authority to edit an arbitrary NIC.
func (r Reader) VerifyPinnedDeleteNIC(ctx context.Context, name, uuid, bridge, acl, mac, v4, v6 string) error {
	_, err := r.ObservePowerNIC(ctx, name, uuid, bridge, acl, mac, v4, v6)
	return err
}

// VerifyForwardSocketIdentity checks a confirmed Unix listener's recorded
// socket identity without opening a connection to the guest service.
// A legacy handle-less record still matches on device, inode and ctime.
func (f ForwardSpec) VerifyForwardSocketIdentity(original hostlayout.EndpointObservation) error {
	if f.Endpoints.Listen.Type != endpoint.Unix {
		return nil
	}
	current, e := f.ObserveEndpointSocket()
	if e != nil || !original.Present || !current.Present || !original.SameDirectory(current) || !current.Socket.SameSocket(original.Socket) {
		return ErrEndpointPathUnverified
	}
	return nil
}

// A stopped Unix proxy may retain its exact old inode without a listener.
// This is still only metadata/identity evidence, not a connection probe.
func forwardListenerRuntimeObserved(f ForwardSpec, status string) bool {
	return f.Endpoints.Listen.Type != endpoint.Unix || status == "Running" || status == "Ready"
}

// Starting a Box can activate a proxy even when no ledger claim exists.
// Stopping without claims must remain available for containment.
func checkPowerInventory(inst *api.Instance, action string, forwards []ForwardSpec) error {
	if action == "stop" && len(forwards) == 0 {
		return nil
	}
	if action == "restart" && len(forwards) != 0 {
		return ErrNativeDependents
	}
	return exactPowerForwards(inst, forwards)
}

func exactPowerForwards(inst *api.Instance, forwards []ForwardSpec) error {
	if inst == nil {
		return ErrNotOwned
	}
	for _, f := range forwards {
		if !f.Endpoints.PowerRetainable() || f.ForwardID == "" {
			return ErrNativeDependents
		}
	}
	return exactProxyInventory(inst, forwards)
}

// VerifyPowerForwards checks retained devices, never application readiness.
func (r Reader) VerifyPowerForwards(ctx context.Context, name, uuid string, forwards []ForwardSpec) error {
	_, inst, _, err := r.confinedExactBox(ctx, name, uuid)
	if err != nil {
		return err
	}
	return exactPowerForwards(inst, forwards)
}
